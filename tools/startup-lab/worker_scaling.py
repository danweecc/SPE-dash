"""Measure independent native serial pairs on a single approved 2K workload."""

import argparse
import gc
import multiprocessing as mp
import os
import platform
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter

from core_matrix import compare, jobs, state_hash, trial

EXPECTED = "d8f0db4c7ca6448cc81ca3752dd2e94c8fa9a77aeeee2ba0b89d3823590b3254"


def init(job, barrier):
    global image, gate
    image, gate = job, barrier


def work(rounds):
    result = []
    for i in range(rounds):
        gc.collect()
        gate.wait(timeout=90)
        start = perf_counter()
        states, _, ms, spi, writes = trial(image, "serial")
        if (state_hash(states), ms, spi, writes) != (EXPECTED, 4200, 6897, 26):
            raise RuntimeError("worker state mismatch")
        result.append((start, perf_counter()))
    return result


def measure(job, count, rounds):
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(
        count, mp_context=ctx, initializer=init, initargs=(job, ctx.Barrier(count))
    ) as pool:
        rows = list(pool.map(work, [rounds] * count))
    spans = [max(t[1] for t in wave) - min(t[0] for t in wave) for wave in zip(*rows)]
    speed = 4.2 * count / median(spans)
    print(count, ",".join(f"{t:.4f}" for t in spans), round(speed, 3), flush=True)
    return speed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("--max-workers", type=int, default=min(24, os.cpu_count() or 1))
    p.add_argument("--counts", nargs="+", type=int)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    if a.package.name != "13_08_20_A.pk1" or not a.package.is_file():
        p.error("expected 13_08_20_A.pk1")
    (job,) = jobs(a.package)
    counts = a.counts or list(range(1, a.max_workers + 1))
    if a.rounds < 1 or not counts or min(counts) < 1 or max(counts) > 32:
        p.error("invalid sizing")
    print(
        platform.node(),
        platform.machine(),
        platform.python_version(),
        os.cpu_count(),
        flush=True,
    )
    row = compare((job, 3))
    if row["state"] != EXPECTED:
        raise RuntimeError(row)
    print(row, flush=True)
    scores = {c: measure(job, c, a.rounds) for c in counts}
    print(
        "peak",
        max(scores, key=scores.get),
        "within 5%",
        min(c for c in scores if scores[c] >= 0.95 * max(scores.values())),
    )


if __name__ == "__main__":
    main()
