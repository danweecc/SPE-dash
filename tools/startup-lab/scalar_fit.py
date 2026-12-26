"""Recover R+jX from three scalar reflection magnitudes, never from VNA phase."""

import cmath
import csv
import random
import sys
from math import pi

import numpy as np

from detector import PROFILES, Detector
from plant import gamma, network
from reference_tune import inputs
from rf_network import CAPS, Network
from sweep import Sweep


def probes(f):
    w = 2 * pi * f * 1000
    l = round(0.7 * 50 / (w * 50e-9))
    c = round(0.7 / (w * 50 * 2.5e-12))
    x = w * l * 50e-9 / 50
    b = w * 50 * sum(v for i, v in enumerate(CAPS) if c >> i & 1) * 1e-12
    return l, c, x, b


def estimate(rhos, x, b):
    if not (x > 0 and b > 0 and all(0 <= g < 1 for g in rhos)):
        return None
    a, d, e = [(1 + g * g) / (1 - g * g) for g in rhos]
    slope = (d - a) / x
    u = 2 * ((d - e) / b + b * d - slope) / (x + b)
    v = slope - x * u / 2
    return 50 * complex(1, v) / u if u > 0 else None


def cases(sweep):
    for f, z, profile in inputs(sweep):
        if profile == "quiet":
            yield "TR0003", f, z
    rng = random.Random(202609)
    for i in range(512):
        g = cmath.rect(0.55 * rng.random() ** 0.5, 2 * pi * rng.random())
        yield (
            "synthetic",
            (1850, 3700, 7100, 10120, 14150, 18120, 21200, 24940, 28500)[i % 9],
            50 * (1 + g) / (1 - g),
        )


def calibrated(net, f, states, m):
    # Each measured circle provides a linear constraint on |z|^2, Re z, Im z.
    rows = []
    for (l, c), rho in zip(states, m):
        series, shunt = net.components(f, l, c)
        t, y = series / 50, shunt * 50
        line = np.zeros(4)
        for sign, factor in ((-1, 1), (1, -rho * rho)):
            a = 1 + sign * y
            b = t + sign * (1 + y * t)
            v = a * b.conjugate()
            line += factor * np.array(
                [abs(a) ** 2, 2 * v.real, -2 * v.imag, abs(b) ** 2]
            )
        rows.append(line)
    mat = np.array(rows)
    if np.linalg.cond(mat[:, :3]) > 1e6:
        return None
    _, r, x = np.linalg.solve(mat[:, :3], -mat[:, 3])
    return complex(r, x) * 50 if r > 0 else None


def test(i, f, z, mode):
    l, c, x, b = probes(f)
    net = Network() if mode in ("lossy", "calibrated") else network
    det = Detector(701 + i, *PROFILES["quiet" if mode == "quiet" else "nominal"])
    m = []
    for p, q in [(0, 0), (l, 0), (l, c)]:
        g = gamma(net(f, z, p, q, False))
        if mode == "exact":
            m.append(g)
        else:
            samples = [det.sample(10, g, 1) for _ in range(75)][15:]
            forward, reverse = map(sum, zip(*samples))
            m.append(reverse / forward)
    if mode == "calibrated":
        return calibrated(net, f, [(0, 0), (l, 0), (l, c)], m)
    return estimate(m, x, b)


if __name__ == "__main__":
    with open(sys.argv[2], "x", newline="") as stream:
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(
            [
                "group",
                "index",
                "kHz",
                "mode",
                "R",
                "X",
                "estimate_R",
                "estimate_X",
                "error_ohms",
            ]
        )
        for i, (group, f, z) in enumerate(cases(Sweep(sys.argv[1]))):
            for mode in ("exact", "quiet", "noisy", "lossy", "calibrated"):
                fit = test(i, f, z, mode)
                if mode == "exact":
                    assert abs(z - fit) < 1e-8
                out.writerow(
                    [group, i, f, mode, round(z.real, 5), round(z.imag, 5)]
                    + (
                        [round(fit.real, 5), round(fit.imag, 5), round(abs(z - fit), 6)]
                        if fit
                        else ["", "", ""]
                    )
                )
