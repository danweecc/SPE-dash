"""Count potential synchronization gaps without changing guest time."""

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core_matrix import jobs
from core_tuning import Events
from rx28 import configured


def survey(job):
    r = configured(job)
    rows = []
    with r.cores():
        for phase in ("boot", "standby"):
            observer = Events(r)
            r._slice = observer
            try:
                if phase == "boot":
                    r.advance(2100)
                    if "Standby" not in "".join(r.m.screen()):
                        r.advance(9500)
                    if "Standby" not in "".join(r.m.screen()):
                        raise ValueError(job[1])
                else:
                    r.advance(r.time + 1000)
            finally:
                del r._slice
            rows.append({"build": job[1], "phase": phase, **observer.report()})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 17))
    args = parser.parse_args()
    os.environ["SPE_FAST"] = "native"
    tasks = list(jobs(args.library))
    if not tasks:
        parser.error("no images")
    with (
        args.output.open("x", newline="") as out,
        ProcessPoolExecutor(args.workers) as pool,
    ):
        for i, rows in enumerate(pool.map(survey, tasks)):
            if i == 0:
                writer = csv.DictWriter(out, fieldnames=list(rows[0]))
                writer.writeheader()
            writer.writerows(rows)
            out.flush()


if __name__ == "__main__":
    main()
