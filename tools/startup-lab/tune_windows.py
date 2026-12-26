"""Identify tuner ADC callers in isolation, then observe them on a paired Rig."""

import csv
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from fw import group, images
from lab import Rig
from tuner import BASE, CPU, UC_MIPS_REG_RA, Board, dis


def probe(job):
    i, n, a, b = job
    h = json.loads(Path("atu-profiles.json").read_text())[i]
    c = CPU(a, dis(a))
    m = Board(c)
    u = c.u
    for j in h["stubs"]:
        u.mem_write(0x1D000000 + j, bytes.fromhex("0800e00300000000"))
    for k, v in [("en", 1), ("tab", 2), ("counter", h["delay"])]:
        c.put(h[k], v, 1)
    c.put(h["lc"] + 2, 10, 1)
    c.put(h["lc"] + 6, 100, 2)

    class ADC(list):
        def __getitem__(self, k):
            if k in (0, 1):
                log.append(
                    (
                        clock(),
                        k,
                        u.reg_read(UC_MIPS_REG_RA) - BASE,
                        c.get(h["counter"]) & 255,
                    )
                )
            return super().__getitem__(k)

    log = []
    from plant import codes

    isolated = []
    clock = lambda: step
    m.adc = ADC([122, 41, 122, 37] + [0] * 12)
    for step in range(3 * h["delay"]):
        before = codes(m, h["lc"])
        u.reg_write(UC_MIPS_REG_RA, BASE + 0x3F000)
        u.emu_start(BASE + h["start"], BASE + 0x3F000, count=5000)
        if before != codes(m, h["lc"]):
            isolated.append(step)
    sites = {x[2] for x in log}
    print(i, isolated, [t for t, k, _, v in log if k == 0 and v == 32], flush=True)
    assert len(sites) == 2
    r = Rig((a, b))
    m = r.m
    c = m.c
    u = c.u
    clock = lambda: r.time - start
    log = []
    if n.endswith("pk4"):
        m.ee[156] = 61
    m.ee[0x8029] = 0 if i in (3, 9, 11, 12, 13, 14, 20, 21) else 7
    base = 0x8001 if i == 24 else 0x8100
    m.ee[base : base + 40] = bytes([1, 0]) * 20
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    m.ee[0x104B4:0x104BA] = bytes([4, 22, 0, 12, 90, 0])
    r.advance(1900)
    if any("CAT NONE" in line for line in m.screen()):
        r.advance(9000)
    q = r.plant = SimpleNamespace(khz=7140, forward=True, drive=True)
    q.update = lambda rig: rig.board.inject(q)
    r.board.counter = True
    r.press(9)
    r.advance(r.time + 500)
    start = r.time
    m.adc = ADC(m.adc)
    m.adc[:4] = [122, 41, 122, 37]
    r.setptt(1)
    last = None
    changes = []
    while clock() < 1450:
        r.step()
        d = m.i2c.decode()
        state = (
            d["L"],
            d["C"],
            d["C_IN"],
            d["C_OUT"],
            m.i2c.word(33) >> 7 & 1,
            m.lines.get(5, 0) >> 1 & 1,
        )
        if state != last:
            changes.append((clock(), *state))
            last = state
    samples = [x for x in log if x[2] in sites]
    print(n, len(samples), flush=True)
    return i, n, h["delay"], samples, changes


def report(results):
    with open("tune-windows.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "id",
                "file",
                "AN0_return",
                "AN1_return",
                "period_ms",
                "full_windows",
                "first_change_ms",
                "C",
                "first_pair_ms",
                "last_pair_ms",
                "complete_steps",
                "min_gap_ms",
                "max_gap_ms",
                "K_OUT",
                "RF1",
            ]
        )
        for i, n, period, samples, changes in results:
            assert len(samples) % 2 == 0
            for a, b in zip(samples[::2], samples[1::2]):
                assert a[1] == 0 and b[1] == 1 and a[0] == b[0] and a[3] == b[3]
            pairs = samples[::2]
            windows = []
            for j, (t, _, _, count) in enumerate(pairs):
                if count == 32 and j + 32 <= len(pairs):
                    assert [(x[0] - t, x[3]) for x in pairs[j : j + 32]] == [
                        (k, 32 - k) for k in range(32)
                    ]
                    windows.append(t)
            assert len(windows) > 1 and all(
                y - x == period for x, y in itertools.pairwise(windows)
            )
            steps = []
            for prev, cmd in itertools.pairwise(changes):
                if cmd[0] < 500 or cmd[1:5] == prev[1:5]:
                    continue
                start = next((t for t in windows if t >= cmd[0]), None)
                if start is not None:
                    steps.append((cmd, start))
            row = [i, n, hex(samples[0][2]), hex(samples[1][2]), period, len(windows)]
            if steps:
                cmd, start = steps[0]
                gaps = [t - x[0] for x, t in steps]
                assert all(x[-2:] == cmd[-2:] for x, t in steps)
                row.extend(
                    [
                        cmd[0],
                        cmd[2],
                        start,
                        start + 31,
                        len(gaps),
                        min(gaps),
                        max(gaps),
                        *cmd[-2:],
                    ]
                )
            else:
                row.extend([""] * 9)
            w.writerow(row)


if __name__ == "__main__":
    jobs = [
        (i, n, group(p, 0), group(p, 1))
        for i, n, p in images(sys.argv[1])
        if len(sys.argv) == 2 or str(i) in sys.argv[2:]
    ]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(probe, jobs))
    report(results)
