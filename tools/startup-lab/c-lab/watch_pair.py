"""Run a replacement receive-only CPU1 with an unmodified virtual CPU2."""

import argparse
import csv
import os
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from run import SIM, Core, build, readback

# isort: split

from core_matrix import jobs
from lab import IO
from rx28 import configured


def trial(job):
    rig = configured(job)
    p = rig.p
    m = Core(readback("1watch"), 0, 0)
    m.partner = SimpleNamespace(spi=deque())
    m.c.put(SIM + 152, 1)
    from virtual_config import SIZE, commit, load_config

    stock = configured(job, cat=True)
    with stock.cores():
        stock.advance(2100)
    payloads = {
        t[2] >> 26: t[2] & 0xFFFFFF for t in stock.trace if t[2] >> 26 in (33, 34)
    }
    nv = bytearray([255]) * SIZE
    commit(nv, payloads[33], payloads[34])
    _, first, second = load_config(bytes(nv))
    m.c.put(SIM + 156, first)
    m.c.put(SIM + 160, second)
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
                    p.spi.append(m.partner.spi.popleft() if m.partner.spi else 0)
                    p.flag(0x81040, 128)
                p.pending = None
            if m.c.get(0x118) or m.changes:
                raise RuntimeError("observer output")

    advance(2100)
    for ch, khz in [(1, 14250), (0, 7100)]:
        m.c.put(SIM + 164, 1 - ch)
        advance(240)
        p.rx[ch].extend(
            bytes.fromhex("fefe00a400")
            + bytes.fromhex(f"{khz * 1000:010d}")[::-1]
            + bytes([253])
        )
        p.flag(0x81040 if ch else 0x81030, 512 if ch else 1 << 27)
        advance(400)
    state = m.report()
    cat = [m.c.get(SIM + 4 * i) for i in (35, 36)]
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
    if (
        cat != [14250, 7100]
        or state["fault"]
        or not state["sent"]
        or bytes(p.ee) != initial
    ):
        raise AssertionError((job[1], cat, state))
    advance(450, False)
    lost = m.report()["fault"]
    advance(450)
    if lost != 1 or m.report()["fault"] != 1 or bytes(p.ee) != initial:
        raise AssertionError(job[1])
    return {
        "build": job[1],
        "config": hex(first),
        "cat1": cat[0],
        "cat2": cat[1],
        "sent": state["sent"],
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
