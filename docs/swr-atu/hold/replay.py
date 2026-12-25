"""Offline frequency lookup and EEPROM destination replay. No serial I/O."""

import csv, struct, hashlib, sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_HOOK_CODE
from unicorn.mips_const import (
    UC_MIPS_REG_GP,
    UC_MIPS_REG_RA,
    UC_MIPS_REG_SP,
    UC_MIPS_REG_A0,
    UC_MIPS_REG_A1,
    UC_MIPS_REG_V0,
    UC_MIPS_REG_PC,
)

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from emulator import builds, firmware

out = Path(__file__).resolve().parent
BASE = 0x9D000000


def study(meta):
    ident, file, sha, *params = meta
    i = int(ident)
    if i == 25 and len(sys.argv) < 3:
        return
    x = firmware(builds[i]) if i < 25 else Path(sys.argv[2]).read_bytes()
    assert hashlib.sha256(x).hexdigest() == sha
    cat, rf, lookup, sensor, band, ant, count, active, auto, manual, writer = map(
        lambda s: int(s, 16), params
    )
    b = bytearray(0x30000)
    for j in range(4, len(x) - 6, 4101):
        p = int.from_bytes(x[j : j + 2], "big") * 4096
        if p < len(b):
            b[p : p + 4096] = x[j + 2 : j + 4098]

    def word(p):
        return struct.unpack_from("<I", b, p)[0]

    def imm(p):
        return word(p) & 65535

    def calls(a, z):
        return [imm(j) * 4 for j in range(a, z, 4) if word(j) >> 26 == 3]

    base = (imm(lookup) << 16) + (imm(lookup + 4) ^ 32768) - 32768 - BASE
    size = imm(lookup + 16)
    entries = []
    for j in range(240):
        p = base + size * j
        if size == 12:
            filt, bid, slot, *limits = struct.unpack_from("<BB5H", b, p)
            idx = slot
        else:
            _, slot, filt, bid, idx = struct.unpack_from("<5H", b, p)
            limits = struct.unpack_from(
                "<4I" if size == 28 else "<4H", b, p + size - (16 if size == 28 else 8)
            )
        if idx != j:
            break
        entries.append((slot, bid, filt, *limits))
    cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    cpu.mem_map(0, 65536)
    cpu.mem_map(0x1D000000, len(b))
    cpu.mem_write(0x1D000000, bytes(b))
    cpu.mem_map(0x1F800000, 0x100000)
    cpu.reg_write(UC_MIPS_REG_GP, 0xA0008170)

    def get(a, n=2):
        return int.from_bytes(cpu.mem_read(a, n), "little")

    def put(a, v, n=1):
        cpu.mem_write(a, v.to_bytes(n, "little"))

    writes = []

    def skip(c, pc, *args):
        if pc == BASE + writer:
            writes.append((c.reg_read(UC_MIPS_REG_A0), c.reg_read(UC_MIPS_REG_A1)))
        c.reg_write(UC_MIPS_REG_V0, 0)
        c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

    ignored = {writer, 0x1818}
    for f in calls(auto, auto + 24):
        ignored.add(calls(f, f + 24)[0])
    for f in [rf, cat]:
        end = next(j for j in range(f, f + 1600, 4) if word(j) == 0x03E00008)
        ignored.update(set(calls(f, end)) - {lookup})
    for f in ignored:
        cpu.hook_add(UC_HOOK_CODE, skip, begin=BASE + f, end=BASE + f)

    def run(a, arg=0, end=0x2FF00):
        cpu.reg_write(UC_MIPS_REG_A0, arg)
        cpu.reg_write(UC_MIPS_REG_RA, BASE + end)
        cpu.reg_write(UC_MIPS_REG_SP, 0xA000F000)
        cpu.emu_start(BASE + a, BASE + end, count=5000)
        assert cpu.reg_read(UC_MIPS_REG_PC) == BASE + end, (
            i,
            hex(a),
            hex(cpu.reg_read(UC_MIPS_REG_PC)),
        )
        return cpu.reg_read(UC_MIPS_REG_V0)

    def fresh():
        cpu.mem_write(0, bytes(0x6000))
        put((band + 2) & ~1, 65535, 2)
        put(band, 8)
        if count:
            put(count, 12)
        for a in range(12):
            put(ant + 2 * a, 1, 2)
        lc = imm(auto + 4)
        put(lc + 2, 35)
        put(lc + 6, 342, 2)
        put(lc + 8, 1)

    def save():
        both = []
        for pc in [manual, auto]:
            writes.clear()
            run(pc, 0, pc + (28 if pc == manual and word(pc + 16) >> 26 != 3 else 24))
            assert len(writes) == 3, (i, hex(pc), writes)
            both.append(sorted(writes))
        assert both[0] == both[1], (i, both)
        start = both[0][0][0]
        assert [a for a, v in both[0]] == list(range(start, start + 3))
        return start

    def feed(freq, n=25):
        put(sensor, freq, 4)
        for _ in range(n):
            run(rf)

    def idx():
        return get((band + 2) & ~1)

    def slot():
        return entries[idx()][0] if idx() < len(entries) else -1

    def snap(case, freq):
        addr = save()
        cases.append([i, case, freq, idx(), slot(), hex(addr), hex(addr)])

    def clean(freq):
        p = run(lookup, freq)
        if p == 0:
            return -1
        return (p - BASE - base) // size

    for target, initial in [(28102, 28080), (28098, 28140)]:
        fresh()
        run(cat, initial)
        run(cat, target)
        snap("CAT", target)
        fresh()
        feed(target)
        snap("RF_cold", target)
        fresh()
        run(cat, initial)
        feed(initial)
        feed(target)
        snap("CAT_then_RF", target)
        fresh()
        feed(initial)
        feed(target)
        snap("RF_held", target)
        old = idx()
        for n in range(1, 13):
            run(cat, target)
            if idx() != old:
                break
        snap("CAT_after_RF_call_" + str(n), target)
        fresh()
        feed(initial)
        old = idx()
        put(active, 1)
        far = 28140 if initial == 28080 else 28080
        feed(far)
        for _ in range(12):
            run(cat, far)
        assert idx() == old, (i, idx(), old)
        put(active, 0)
        snap("active_tune_freeze", far)
    fresh()
    put(band, 4)
    feed(14020)
    for v in [14050, 14060, 14062]:
        feed(v)
        snap("20m_up", v)
    fresh()
    put(band, 4)
    feed(14020)
    feed(13960)
    snap("20m_down", 13960)
    fresh()
    feed(28080)
    feed(28116, 19)
    snap("outside_19", 28116)
    feed(28116, 1)
    snap("outside_20", 28116)
    for j, (s, bid, filt, lo, hi, left, right) in enumerate(entries):
        mid = (lo + hi) // 2
        fresh()
        put(band, bid)
        run(cat, mid)
        cc = idx()
        addr = hex(save()) if cc == j and bid < 11 else ""
        maps.append(
            [
                i,
                j,
                s,
                bid,
                filt,
                lo,
                hi,
                left,
                right,
                clean(lo),
                clean(hi),
                cc,
                addr,
                hex(base),
                size,
            ]
        )
        if bid >= 11 or cc != j:
            continue
        fresh()
        put(band, bid)
        feed(mid)
        if idx() != j:
            raise AssertionError((i, j, mid, idx()))
        startmem = bytes(cpu.mem_read(0, 0x6000))
        for label, v in [
            ("lower", left),
            ("upper", right),
            ("below", left - 1),
            ("above", right + 1),
        ]:
            dest = clean(v)
            if dest < 0 or dest >= len(entries) or entries[dest][1] != bid:
                continue
            cpu.mem_write(0, startmem)
            feed(v, 25)
            got = idx()
            expected = j if left <= v <= right else dest
            address = hex(save())
            assert got == expected or (i, j, v, got) == (25, 116, 25015, 116), (
                i,
                j,
                v,
                got,
                expected,
            )
            probes.append([i, j, label, v, dest, got, expected, address])
    import re

    bank = b"".join(
        x[j + 2 : j + 4098]
        for j in range(4, len(x) - 4100, 4101)
        if 64 <= x[j + 1] < 128
    )
    offset = re.search(
        b"".join(b".{4}" + bytes([j, 0]) for j in range(1, 11)), bank, re.S
    ).start()
    pc = next(
        j - 28
        for j in range(28, len(bank) - 4, 4)
        if struct.unpack_from("<H", bank, j)[0] == offset
    )
    num = struct.unpack_from("<H", bank, pc + 20)[0] // 6
    assert num in [10, 11, 12]
    rows = list(struct.iter_unpack("<3H", bank[offset : offset + 6 * num]))
    cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    cpu.mem_map(0, 65536)
    cpu.mem_map(0x1D000000, len(b))
    cpu.mem_write(0x1D000000, bank)
    for n, (l, h, code) in enumerate(rows):
        for v in [l - 1, l, (l + h) // 2, h, h + 1]:
            result = run(pc, v)
            assert result == next(
                (c for start, end, c in rows if start <= v <= end), 15
            ), (i, v, result)
        cats.append([i, hex(offset), hex(pc), n, l, h, code])
    print(i, len(entries), hex(base), flush=True)


maps = []
probes = []
cases = []
cats = []
for row in list(csv.reader(open(out / "profiles.csv")))[1:]:
    study(row)
for name, header, rows in [
    (
        "ranges",
        "id row slot band filter low high hold_low hold_high lookup_low_row lookup_high_row CAT_mid_row ANT1_mid_L table stride",
        maps,
    ),
    ("edges", "id origin_row edge kHz nominal_row RF_row predicted_row ANT1_L", probes),
    ("cases", "id case kHz row slot manual_L auto_L", cases),
    ("cat", "id table routine row low high identifier", cats),
]:
    with open(out / (name + ".csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(rows)
