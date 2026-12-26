"""Count callbacks and compare registers, expander history and EEPROM bus state."""

import argparse
import csv
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

from core_matrix import jobs
from lab import IO, UC_MEM_READ, Device
from parallel_matrix import configured, scheduler, snapshot, state_hash


def profile(job, mode):
    freq = Counter()
    original = Device.io

    def record(self, u, op, a, size, value, data):
        if data is True:
            freq[self.peer, a - IO, op == UC_MEM_READ] += 1
        return original(self, u, op, a, size, value, data)

    with patch.object(Device, "io", record):
        r = configured(job)
    result = []
    with scheduler(r, mode):
        for phase, ms in (("boot", 2100), ("next_second", 1000)):
            freq.clear()
            r.advance(r.time + ms)
            extra = []
            for c in (r.m, r.p):
                extra.append(
                    (
                        c.ptr,
                        c.bus,
                        list(c.i2c.frames),
                        c.i2c.count,
                        {addr: (m.ptr, m.reg) for addr, m in c.i2c.chips.items()},
                        c.spi,
                        c.latch,
                        c.pending,
                        c.count,
                        c.origin,
                        c.pots,
                        list(c.spi1),
                    )
                )
            result.append((phase, state_hash(snapshot(r), extra), freq.copy()))
    return result


def compare(job):
    before = profile(job, False)
    after = profile(job, "serial")
    rows = []
    for (phase, digest, ref), (phase2, digest2, test) in zip(before, after):
        if (phase, digest) != (phase2, digest2):
            raise RuntimeError((job[1], phase))
        row = {
            "file": job[1],
            "phase": phase,
            "reference": ref.total(),
            "native": test.total(),
            "state": digest,
        }
        for label, counts in (("before", ref), ("after", test)):
            for name, lo, hi in (
                ("gpio", 0x86000, 0x861C0),
                ("spi2", 0x5A00, 0x5B00),
                ("i2c1", 0x5000, 0x5100),
                ("eeprom", 0x5200, 0x5300),
                ("lcd", 0x7000, 0x7100),
            ):
                row[label + "_" + name] = sum(
                    n for (_, k, _), n in counts.items() if lo <= k < hi
                )
        rows.append(row)
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    with ProcessPoolExecutor(4) as pool, a.out.open("x", newline="") as f:
        for i, rows in enumerate(pool.map(compare, jobs(a.firmware))):
            if not i:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
            w.writerows(rows)
            f.flush()
