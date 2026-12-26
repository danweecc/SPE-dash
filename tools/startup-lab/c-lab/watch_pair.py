"""Run a replacement receive-only CPU1 with an unmodified virtual CPU2."""

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from run import SIM, Core, build, readback

# isort: split

from core_matrix import jobs
from lab import IO
from rx28 import configured


def trial(job):
    rig = configured(job)
    p = rig.p
    m = Core(readback("1watch"), 0, 0)
    initial = bytes(p.ee)
    clocks = 0

    def advance(ms, link=True):
        nonlocal clocks
        for _ in range(ms * 2):
            m.step(18000)
            p.step(18000)
            if p.pending is not None:
                if link and p.c.get(IO + 0x5A00) & 0x8000:
                    clocks += 1
                    m.spi.append(p.pending)
                    p.spi.clear()
                    p.spi.append(0)
                    p.flag(0x81040, 128)
                p.pending = None
            if m.c.get(0x118) or m.changes:
                raise RuntimeError("observer output")

    advance(2100)
    state = m.report()
    m.c.put(SIM + 8, 12)
    advance(2)
    m.c.put(SIM + 8, 0)
    advance(2)
    key = "PEER MONITOR" in "".join(m.screen())
    ptt = []
    for press in (1, 0, 2, 0):
        rig.setptt(press)
        advance(35)
        ptt.append(str(m.c.get(SIM + 148)))
    advance(450, False)
    lost = m.report()["fault"]
    advance(450)
    return {
        "build": job[1],
        "initial_state": state["state"],
        "initial_fault": state["fault"],
        "reports": state["good"],
        "key": key,
        "ptt": " ".join(ptt),
        "clocks": clocks,
        "loss": lost,
        "restored_fault": m.report()["fault"],
        "cpu2_changed": sum(a != b for a, b in zip(initial, p.ee, strict=True)),
    }


if __name__ == "__main__":
    os.environ["SPE_FAST"] = "native"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("library", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    build(watch=True)
    with ProcessPoolExecutor(6) as pool, a.out.open("x", newline="") as f:
        for i, row in enumerate(pool.map(trial, jobs(a.library))):
            if not i:
                w = csv.DictWriter(f, fieldnames=list(row))
                w.writeheader()
            print(row, flush=True)
            w.writerow(row)
