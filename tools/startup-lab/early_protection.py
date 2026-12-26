"""Isolated MIPS threshold and dispatcher tests, no hardware interfaces."""

import json
import sys
from pathlib import Path

from unicorn import UC_ARCH_MIPS, UC_MODE_MIPS32, Uc
from unicorn.mips_const import (
    UC_MIPS_REG_GP,
    UC_MIPS_REG_PC,
    UC_MIPS_REG_RA,
    UC_MIPS_REG_SP,
)

from flash import load
from guard_map import study
from rails_replay import BASE, check


def run(path):
    b = load(path)[0]
    new = "17_C" in path.name
    entry = 0xDF10 if new else 0xD2BC
    level = 0x14FA if new else 0x1496
    tx = 0x33B if new else 0x323
    state = 0x3E8 if new else 0x3D0
    power = 0x2F6 if new else 0x2DE
    screen = 0x411 if new else 0x3F1
    clock = 0x200 if new else 0x1F8
    fault = 0x35C if new else 0x344
    ref = {
        "file": path.name,
        "handler": "0xe13c" if new else "0xd4e4",
        "tx": hex(tx),
        "fault": hex(fault),
    }
    alerts = study(None, path.name, b, ref, dispatch_only=True)
    u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    u.mem_map(0, 65536)
    u.mem_map(0x1D000000, 0x80000)
    u.mem_write(0x1D000000, b)
    u.reg_write(UC_MIPS_REG_GP, 0xA0008170)
    u.reg_write(UC_MIPS_REG_SP, 0xA000F000)

    def put(k, v, width=1):
        u.mem_write(k, v.to_bytes(width, "little"))

    def get(k, w=1):
        return int.from_bytes(u.mem_read(k, w), "little")

    from unicorn import UC_HOOK_CODE

    u.hook_add(
        UC_HOOK_CODE,
        lambda c, *args: c.emu_stop(),
        begin=BASE + 0x2FE0,
        end=BASE + 0x2FE0,
    )

    def call(pc, end=0x60000):
        u.reg_write(UC_MIPS_REG_RA, BASE + 0x60000)
        u.emu_start(BASE + pc, BASE + 0x60000, count=500)
        assert u.reg_read(UC_MIPS_REG_PC) == BASE + end, hex(u.reg_read(UC_MIPS_REG_PC))

    for addr in [0x3B3C, 0x3B4C, 0x1818] if new else [0x3A04, 0x3A14]:
        u.mem_write(0x1D000000 + addr, bytes.fromhex("0800e00300000000"))

    def duty(p, mode=2):
        u.mem_write(0, bytes(0x2000))
        put(tx, 1)
        put(screen, 18)
        put(level, mode)
        samples = []
        for elapsed in (0, 2999, 3000, 3001, 15001):
            put(clock, elapsed + 100, 4)
            put(power, p, 2)
            call(entry)
            samples.append([elapsed, get(state), get(level), get(fault + 4, 4)])
        return samples

    rows = [duty(11999), duty(12000), duty(12000, 1)]
    print(path.name, rows)
    assert (
        rows[1][2][2] == 2
        and rows[1][3][2] == 1
        and rows[0][-1][2] == 2
        and rows[2][0][1] == 0
    )
    out = {
        "file": path.name,
        "entry": hex(entry),
        "below": rows[0],
        "threshold": rows[1],
        "mid": rows[2],
        "alarm": alerts,
        "rails": check(path.name, b),
    }
    if new:

        def trip(gap=0):
            u.mem_write(0, bytes(0x2000))
            put(tx, 1)
            put(screen, 18)
            put(0x2C8, 120, 2)
            put(0x2F4, 10, 2)

            def tick():
                call(0x2EA8, 0x2FE0)

            tick()
            assert get(0x22E, 2) == 3000
            for _ in range(100):
                tick()
            if gap:
                put(0x2F4, 11, 2)
                for _ in range(gap):
                    tick()
                put(0x2F4, 10, 2)
            for _ in range(2899 - gap):
                tick()
            assert not get(fault, 4)
            tick()
            return [gap, get(fault, 4), get(0x22E, 2)]

        out["gap_trials"] = [trip(i) for i in (0, 1, 9, 10, 11, 12)]
        assert [t[1] for t in out["gap_trials"]] == [32, 32, 32, 32, 0, 0]
        print(out["gap_trials"])
    return out


if __name__ == "__main__":
    from early2k import hashes

    rows = [run(Path(sys.argv[1]) / n / (n + ".pk1")) for n in hashes]
    assert len(rows) == 2
    Path("early2k-protection.json").write_text(json.dumps(rows, indent=1))
