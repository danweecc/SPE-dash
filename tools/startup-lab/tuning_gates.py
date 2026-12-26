"""Read-only application tracing. Virtual pins, virtual RAM and synthetic fixtures."""

import argparse
import csv
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_V0

from core_matrix import jobs
from fw import dis
from lab import BASE
from paired_atu import ready, run
from sweep import Sweep


def identify(b):
    d = dis(b)

    def gp(pc):
        return 0x8170 + int.from_bytes(b[pc : pc + 2], "little", signed=True)

    def imm(pc):
        return int.from_bytes(b[pc : pc + 2], "little", signed=True)

    def target(pc):
        return int(d[pc].split()[-1], 16) & 0x3FFFF

    (p,) = [
        p
        for p, v in d.items()
        if v.startswith("sltiu ")
        and v.endswith((", 4", ", 8"))
        and d.get(p - 4, "").endswith("0xff")
        and d.get(p + 8, "").startswith("sb ")
        and d.get(p + 40, "").endswith(", 8")
    ]
    assert d[p - 8].startswith("addiu ") and imm(p - 8) == 1
    ports = {
        k: mask
        for k, v in d.items()
        for mask in (14, 15)
        if k < 0x5800 and "0x6010(" in v and d.get(k + 4, "").endswith(hex(1 << mask))
    }
    assert Counter(ports.values()) == {14: 4, 15: 4}
    gates = [
        max(
            x
            for x in range(
                min(pc for pc, v in ports.items() if v == mask) - 224,
                min(pc for pc, v in ports.items() if v == mask),
                4,
            )
            if d.get(x, "").startswith("jal ")
        )
        for mask in (14, 15)
    ]
    h = target(gates[0])
    assert (
        h == target(gates[1])
        and d[h].startswith("lbu ")
        and d[h + 16].startswith("xori ")
    )
    assert all(
        d[g + 8].startswith("bnel ") and d[g + 12].startswith("sb $zero") for g in gates
    )
    return p, imm(p), gp(p + 8), ports, gates, h, gp(h), -imm(h + 4), imm(h + 8)


def study(task):
    job, z = task
    p, limit, counter, ports, gates, h, mode, lo, count = identify(job[2])
    saved = ready(job)
    r = saved.rig
    m = r.m
    cfg = m.rf
    windows = {}
    phase = None
    rounds = []

    def hook(u, pc, size, _):
        pc -= BASE
        if pc == p:
            rounds.append((m.c.ram[counter] + 1) & 255)
        if phase is None:
            return
        if pc in ports:
            windows[phase]["read" + str(ports[pc])] += 1
        elif pc != p:
            label = "drive" if pc == gates[0] + 8 else "swr"
            windows[phase][label] += 1
            if u.reg_read(UC_MIPS_REG_V0):
                windows[phase][label + "_skip"] += 1

    for k in [p, *ports, *(g + 8 for g in gates)]:
        m.u.hook_add(UC_HOOK_CODE, hook, begin=BASE + k, end=BASE + k)

    # Invalidate translations created during boot before counting branch hits.
    m.u.ctl_flush_tb()

    def sample(rig, t, st, lc):
        nonlocal phase
        if t == 2000:
            phase = "tuning"
            windows[phase] = Counter()
            m0 = m.c.ram
            windows[phase].update(
                mode=m0[mode], tx=m0[cfg["tx"]], enable=m0[cfg["enable"]], state=st
            )
            rig.board.faults.update(("Drive trip", "SWR trip"))
        if t == 2350:
            windows[phase]["pins"] = m.pins(0) & 0xC000
            rig.board.faults.clear()
            phase = None

    with r.cores():
        info = run(
            SimpleNamespace(restore=lambda: r), 14050, z, limit=45000, trace=sample
        )
    result = {
        "file": job[1],
        "compare": hex(p),
        "counter": hex(counter),
        "limit": limit,
        "rounds": " ".join(map(str, rounds)),
        "moves": info["transitions"],
        "stop": info["stop_ms"],
        "exit": info["exit_state"],
        "writes": info["ee_writes"],
        "gate": hex(h),
        "screen": hex(mode),
        "allowed": " ".join(hex(v) for v in range(lo, lo + count)),
        "drive": hex(gates[0]),
        "swr": hex(gates[1]),
    }
    for fault in ("drive", "swr"):
        r = saved.restore()
        m.adc[5] = 75
        r.p.adc[1:3] = [500, 512 if job[1].endswith("pk4") else 0]
        r.plant = None
        with r.cores():
            r.press(13)
            r.advance(r.time + 550)
            r.setptt(1)
            r.advance(r.time + 150)
            phase = fault
            windows[phase] = Counter(
                mode=m.c.ram[mode],
                tx=m.c.ram[cfg["tx"]],
                enable=m.c.ram[cfg["enable"]],
                state=m.c.ram[cfg["state"]],
            )
            m.adc[:4] = [350, 0, 350, 0]
            r.board.faults.add("Drive trip" if fault == "drive" else "SWR trip")
            r.advance(r.time + (1400 if job[1].endswith(".pk1") else 350))
            windows[phase]["pins"] = m.pins(0) & 0xC000
            result[fault + "_lcd"] = " ".join(x.strip(" ~") for x in m.screen()).strip()
            phase = None
    for name, v in windows.items():
        for field in (
            "mode",
            "tx",
            "enable",
            "state",
            "pins",
            "drive",
            "drive_skip",
            "read14",
            "swr",
            "swr_skip",
            "read15",
        ):
            result[name + "_" + field] = v[field]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("sweep", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, default=5)
    p.add_argument("--pk1-only", action="store_true")
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    z = Sweep(a.sweep).impedance(14050)
    with ProcessPoolExecutor(a.workers) as pool, a.output.open("x", newline="") as out:
        for i, row in enumerate(
            pool.map(
                study,
                [
                    (j, z)
                    for j in jobs(a.firmware)
                    if not a.pk1_only or j[1].endswith(".pk1")
                ],
            )
        ):
            if not i:
                w = csv.DictWriter(out, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
            out.flush()
            print(
                row["file"],
                row["rounds"],
                row["tuning_mode"],
                row["tuning_drive_skip"],
                flush=True,
            )
