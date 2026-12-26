"""Correlate fixture antenna choices with observed expander outputs."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import group, images
from lab import Rig


def run(job):
    name, a, b, ant = job
    r = Rig((a, b))
    m = r.m
    m.ee[0x8029] = 7
    m.ee[0x8100:0x8130] = bytes([ant, 0]) * 24
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    r.advance(1900)
    if any("CAT NONE" in line for line in m.screen()):
        r.advance(9000)
    rows = []
    for state in ("rx", "tx"):
        if state == "tx":
            r.setptt(1)
            r.advance(r.time + 350)
        d = m.i2c.decode()
        rows.append(
            [
                name,
                state,
                ant,
                d["ant_mask"],
                hex(r.p.i2c.word(33)),
                m.screen()[-1].strip(),
            ]
        )
    return rows


if __name__ == "__main__":
    jobs = [
        (n, group(p, 0), group(p, 1), ant)
        for i, n, p in images(sys.argv[1])
        if i in (5, 7)
        for ant in range(1, 7 if i == 5 else 5)
    ]
    with ProcessPoolExecutor(5) as pool, open("relay-routes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "state", "antenna", "field", "peer21", "lcd"])
        for rows in pool.map(run, jobs):
            w.writerows(rows)
            f.flush()
