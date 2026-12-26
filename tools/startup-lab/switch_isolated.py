"""Isolate a single short excursion on every pair plus five additional June 2026 PK2 runs."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from switch_capture import group, images, trace
from switch_times import analyse


def trial(args):
    job, dwell = args
    d = trace(job, isolated=dwell)
    work = {tag: val for _, k, *v in d["events"] if k == "work" for tag, val in [v]}
    return [{"dwell": dwell, "work": work[r["stage"]], **r} for r in analyse(d)]


if __name__ == "__main__":
    jobs = []
    for i, name, p in images(sys.argv[1]):
        job = (i, name, group(p, 0), group(p, 1))
        for t in (60, 120, 160, 200, 240, 320) if i == 7 else (160,):
            jobs.append((job, t))
    assert len(jobs) == 30
    with (
        ProcessPoolExecutor(10) as pool,
        open("switch-isolated.csv", "w", newline="", encoding="utf8") as f,
    ):
        for j, rows in enumerate(pool.map(trial, jobs)):
            if not j:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
