"""Boot each Taurus hardware fixture, then single-step the CPU1 state-zero SWR decision."""

import csv, sys
from pathlib import Path
from lab import Rig
from paired_atu import job_for
from unicorn.mips_const import UC_MIPS_REG_PC, UC_MIPS_REG_RA
from continuous import BASE
from unicorn import UC_HOOK_CODE


def boundary(job, identity):
    start, series, antenna, flags = {
        28: (0xD310, 0x3BA, 0x33E, 0x3E8),
        6: (0xD32C, 0x3CC, 0x34C, 0x3F8),
    }[job[0]]
    r = Rig(job[2:])
    m = r.m
    m.ee[156] = identity
    r.advance(2100)
    boot = " ".join(line.strip(" ~") for line in m.screen()[:6] if line.strip(" ~"))
    code = m.c.get(series) & 255
    if not code:
        yield [job[1], identity, boot, code, "", "", ""]
        return
    from matrix import CPU, dis

    c = CPU(job[2], dis(job[2]))
    c.put(series, code, 1)
    u = c.u
    # Stop before the first search helper, or on return from the abort path.
    stop = BASE + start + 0x21C
    u.hook_add(UC_HOOK_CODE, lambda u, *_: u.emu_stop(), begin=stop, end=stop)
    for swr in (349, 350, 499, 500):
        c.put(antenna, swr, 2)
        c.put(m.rf["state"], 0, 1)
        c.put(m.rf["enable"], 1, 1)
        c.put(flags, 0, 4)
        u.reg_write(UC_MIPS_REG_RA, BASE + 0x3F000)
        u.emu_start(BASE + start, BASE + 0x3F000, count=250)
        pc = u.reg_read(UC_MIPS_REG_PC)
        state = c.get(m.rf["state"]) & 255
        mask = c.get(flags)
        assert (pc, state, mask) in [(stop, 0, 0), (BASE + 0x3F000, 12, 64)], (
            hex(pc),
            state,
            mask,
        )
        yield [job[1], identity, boot, code, swr, state, hex(mask)]


if __name__ == "__main__":
    may, june, out = map(Path, sys.argv[1:])
    with out.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("package identity boot series antenna_x100 state flags".split())
        for p in (may, june):
            for identity in (61, 62, 255):
                w.writerows(boundary(job_for(p), identity))
