"""Replay CPU1 scanner independently and check persistence on fresh Menu Lab CPUs."""

import csv
import sys

from unicorn import UC_ARCH_MIPS, UC_MODE_MIPS32, Uc
from unicorn.mips_const import (
    UC_MIPS_REG_A0,
    UC_MIPS_REG_GP,
    UC_MIPS_REG_PC,
    UC_MIPS_REG_RA,
    UC_MIPS_REG_SP,
    UC_MIPS_REG_V0,
)

from fw import dis, group, images
from lab import display_policy


def scanner(b, d, flag):
    start = next(x for x, v in d.items() if x < 0x6000 and v == "lbu $a2, 3($a0)")
    base = b.index(bytes.fromhex("00380034002c001c")) + 104
    masks = {
        b[base - 32 * j + (31 ^ (1 << k))] & 63: 1 << (8 * j + k)
        for j in range(4)
        for k in range(5)
    }
    u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    u.mem_map(0, 65536)
    u.mem_map(0x1D000000, 0x80000)
    u.mem_write(0x1D000000, b)
    u.reg_write(UC_MIPS_REG_GP, 0xA0008170)

    def raw(k, val):
        u.mem_write(0x8170 + flag, bytes([val]))
        u.mem_write(0x6000, (0x1F1F1F1F ^ masks[k]).to_bytes(4, "little"))
        u.reg_write(UC_MIPS_REG_A0, 0xA0006000)
        u.reg_write(UC_MIPS_REG_RA, 0x9D070000)
        u.reg_write(UC_MIPS_REG_SP, 0xA000F000)
        u.emu_start(0x9D000000 + start, 0x9D070000, count=500)
        assert u.reg_read(UC_MIPS_REG_PC) == 0x9D070000
        return u.reg_read(UC_MIPS_REG_V0)

    return [" ".join(f"{raw(k, v):02X}" for k in (12, 13, 17)) for v in range(8)]


def replay(i, n, b):
    from eeprom import EEPROM
    from emulator import builds, events, new, rows

    events["@"] = 19
    d = dis(b)
    off, duration = display_policy(b)
    stores = [
        x
        for x, v in d.items()
        if v.startswith("sb ") and v.endswith(", " + hex(off) + "($gp)")
    ]

    # Decode the nearest register definition in these short renderer epilogues.
    def operation(x):
        reg = d[x].split()[1]
        if reg == "$zero,":
            return "0"
        definition = next(
            d[y]
            for y in range(x - 4, x - 64, -4)
            if d[y].startswith(("ori " + reg, "addiu " + reg))
        )
        if definition == "addiu " + reg + " $zero, 1":
            return "1"
        assert definition.startswith("ori ") and definition.endswith((", 2", ", 4"))
        return "OR" + definition[-1]

    ops = [operation(x) for x in stores]
    raw = scanner(b, d, off)
    assert raw[0] == "0C 0D 11"
    small = not n.endswith(".pk1")
    for f, s in enumerate(raw):
        display = (
            ("4C" if duration == 650 else "8C") if (f & 1 if small else f) else "0C"
        )
        assert s.split() == [
            display,
            "4D" if small and f & 2 else "0D",
            "91" if small and f & 4 else "11",
        ], (i, f, s)

    refs = [x for x, v in d.items() if v == "ori $a0, $zero, 0x8001"]
    assert len(refs) == (2 if small else 0)
    if small:
        assert d[refs[1] - 4] == f"jal 0x{0xD000000 + builds[i]['writer']:x}"

    def board():
        u, s, w = new(i, eeprom=e)
        return s, w, lambda: u.mem_read(0x8170 + off, 1)[0]

    e = EEPROM(i, builds[i])
    path = ">" * (3 if i in (9, 11, 24) else 4) + "s"
    s, w, flag = board()
    s("s")
    menu = flag()
    assert "DISPLAY SETTINGS" in rows(s(path))[0]
    lcd = flag()
    s("L")
    assert w == [0x7FFF]
    s("C")
    assert w == [0x8000]
    frame = rows(s("o"))
    assert w == ([0x8001, 0x8002] if small else [])
    assert ("STORING DATA!" in "".join(frame)) == small
    saved = " ".join(str(e.cells.get(a, "-")) for a in (0x8001, 0x8002))
    if small:
        assert saved == "111 9"
    for key in ("i", "@"):
        s, w, flag = board()
        s("s" + path + "lk")
        assert [e.cells[a] for a in (32767, 32768)] == [8, 110]
        s(key)
        assert w == [32767, 32768]
        restored = [e.cells[a] for a in w]
        assert restored == ([9, 111] if small else [16, 108 if i == 24 else 113])
        e.cells.update({32767: 9, 32768: 111})
    u, s, w = new(i)

    def read(seq):
        frame = rows(s(seq))
        return u.mem_read(0x8170 + off, 1)[0], frame[0].strip()

    vpa = read("od")[0]
    u, s, w = new(i)
    ci, title = read(("s>s" if i in (9, 11, 24) else "s>>s") + "s")
    if "CIV ADDRESS" in title:
        assert ci == 2
        before = rows(s("o"))
        assert not w and "CIV ADDRESS" in before[0]
        baud, title = read("s")
        assert "BAUD" in title and baud == 2
        s("o")
        assert not w
    else:
        ci = baud = "-"
    assert ops.count("OR4") == int(vpa == 4)
    assert ops.count("OR2") == int(bool(lcd & 2)) + int(ci == 2)
    assert ops.count("1") == 1 + menu
    return [
        n,
        f"{0x8170 + off:04X}",
        " ".join(f"{x:X}={operation(x)}" for x in stores),
        " ".join(f"{x:X}" for x in refs) or "-",
        menu,
        lcd,
        ci,
        baud,
        vpa,
        saved,
        " ".join(map(str, restored)),
        *raw,
    ]


if __name__ == "__main__":
    with open(sys.argv[2], "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "file",
                "flag_ram_hex",
                "store_offsets_hex",
                "lcd_8001_refs_hex",
                "setup",
                "lcd",
                "civ",
                "baud_after_civ",
                "operate_display",
                "saved_8001_8002",
                "recalled_7fff_8000",
                *[f"raw_D_O_S_flag_{v}" for v in range(8)],
            ]
        )
        for i, n, p in images(sys.argv[1]):
            row = replay(i, n, group(p, 0))
            print(i, row[4:9], flush=True)
            w.writerow(row)
