"""Observe when the actual forward / reflected sampling window starts."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import group, images
from relay_live import run


def probe(job):
    out = []
    run(job, samples=out)
    return out


if __name__ == "__main__":
    _, _, p = next(x for x in images(sys.argv[1]) if x[0] == 7)
    with (
        ProcessPoolExecutor(3) as pool,
        open("relay-samples.csv", "w", newline="") as f,
    ):
        w = csv.writer(f)
        w.writerow(
            [
                "delay",
                "ms",
                "pc",
                "count",
                "cmdL",
                "cmdC",
                "cmdIn",
                "actualL",
                "actualC",
                "actualIn",
                "forward",
                "reverse",
            ]
        )
        for rows in pool.map(
            probe, [(group(p, 0), group(p, 1), "auto", t) for t in (5, 35, 60)]
        ):
            assert rows
            w.writerows(rows)
            f.flush()
