"""Sample the P1 MAX selector during the first paired startup read and after boot."""

import csv, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unicorn import UC_HOOK_CODE
from calibration import profiles
from detector_fixtures import all_jobs
from lab import Rig
from continuous import BASE


def probe(task):
    job, identity = task
    r = Rig(job[2:])
    m = r.m
    t = profiles()[m.spec["sha"]]["t"]
    row = next(x for x in t["rows"] if x["field"] == "P1 MAX")
    sel = t["selector"]
    m.ee[156] = identity
    before = []

    def record(*args):
        before.append((r.time, m.c.get(sel) & 255, m.c.get(row["ram"]) & 255))

    pc = BASE + row["site"] + 8
    m.u.hook_add(UC_HOOK_CODE, record, begin=pc, end=pc)
    r.advance(2000)
    assert before, (job[1], hex(pc))
    return dict(
        id=job[0],
        name=job[1],
        identity=identity,
        site=hex(row["site"]),
        selector=hex(sel),
        ms=before[0][0],
        selector_at_read=before[0][1],
        raw=before[0][2],
        selector_at_2s=m.c.get(sel) & 255,
        max_at_2s=m.c.get(row["ram"]) & 255,
        calls=len(before),
    )


if __name__ == "__main__":
    data = all_jobs()
    tasks = [
        (j, int(p.stem.split("-")[1]))
        for j in data
        if not j[1].endswith("pk1")
        for p in sorted(Path(sys.argv[6]).glob(f"{j[0]}-*.ram"))
    ]
    with ProcessPoolExecutor(5) as pool, open(sys.argv[7], "w", newline="") as f:
        w = None
        for row in pool.map(probe, tasks):
            if w is None:
                w = csv.DictWriter(f, fieldnames=row, lineterminator="\n")
                w.writeheader()
            w.writerow(row)
            f.flush()
