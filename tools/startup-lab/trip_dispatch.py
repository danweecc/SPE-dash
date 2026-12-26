"""Observe CPU1 alarm-dispatch call sites during a 1.4 second OPERATE control."""

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_A0

from core_matrix import jobs
from fw import dis
from lab import BASE
from paired_atu import ready
from tuning_gates import identify


def trial(job):
    d = dis(job[2])
    gates = identify(job[2])[4]
    sites = {
        k + 8: int(v.split()[-1], 16)
        for k, v in d.items()
        if gates[0] < k < gates[1] + 360
        and v in ("addiu $a0, $zero, 0x16", "addiu $a0, $zero, 0x15")
    }
    assert sorted(sites.values()) == [21, 22] and all(
        d[k].startswith("jal ") for k in sites
    )
    saved = ready(job)
    m = saved.rig.m
    events = []

    def hit(u, addr, size, _):
        event = u.reg_read(UC_MIPS_REG_A0)
        assert event == sites[addr - BASE]
        events.append((m.now / 36000, event))

    for k in sites:
        m.u.hook_add(UC_HOOK_CODE, hit, begin=BASE + k, end=BASE + k)
    m.u.ctl_flush_tb()
    rows = []
    controls = [("Drive trip", 0), ("SWR trip", 0)]
    if job[1].endswith("_15s.pk2"):
        controls.extend([("SWR trip", 200), ("none", 200)])
    for fault, reflected in controls:
        r = saved.restore()
        r.plant = None
        m.adc[5] = 75
        r.p.adc[1:3] = [500, 512 if job[1].endswith("pk4") else 0]
        with r.cores():
            r.press(13)
            r.advance(r.time + 550)
            r.setptt(1)
            r.advance(r.time + 150)
            start = r.time
            m.adc[:4] = [350, reflected, 350, reflected]
            events.clear()
            if fault != "none":
                r.board.faults.add(fault)
            r.advance(start + 1400)
            rows.append(
                {
                    "file": job[1],
                    "fault": fault,
                    "reflected_adc": reflected,
                    "first_ms": events[0][0] - start if events else "",
                    "events": " ".join(hex(e) for t, e in events),
                    "lcd": " ".join(x.strip(" ~") for x in m.screen()).strip(),
                }
            )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    with ProcessPoolExecutor(5) as pool, a.output.open("x", newline="") as out:
        for i, rows in enumerate(pool.map(trial, jobs(a.firmware))):
            if i == 0:
                w = csv.DictWriter(out, fieldnames=list(rows[0]))
                w.writeheader()
            w.writerows(rows)
            out.flush()
