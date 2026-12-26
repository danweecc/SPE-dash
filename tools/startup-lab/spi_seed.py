"""Check same-value startup writes with nonblank disposable EEPROM."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import group, images
from lab import Rig


def test(job):
    name, a, b = job
    r = Rig((a, b))
    r.board.schematic = True
    r.io.set(4, True)
    r.advance(2000)
    r.m.ee[192:196] = bytes.fromhex("12345678")
    before = bytes(r.m.ee)
    r.reset_cpu(0)
    r.advance(4000)
    return [
        name,
        before[192:196].hex(),
        r.m.ee[192:196].hex(),
        " ".join(f"{addr}:{old:02X}>{new:02X}" for _, addr, old, new in r.m.changes),
        sum(x != y for x, y in zip(before, r.m.ee)),
        r.remote_status()[3],
    ]


if __name__ == "__main__":
    jobs = [
        (n, group(p, 0), group(p, 1))
        for i, n, p in images(sys.argv[1])
        if i in (9, 12, 13, 14, 20)
    ]
    assert len(jobs) == 5
    with (
        ProcessPoolExecutor(5) as pool,
        open("spi-reset-seed.csv", "w", newline="") as f,
    ):
        w = csv.writer(f)
        w.writerow(
            ["file", "before_c0", "after_c0", "writes", "changed_bytes", "final_ram"]
        )
        for row in pool.map(test, jobs):
            print(row, flush=True)
            w.writerow(row)
