"""Trace the live RF selector, timer and event post without patching either CPU."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_GP

from switch_capture import group, images, trace


def run(job):
    i, name, *_ = job
    events = []

    def install(r, z, row):
        m = r.m
        start = r.time
        gp = m.u.reg_read(UC_MIPS_REG_GP)
        off = z[0x2B28].split(", ")[1]
        request = (gp + int(off.split("(")[0], 0)) & 65535
        assert "0x2b48" in z[0x2B38]
        base = (gp + int(z[0x2B34].split(", ")[1].split("(")[0], 0) - 3) & 65535
        sites = {0x2B40: "arm", 0x2B38: "guard"}
        for pc, op in z.items():
            if (
                op.startswith("sb ")
                and op.endswith(", " + off)
                and 0x17000 <= pc < 0x18000
            ):
                sites[pc] = "request"
            if 0x2B90 < pc < 0x2CC0:
                if op.startswith("sh $s0,"):
                    sites[pc] = "load"
                if op.startswith("jal ") and z.get(pc + 4, "").endswith("$zero, 3"):
                    sites[pc] = "post3"
                if op == "sb $zero, " + off:
                    sites[pc] = "clear"
        print(i, sites, flush=True)

        def hook(u, pc, size, tag):
            if r.time - start > 2160:
                return
            buf = u.mem_read(base, 4)
            t = int.from_bytes(buf[:2], "little")
            if tag == "guard" and buf[3] and events and events[-1][2] != "request":
                return
            events.append(
                [
                    name,
                    r.time - start,
                    tag,
                    hex(pc - 0x9D000000),
                    hex(request),
                    u.mem_read(request, 1)[0],
                    t,
                    buf[2],
                    buf[3],
                    int.from_bytes(u.mem_read(row, 2), "little"),
                ]
            )

        for pc, tag in sites.items():
            m.u.hook_add(
                UC_HOOK_CODE, hook, tag, begin=0x9D000000 + pc, end=0x9D000000 + pc
            )

        m.u.ctl_flush_tb()

    trace(job, isolated=160, monitor=install)
    assert [x[2] for x in events] == [
        "request",
        "guard",
        "arm",
        "load",
        "post3",
        "request",
        "guard",
        "clear",
    ], events
    assert events[4][6] == 240 and events[6][6:] == [186, 1, 1, 80], events
    return events


if __name__ == "__main__":
    jobs = [
        (i, n, group(p, 0), group(p, 1))
        for i, n, p in images(sys.argv[1])
        if i in (1, 2, 6, 7, 8, 17, 18, 19)
    ]
    with ProcessPoolExecutor(8) as pool, open("switch-race.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "file",
                "ms",
                "site",
                "pc",
                "address",
                "request",
                "count",
                "state",
                "busy",
                "row",
            ]
        )
        for ev in pool.map(run, jobs):
            w.writerows(ev)
            f.flush()
