"""Independently repeat EEPROM faults without a held key, then restore the transport."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

from unicorn import UC_HOOK_CODE, UcError
from unicorn.mips_const import UC_MIPS_REG_0, UC_MIPS_REG_RA

from fw import Path, dis, group, images
from lab import PC, Rig


def run(job):
    i, n, a, b, start, out, restore = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    m.ee_absent = True
    first = []

    def hit(*args):
        if not first:
            first.append(r.time)

    m.u.hook_add(UC_HOOK_CODE, hit, begin=0x9D000000 + start, end=0x9D000000 + start)
    name = f"{i:02}-{restore}"
    rec = {"i": i, "file": n, "restore": restore, "first": first, "steps": []}

    def record():
        rec["steps"].append(
            [r.time, hex(m.u.reg_read(PC)), dict(m.eeops), len(m.changes), m.screen()]
        )

    try:
        r.advance(restore)
        record()
        m.ee_absent = False
        m.c.put(0x1F805210, m.c.get(0x1F805210) & ~32768)
        r.advance(restore + 2100)
        record()
        r.press(17, hold=180)
        r.advance(restore + 2500)
        record()
    except UcError as ex:
        record()
        k = m.last - 0x9D000000
        d = dis(a)
        checks = [x for x in range(k, k + 48, 4) if d.get(x, "").startswith("teq ")]
        rec.update(
            error=str(ex),
            last=hex(k),
            caller=hex(m.u.reg_read(UC_MIPS_REG_RA) - 0x9D000008),
        )
        if checks:
            x = checks[0]
            v = int.from_bytes(a[x : x + 4], "little")
            rec["trap"] = [
                hex(x),
                d[x],
                m.u.reg_read(UC_MIPS_REG_0 + ((v >> 21) & 31)),
                m.u.reg_read(UC_MIPS_REG_0 + ((v >> 16) & 31)),
            ]
    rec["writes"] = m.changes
    (out / f"{name}.json").write_text(json.dumps(rec))
    print(name, first, rec.get("trap"), len(m.changes), flush=True)


if __name__ == "__main__":
    ims = list(images(sys.argv[1]))
    from emulator import builds

    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(5) as pool:
        list(
            pool.map(
                run,
                [
                    (i, n, group(p, 0), group(p, 1), builds[i]["start"], out, t)
                    for t in (2250, 100)
                    for i, n, p in ims
                ],
            )
        )
