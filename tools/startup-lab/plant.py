"""Synthetic RF and single-node heat model. No host hardware."""

from antenna_detector import family, stimulus
from feedback import Fans, Loads, demands
from rf_layout import reference
from math import pi, exp, sqrt, isfinite
from dataclasses import dataclass


def network(khz, z, l, c, side):
    if not (0 <= l <= 127 and 0 <= c <= 1023 and z.real > 0 and khz > 0):
        raise ValueError("Invalid L/C, load or frequency")
    w = 2 * pi * khz * 1000
    xl = 1j * w * l * 0.05e-6
    yc = (
        1j
        * w
        * sum(
            x
            for i, x in enumerate([2.5, 5, 10, 20, 40, 80, 164, 328, 660, 1320])
            if c >> i & 1
        )
        * 1e-12
    )
    return xl + 1 / (1 / z + yc) if side else 1 / (1 / (z + xl) + yc)


def gamma(z):
    return abs((z - 50) / (z + 50))


def swr(z):
    g = gamma(z)
    return (1 + g) / (1 - g) if g < 1 else float("inf")


def counts(z, watts):
    f = min(1023, round(50 * sqrt(watts)))
    return f, round(f * gamma(z))


def codes(m, base=None):
    if base is None:
        base = getattr(m, "rf", reference)["lc"]
    b = m.c.u.mem_read(base, 9)
    return b[2], int.from_bytes(b[6:8], "little"), b[8]


@dataclass
class Drive:
    port: int
    khz: int
    power: float
    gain: float
    enabled: bool = False

    def __post_init__(self):
        if not (
            self.port in (1, 2)
            and 1000 <= self.khz <= 60000
            and 0 <= self.power <= 400
            and 0 <= self.gain <= 40
        ):
            raise ValueError("Select IN1/2, 1000-60000 kHz, 0-400 W and 0-40 dB")

    def output(self, r, tx, operate, valid, route):
        if not self.enabled or not self.power:
            return 0, "RF muted"
        if r.ptt != self.port:
            return 0, "Waiting for matching PTT"
        if not tx or route[0] != self.port:
            return 0, "Waiting for firmware TX / input"
        if not valid:
            return 0, "No usable load sample"
        w = self.power * (10 ** (self.gain / 10) if operate else 1)
        return min(400, w), (
            "Limited to 400 W"
            if w > 400
            else "OPERATE"
            if operate
            else "Standby pass-through"
        )


@dataclass
class Plant:
    khz: float = 7100
    resistance: float = 100
    reactance: float = 0
    watts: float = 25
    ambient: float = 23
    speed: float = 1
    flip: bool = False

    def __post_init__(self):
        for x, lo, hi in [
            (self.khz, 1, 100000),
            (self.resistance, 0.1, 10000),
            (self.reactance, -10000, 10000),
            (self.watts, 0, 400),
            (self.ambient, 0, 60),
            (self.speed, 1, 100),
        ]:
            if not isfinite(x) or not lo <= x <= hi:
                raise ValueError(f"{x} outside {lo}â€“{hi}")
        self.temp = self.ambient
        self.load = complex(self.resistance, self.reactance)
        self.z = self.load
        self.lc = (0, 0, 0)
        self.cooling = 0
        self.detector = None
        self.fans = None
        self.loads = Loads()
        self.drive = None
        self.radio = None
        self.forward = 0
        self.state = "Idle"

    def heat(self, dt, loss, cooling):
        g = 2 + 10 * cooling
        eq = self.ambient + loss / g
        self.temp = eq + (self.temp - eq) * exp(-g * dt * self.speed / 500)

    def update(self, r):
        m, p = r.m, r.p
        valid = self.loads.select(r, self)
        l, c, s = codes(m)
        layout = getattr(m, "rf", reference)
        bypass = bool(m.c.get(layout["bypass"]) & 255)
        contacts = r.board.contacts
        if contacts is not None:
            l, c, s = contacts.network
            # K_OUT also changes in standby. Keep the firmware bypass decision.
            if s is None:
                # Neither or both side outputs. No verified transfer function.
                valid = valid and bypass
                s = 0
        if r.board.stuck is not None:
            l, c, s = r.board.stuck
        self.lc = l, c, s
        self.z = (
            getattr(self, "network", network)(self.khz, self.load, l, c, bool(s) ^ self.flip)
            if l <= 127 and c <= 1023 and s <= 1 and not bypass
            else self.load
        )
        tx = bool(m.c.get(layout["tx"]) & 255)
        operate = bool(m.c.get(layout["op"]) & 255)
        watts = self.watts if tx and valid else 0
        if self.drive:
            watts, self.state = self.drive.output(
                r, tx, operate, valid, self.loads.route
            )
        actual = self.drive.power if self.drive else 0
        if self.radio and self.drive:
            actual = self.radio.step(
                r.delta / 36000,
                actual if watts else 0,
                self.drive.port,
                m.lines.get(6, 3),
                m.pots[0],
            )
            m.adc[4] = self.radio.sample()
            watts = min(400, actual * (10 ** (self.drive.gain / 10) if operate else 1))
        if (
            operate
            and self.drive
            and watts
            and r.board.gains
            and r.board.power_index in (0, 1, 2)
        ):
            watts = min(400, actual * 10 ** (r.board.gains[r.board.power_index] / 10))
        watts = r.board.power(watts, operate, tx)
        if operate and not r.board.vout:
            self.state = "PA rail off"
        elif r.board.alc:
            self.state = "Current limit"
        trips = set()
        if r.board.analog:
            detector = r.board.comparators
            previous = detector.inhibit
            trips = detector.step(r.delta / 36000, bool(self.drive and tx and watts),
                                  operate, actual, swr(self.z))
            if previous != detector.inhibit:
                r.board.record("Analog bias inhibit " + str(detector.inhibit))
            if detector.inhibit and operate:
                watts = 0
                self.state = "Bias inhibited"
                r.board.amps = 0
                if r.board.pa_model:
                    r.board.pa_model.draw(r.board, 0)
        if trips != r.board.trip:
            r.board.record("Comparator " + str(sorted(trips)))
        r.board.trip = trips
        self.forward = watts
        detector = getattr(self, "detector", None)
        m.adc[0], m.adc[1] = (counts(self.z, watts) if detector is None else
                             detector.sample(watts, gamma(self.z), r.delta / 36000))
        f, rho = counts(self.load, watts)
        if getattr(self, "legacy_antenna", False):
            m.adc[2], m.adc[3] = f, round(rho / (1.08 if operate else 1.11))
        else:
            model = family(getattr(m, "spec", {}).get("sha"))
            series = m.c.get(0x3CC) & 255 if model == "taurus" else 0
            m.adc[2], m.adc[3] = stimulus(model, series, operate, f, gamma(self.load), m.adc[0])
        pwm = getattr(r.board, "pwm", False)
        if self.fans:
            self.cooling = self.fans.step(
                p, r.delta / 36000000, self.temp, self.speed, pwm
            )
        else:
            self.cooling = sum(demands(p, pwm)) / 2
        self.heat(
            r.delta / 36000000,
            4 + (operate and r.board.pa) * (12 + watts * (1 / r.board.eff - 1)),
            self.cooling,
        )
        m.adc[5] = min(
            1023, round((self.fans.sensor if self.fans else self.temp) / 0.322)
        )
        r.board.inject(self)
