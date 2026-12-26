"""Compare both backends on the same private packages as rx28.py."""

import gc
import os
from concurrent.futures import ProcessPoolExecutor
from rx28 import fixture, jobs
from speed_check import snapshot


def run(job, backend):
    os.environ["SPE_FAST"] = backend
    r = fixture(job)
    rows = [snapshot(r)]
    for command, delay in [(0x90, 100), (0x80, 200), (4, 350)]:
        r.send(bytes([85, 85, 85, 1, command, command]))
        r.advance(r.time + delay)
        rows.append(snapshot(r))
    for mask in [1, 0]:
        r.setptt(mask)
        r.advance(r.time + 100)
        rows.append(snapshot(r))
    return rows


def compare(job):
    before = run(job, "python")
    gc.collect()
    after = run(job, "native")
    gc.collect()
    differences = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    print(
        job[0], job[1], len(before), "checkpoints", differences or "match", flush=True
    )
    return not differences


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(compare, jobs()))
    if len(results) != 28 or not all(results):
        raise SystemExit("incomplete or mismatched run")
