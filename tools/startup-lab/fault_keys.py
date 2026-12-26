"""Compare first-dispatch key effects using paired RAM captures and the isolated Menu Lab core."""

import csv
import json
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import (
    UC_MIPS_REG_A0,
    UC_MIPS_REG_A1,
    UC_MIPS_REG_PC,
    UC_MIPS_REG_RA,
    UC_MIPS_REG_SP,
    UC_MIPS_REG_V0,
)

from fw import dis, group, images
from guard_cal import BASE, imm
from service import spans


def replay(i, n, p, root):
    from emulator import builds, new

    a = builds[i]
    d = dis(group(p, 0))
    m = json.loads(Path("keys-dispatch.json").read_text())[n]
    page = 0x8170 + imm(d[int(m["dispatch"], 16) - 4])
    key = 0x8170 + int(m["key"].split("(")[0], 0)
    keys = [
        (r["representative"], int(r["raw_hex"], 16) & 63)
        for r in csv.DictReader(Path("boot-masks.csv").read_text().splitlines())
        if r["file"] == n and r["raw_hex"] != "00"
    ]
    u, _, writes = new(i)
    reader = a.get("reader", a["writer"] + 0x218)
    fill = a.get("fill", a["writer"] + 0xFC)

    def transport(c, pc, *_):
        x = c.reg_read(UC_MIPS_REG_A0)
        if pc == BASE + reader:
            c.mem_write(c.reg_read(UC_MIPS_REG_A1) & 65535, ee[x : x + 1])
        else:
            writes.extend(range(x, x + 64))

    for off in [reader, fill]:
        if off:
            u.mem_write(0x1D000000 + off, bytes.fromhex("0800e00321100000"))
            u.hook_add(UC_HOOK_CODE, transport, begin=BASE + off, end=BASE + off)
    init = u.context_save()

    def one(k):
        u.context_restore(init)
        u.mem_write(0, ram)
        u.mem_write(0x1F800000, bytes(0x100000))
        writes.clear()
        for reg, v in [
            (UC_MIPS_REG_SP, 0xA000F000),
            (UC_MIPS_REG_RA, BASE + 0x2FF00),
            (UC_MIPS_REG_V0, 256 + k),
        ]:
            u.reg_write(reg, v)
        u.emu_start(BASE + a["start"], BASE + a["end"], count=600000)
        pc = u.reg_read(UC_MIPS_REG_PC) - BASE
        data = bytearray(u.mem_read(0, 0x2000))
        data[key] = 0
        return pc, data, spans(writes)

    for f in sorted(root.glob(f"{i:02}-*-key.ram")):
        mode = f.stem.split("-")[1]
        ram = f.read_bytes()
        ee = f.with_suffix(".ee").read_bytes()
        pc0, ref, _w0 = one(35)
        for label, k in keys:
            pc, data, w = one(k)
            ok = all(x in (a["end"], a["end"] - 4) for x in (pc, pc0))
            changed = (
                spans(j for j, (v, t) in enumerate(zip(ref, data)) if v != t)
                if data != ref
                else ""
            )
            yield [
                n,
                mode,
                label,
                f"{k + 256:X}",
                ram[page],
                data[page],
                int(ok),
                hex(pc),
                w,
                changed,
            ]


if __name__ == "__main__":
    with open("fault-keys.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "file",
                "mode",
                "keys",
                "event",
                "page_before",
                "page_after",
                "complete",
                "stop",
                "writer_addresses",
                "ram_delta",
            ]
        )
        for i, n, p in images(sys.argv[1]):
            rows = list(replay(i, n, p, Path(sys.argv[2])))
            w.writerows(rows)
            print(i, len(rows), sum(not r[6] for r in rows), flush=True)
