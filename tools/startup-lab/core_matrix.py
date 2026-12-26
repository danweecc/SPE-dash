"""Offline regression and timing of complete C processor slices."""

import argparse
import csv
import gc
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter

from parallel_matrix import catalog, digest, load, state_hash, trial

MODES = (False, "serial", "dual")
NAMES = ("reference", "serial", "dual")


def compare(args):
    job, reps = args
    times = [[], [], []]
    ref = None
    for rep in range(reps):
        for k in range(3):
            i = (job[0] + rep + k) % 3
            gc.collect()
            state, elapsed, ms, spi, writes = trial(job, MODES[i])
            times[i].append(elapsed)
            if ref is None:
                ref = state
            if state != ref:
                raise RuntimeError(
                    (
                        job[1],
                        NAMES[i],
                        [phase for phase in state if state[phase] != ref.get(phase)],
                    )
                )
    row = {
        "build": job[1],
        "checkpoints": len(ref),
        "ms": ms,
        "spi": spi,
        "writes": writes,
        "state": state_hash(ref),
    }
    for name, measure in zip(NAMES, times):
        row[name] = round(median(measure), 6)
        row[name + "_runs"] = " ".join(f"{v:.6f}" for v in measure)
    return row


def jobs(root):
    files = (
        {p.name: p for p in root.rglob("*.pk?")} if root.is_dir() else {root.name: root}
    )
    for spec in catalog():
        if root.is_file() and root.name != spec["name"]:
            continue
        p = files[spec["name"]]
        if digest(p.read_bytes()) != spec["sha256"]:
            raise ValueError(p)
        yield (spec["id"], p.name, *load(p))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 17))
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    os.environ["SPE_FAST"] = "native"
    tasks = [(j, args.repeats) for j in jobs(args.library)]
    if not tasks or args.repeats < 1:
        parser.error("no trials")
    start = perf_counter()
    with args.out.open("x", newline="") as f, ProcessPoolExecutor(args.workers) as pool:
        rows = map(compare, tasks) if args.workers == 1 else pool.map(compare, tasks)
        for i, row in enumerate(rows):
            if not i:
                writer = csv.DictWriter(f, fieldnames=list(row) + ["workers"])
                writer.writeheader()
            writer.writerow(dict(row, workers=args.workers))
            f.flush()
            print(i, row["build"], *[row[n] for n in NAMES], flush=True)
    print("wall", perf_counter() - start)


if __name__ == "__main__":
    main()
