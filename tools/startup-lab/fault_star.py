"""Cold-start marker values on correctly identified virtual boards. No editor changes."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import Path, group, images
from lab import Rig, picture


def run(job):
    i, n, a, b, gate, value, out = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    addr = int(gate["marker"], 16)
    mirror = int(gate["marker_RAM"], 16)
    m.ee[addr] = value
    r.advance(1950)
    title = m.screen()[1].strip(" ~")
    if value == 1 and i in (5, 6, 7, 8, 9, 20):
        (out / f"{i:02}-star.ppm").write_bytes(picture(m))
    return [
        n,
        gate["marker"],
        f"{value:02X}",
        f"{m.ee[addr]:02X}",
        f"{m.u.mem_read(mirror, 1)[0]:02X}",
        sum(x[1] == hex(addr) for x in m.changes),
        int("*" in title),
        title,
    ]


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    with open("cal-gates.csv") as f:
        gates = list(csv.DictReader(f))
    jobs = [
        (i, n, group(p, 0), group(p, 1), gates[i], v, out)
        for i, n, p in images(sys.argv[1])
        if i not in (11, 24)
        for v in (255, 1, 0, 2)
    ]
    with (
        ProcessPoolExecutor(6) as pool,
        open(out / "fault-star.csv", "w", newline="") as f,
    ):
        w = csv.writer(f)
        w.writerow(
            ["file", "marker", "seed", "stored", "mirror", "writes", "star", "title"]
        )
        for row in pool.map(run, jobs):
            w.writerow(row)
            f.flush()
            print(row, flush=True)
