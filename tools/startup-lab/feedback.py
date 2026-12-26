"""Optional synthetic fan tachometers and six S11 loads for catalogued CPU1 layouts."""

from math import exp
from rf_layout import reference, route


def fan_source(z, sha):
    """Find the two repeated halfword loads in the four capture handlers."""
    from flash import catalog
    from collections import Counter

    gp = 65536 + int(z[0x102c].split()[-1], 0)
    loads = Counter(
        gp + int(s.split(", ")[1].split("(")[0], 0)
        for pc, s in z.items()
        if 0x1800 < pc < 0x1d00 and s.startswith("lhu ") and s.endswith("($gp)")
    )
    controls = tuple(sorted(k for k,v in loads.items() if v == 2 and k >= 0x200))
    if len(controls) == 2:
        return controls
    name = next(x["name"] for x in catalog() if x["images"][1]["sha"] == sha)
    if name.endswith(".pk1"):
        return "Shared"
    if name == "14_10_15_A_15s.pk2":
        return "OC3"
    return "Dual"


def demands(p, override=False):
    source = override or getattr(p, "fan_source", (0x254, 0x25A))
    if isinstance(source, tuple):
        return [min(1, (p.c.get(a) & 65535) / 98) for a in source]
    period = max(1, p.c.get(0x1F800A20) & 65535)
    oc = [min(1, (p.c.get(a) & 65535) / period) for a in (0x1F803020, 0x1F803220)]
    if source == "Shared":
        return [oc[0]] * 2
    if source == "OC3":
        return [oc[1]] * 2
    return oc


class Fans:
    def __init__(self):
        self.rpm = [0.0] * 4
        self.phase = [0.0] * 4
        self.edges = [0] * 4
        self.failed = set()
        self.sensor = None

    def step(self, p, dt, temp, accel, pwm=False):
        # Two command groups, two fans each. Absolute RPM is an illustrative fixture.
        levels = demands(p, pwm)
        if self.sensor is None:
            self.sensor = temp
        self.sensor += (temp - self.sensor) * (1 - exp(-dt * accel / 2.5))
        for j, rpm in enumerate(self.rpm):
            drive = levels[j // 2]
            target = 0 if j in self.failed or drive < 0.06 else 500 + 3500 * drive
            self.rpm[j] += (target - rpm) * (1 - exp(-dt / 0.35))
            self.phase[j] += dt * self.rpm[j] * 2 / 60
            if self.phase[j] >= 1:
                self.phase[j] -= 1
                self.edges[j] += 1
                p.flag(0x81030, 1 << (5 + 4 * j))
        return sum(self.rpm) / 16000


class Loads:
    def __init__(self):
        self.profiles = {}
        self.follow = False
        self.last = None
        self.status = "manual"
        self.freq = [0, 0]

    def select(self, r, plant):
        if not self.follow:
            return True
        m = r.m
        layout = getattr(m, "rf", reference)
        inp, bank, ant = route(m, layout)
        for i, a in enumerate(layout["freq"]):
            if i != inp and layout["freq"][0] == layout["freq"][1]:
                continue
            v = m.c.get(a)
            if 1000 <= v <= 60000:
                self.freq[i] = v
        if r.board.contacts:
            ant = r.board.contacts.antenna
        self.route = (inp + 1, bank, ant)
        f = plant.drive.khz if plant.drive else self.freq[inp]
        key = (inp, ant, f)
        if key != self.last:
            self.last = key
            self.status = f"IN{inp+1} ANT{ant} {f} kHz"
            try:
                z = self.profiles[ant].impedance(f)
                plant.khz = f
                plant.load = z
                self.valid = True
            except (KeyError, ValueError):
                self.valid = False
                self.status += "  no sample • RF off"
            r.note(self.status)
        return self.valid


class Dummy:
    name = "50 Ω termination"

    def impedance(self, f):
        return 50 + 0j
