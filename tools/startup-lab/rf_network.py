"""Virtual tuner with fixed per-component tolerances and finite Q. No hardware I/O."""

from math import pi
from random import Random

CAPS = (2.5, 5, 10, 20, 40, 80, 164, 328, 660, 1320)


class Network:
    def __init__(
        self, seed=701, tolerance=0.03, ql=120, qc=500, contact=0.018, stray_pf=5
    ):
        if not (
            0 <= tolerance < 1 and ql > 0 and qc > 0 and contact >= 0 and stray_pf >= 0
        ):
            raise ValueError("Invalid passive network")
        rng = Random(seed)
        self.l = [
            50e-9 * (1 << i) * rng.uniform(1 - tolerance, 1 + tolerance)
            for i in range(7)
        ]
        self.c = [x * 1e-12 * rng.uniform(1 - tolerance, 1 + tolerance) for x in CAPS]
        self.ql, self.qc, self.contact, self.stray = ql, qc, contact, stray_pf * 1e-12
        self.last = self.value = None

    def components(self, f, l, c):
        w = 2 * pi * f * 1000
        xl = w * sum(v for i, v in enumerate(self.l) if l >> i & 1)
        series = complex(xl / self.ql + (7 - l.bit_count()) * self.contact, xl)
        shunt = 1j * w * self.stray
        for i, cap in enumerate(self.c):
            if c >> i & 1:
                x = 1 / (w * cap)
                shunt += 1 / complex(self.contact + x / self.qc, -x)
        return series, shunt

    def __call__(self, f, z, l, c, side):
        key = (f, z, l, c, side)
        if key != self.last:
            series, shunt = self.components(f, l, c)
            self.value = (
                series + 1 / (1 / z + shunt) if side else 1 / (1 / (z + series) + shunt)
            )
            self.last = key
        return self.value
