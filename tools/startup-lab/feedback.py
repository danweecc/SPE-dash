"""Optional synthetic fan tachometers and six S11 loads for the June/April V3 layout."""

from math import exp


class Fans:
    def __init__(self):
        self.rpm = [0.0] * 4
        self.phase = [0.0] * 4
        self.edges = [0] * 4
        self.failed = set()
        self.sensor = None

    def step(self, p, dt, temp, accel, pwm=False):
        # Two command groups, two fans each. Absolute RPM is an illustrative fixture.
        demands = [min(1, (p.c.get(a) & 65535) / 98) for a in (0x254, 0x25A)]
        if pwm:
            oc = [
                min(1, (p.c.get(a) & 65535) / max(1, (p.c.get(0x1F800A20) & 65535) + 1))
                for a in (0x1F803020, 0x1F803220)
            ]
            demands = [oc[0]] * 2 if pwm == "Shared" else oc
        if self.sensor is None:
            self.sensor = temp
        self.sensor += (temp - self.sensor) * (1 - exp(-dt * accel / 2.5))
        for j, rpm in enumerate(self.rpm):
            drive = demands[j // 2]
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
        for i, a in enumerate((0x4E4, 0x4B4)):
            v = m.c.get(a)
            if 1000 <= v <= 60000:
                self.freq[i] = v
        inp = m.c.get(0x4C8) & 1
        bank = m.c.get(0x4D6) & 1
        band = m.c.get(0x163C + inp * 22) & 255
        ant = 0
        if band < 12:
            x = m.c.get(0xF14 + 2 * (bank * 12 + band)) & 65535
            ant = x >> (4 * min(1, x >> 12 & 3)) & 7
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
