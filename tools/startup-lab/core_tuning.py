"""Replay a local NanoVNA sweep and compare the whole tuning trace on three engines."""

import argparse
import csv
import json
import os
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from core_matrix import MODES, jobs, state_hash
from paired_atu import ready, run
from parallel_matrix import scheduler, snapshot
from sweep import Sweep

# One representative of each model for the additional fault cases.
REPRESENTATIVES = {7, 8, 5, 6, 25}
CASES = {
    "normal": 14050,
    "control": 7148,
    "loss": 7148,
    "high-swr": 1812,
    "drive-trip": 7148,
    "swr-trip": 7148,
}


class Events:
    """Observe real dispatch boundaries, including Compare splits, without skipping any."""

    def __init__(self, r):
        self.previous = r._slice
        self.r = r
        self.slices = self.spi = self.irq = self.quiet = self.split = 0
        self.max_quiet = self.streak = 0

    def __call__(self):
        r = self.r
        before = r.n
        irq = r.m.irqs.total() + r.p.irqs.total()
        self.previous()
        has_spi = r.n != before
        has_irq = r.m.irqs.total() + r.p.irqs.total() != irq
        self.slices += 1
        self.split += r.delta == 9000
        self.spi += has_spi
        self.irq += has_irq
        if not (has_spi or has_irq):
            self.quiet += 1
            self.streak += 1
            self.max_quiet = max(self.streak, self.max_quiet)
        else:
            self.streak = 0

    def report(self):
        return {
            k: getattr(self, k)
            for k in ("slices", "spi", "irq", "quiet", "split", "max_quiet")
        }


def observe(saved, mode, case, z):
    r = saved.restore()
    observer = Events(r)
    r._slice = observer
    trace = []
    fault = {"drive-trip": "Drive trip", "swr-trip": "SWR trip"}.get(case)

    def sample(rig, t, st, relay):
        if fault and t >= 2000:
            rig.board.faults.add(fault)
        trace.append((t, st, relay))

    try:
        with scheduler(r, mode):
            info = run(
                SimpleNamespace(restore=lambda: r),
                CASES[case],
                z,
                limit=45000,
                loss_after=2000 if case == "loss" else None,
                trace=sample,
            )
    finally:
        del r._slice
    return info, trace, observer.report(), snapshot(r)


def batch(task):
    job, loads, expected, traces = task
    saved = ready(job)
    rows = []
    for case, z in loads.items():
        if job[0] not in REPRESENTATIVES and case != "normal":
            continue
        ref = observe(saved, "serial" if expected else False, case, z)
        if expected and state_hash(ref) != expected[job[1], case]:
            raise RuntimeError((job[1], case, "historical digest mismatch"))
        for mode in MODES[2:] if expected else MODES[1:]:
            actual = observe(saved, mode, case, z)
            if actual != ref:
                labels = ("summary", "search", "events", "checkpoint")
                raise RuntimeError(
                    (
                        job[1],
                        case,
                        mode,
                        [key for key, a, b in zip(labels, actual, ref) if a != b],
                    )
                )
        info, trace, events, _ = ref
        if traces:
            (traces / f"{job[1]}-{case}.json").write_text(json.dumps([info, trace]))
        rows.append(
            dict(
                build=job[1],
                case=case,
                **info,
                **events,
                samples=len(trace),
                digest=state_hash(ref),
            )
        )
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("library", type=Path)
    p.add_argument("sweep", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 33), default=4)
    p.add_argument(
        "--control-only",
        action="store_true",
        help="repeat the 7148 kHz fault-free comparison only",
    )
    p.add_argument(
        "--recheck", type=Path, help="compare both C loops to a previous three-mode CSV"
    )
    p.add_argument(
        "--traces", type=Path, help="new folder for offline ATU policy replay"
    )
    a = p.parse_args()
    if a.traces:
        a.traces.mkdir(parents=True, exist_ok=False)
    os.environ["SPE_FAST"] = "native"
    profile = Sweep(a.sweep)
    print(sha256(a.sweep.read_bytes()).hexdigest(), flush=True)
    loads = {case: profile.impedance(f) for case, f in CASES.items()}
    tasks = [(job, loads) for job in jobs(a.library)]
    if a.control_only:
        tasks = [
            (job, {"control": loads["control"]})
            for job, _ in tasks
            if job[0] in REPRESENTATIVES
        ]
    expected = {}
    if a.recheck:
        with a.recheck.open() as f:
            expected = {(r["build"], r["case"]): r["digest"] for r in csv.DictReader(f)}
        if not expected:
            p.error("expected a populated reference CSV")
    tasks = [(job, cases, expected, a.traces) for job, cases in tasks]
    if not tasks:
        p.error("unknown firmware")
    tasks.sort(key=lambda t: t[0][0] not in REPRESENTATIVES)
    start = perf_counter()
    with a.output.open("x", newline="") as out, ProcessPoolExecutor(a.workers) as pool:
        writer = None
        from concurrent.futures import as_completed

        for item in as_completed([pool.submit(batch, t) for t in tasks]):
            rows = item.result()
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=list(rows[0]))
                writer.writeheader()
            writer.writerows(rows)
            out.flush()
            print(
                rows[0]["build"],
                len(rows),
                rows[0]["outcome"],
                rows[0]["transitions"],
                flush=True,
            )
    print("wall", perf_counter() - start)


if __name__ == "__main__":
    main()
