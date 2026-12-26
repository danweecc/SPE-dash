"""Compare sequential and parallel execution, one machine and pair at a time."""

import argparse
import csv
import gc
import os
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter
from statistics import median

from flash import catalog, digest, load
from rx28 import configured
from speed_check import snapshot, digest as state_hash


def scheduler(r, mode):
    if mode in ("serial", "dual"):
        return r.cores(mode == "dual")
    return r.parallel() if mode else nullcontext()


def trial(job, parallel):
    r = configured(job)
    states = {}
    elapsed = 0
    with scheduler(r, parallel):

        def advance(phase, ms):
            nonlocal elapsed
            start = perf_counter()
            r.advance(r.time + ms)
            elapsed += perf_counter() - start
            states[phase] = snapshot(r)

        advance("boot", 2100)
        if "Standby" not in "".join(r.m.screen()):
            advance("settle", 7400)
        if "Standby" not in "".join(r.m.screen()):
            raise RuntimeError((job[1], r.m.screen()))
        for phase, cmd, ms in [
            ("status", 144, 100),
            ("lcd", 128, 250),
            ("band+", 3, 400),
            ("band-", 2, 400),
            ("antenna", 4, 400),
        ]:
            r.command(cmd)
            advance(phase, ms)
        for value in (1, 0):
            r.setptt(value)
            advance("ptt" + str(value), 100)
        r.link = False
        advance("loss", 75)
        r.link = True
        advance("recovery", 275)
    return states, elapsed, r.time, r.n, len(r.m.changes)


def compare(job, repeats):
    ref = None
    times = [[], []]
    for rep in range(repeats):
        for par in [(job[0] + rep) % 2, 1 - (job[0] + rep) % 2]:
            gc.collect()
            states, wall, ms, spi, writes = trial(job, par)
            times[par].append(wall)
            if ref is None:
                ref = states
            if states != ref:
                raise RuntimeError(
                    (job[1], par, [k for k in states if ref.get(k) != states[k]])
                )
    seq, par = map(median, times)
    return dict(
        build=job[1],
        checkpoints=len(ref),
        simulated_ms=ms,
        spi=spi,
        writes=writes,
        sequential_s=round(seq, 6),
        parallel_s=round(par, 6),
        speedup=round(seq / par, 4),
        state=state_hash(ref),
        sequential_runs=" ".join(f"{v:.6f}" for v in times[0]),
        parallel_runs=" ".join(f"{v:.6f}" for v in times[1]),
    )


def tuning(job):
    """Start both runs from the same paused, sequentially booted fixture."""
    from paired_atu import ready, run
    from types import SimpleNamespace

    saved = ready(job)
    outputs = []
    for par in (job[0] % 2, 1 - job[0] % 2):
        r = saved.restore()
        trace = []
        with r.parallel() if par else nullcontext():
            result = run(
                SimpleNamespace(restore=lambda: r),
                14050,
                25 + 18j,
                limit=2000,
                trace=lambda rig, t, st, lc: trace.append((t, st, lc)),
            )
        outputs.append((result, trace, snapshot(r)))
    if outputs[0] != outputs[1]:
        raise RuntimeError((job[1], "tuning mismatch"))
    return dict(
        build=job[1],
        samples=len(trace),
        outcome=result["outcome"],
        first_ms=result["first_ms"],
        transitions=result["transitions"],
        writes=result["ee_writes"],
        state=state_hash(outputs[0]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tuning", action="store_true")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.tuning and args.repeats != 1:
        parser.error("--repeats applies to timing runs only")
    if args.repeats < 1:
        parser.error("positive repeat count required")
    os.environ["SPE_FAST"] = "native"
    if args.library.is_file():
        files = {args.library.name: args.library}
    else:
        files = {p.name: p for p in args.library.rglob("*.pk?")}
    jobs = []
    for spec in catalog():
        path = files.get(spec["name"])
        if path is None:
            if args.library.is_file():
                continue
            parser.error(f"missing firmware {spec['name']}")
        if digest(path.read_bytes()) != spec["sha256"]:
            raise ValueError(path.name)
        jobs.append((spec["id"], path.name, *load(path)))
    if not jobs:
        parser.error("expected a catalogued firmware filename")
    with args.output.open("x", newline="") as f:
        for n, job in enumerate(jobs):
            row = tuning(job) if args.tuning else compare(job, args.repeats)
            if not n:
                writer = csv.DictWriter(f, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            print(
                n,
                job[1],
                row.get("checkpoints", row.get("samples")),
                row.get("speedup", row.get("outcome")),
                flush=True,
            )


if __name__ == "__main__":
    main()
