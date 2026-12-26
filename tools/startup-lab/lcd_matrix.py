"""Matched native LCD timing with historical checkpoint verification."""

import argparse
import csv
import gc
import os
from pathlib import Path
from unittest.mock import patch

import parallel_matrix as pm
from core_matrix import jobs
from lab import Device


def measure(job, expected):
    row = {"file": job[1]}
    modes = ["serial", "dual"]
    if job[0] % 2:
        modes.reverse()
    ref = None
    for mode in modes:
        for native in [bool(job[0] % 2), not job[0] % 2]:
            checkpoints = []

            snapshot = pm.snapshot

            def capture(r, checkpoints=checkpoints, snapshot=snapshot):
                checkpoints.append(
                    tuple(
                        (
                            bytes(c.lcd),
                            c.pointer,
                            c.args.copy(),
                            c.cmd.copy(),
                            c.writes,
                            c.pm,
                            c.led,
                        )
                        for c in (r.m, r.p)
                    )
                )
                return snapshot(r)

            gc.collect()
            with (
                patch.object(Device, "native_lcd", native, create=True),
                patch.object(pm, "snapshot", capture),
            ):
                state, elapsed, ms, _, _ = pm.trial(job, mode)
            digest = pm.state_hash(state)
            if digest != expected or (ref is not None and ref != checkpoints):
                raise RuntimeError((job[1], mode, native, digest))
            ref = checkpoints
            row[mode + ("_c" if native else "_py")] = round(elapsed, 6)
    row.update(ms=ms, checkpoints=len(ref), state=digest, lcd=pm.state_hash(ref))
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("library", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    with Path(__file__).with_name("io-results.csv").open() as f:
        expected = {r["build"]: r["state"] for r in csv.DictReader(f)}
    with a.out.open("x", newline="") as f:
        for i, job in enumerate(jobs(a.library)):
            row = measure(job, expected[job[1]])
            if not i:
                w = csv.DictWriter(f, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
            f.flush()
            print(job[1], row["serial_py"], row["serial_c"], flush=True)
