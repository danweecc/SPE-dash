import sys, hashlib
from pathlib import Path

out = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from emulator import *
import struct


def img(i):
    x = firmware(builds[i])
    assert hashlib.sha256(x).hexdigest() == builds[i]["sha256"]
    b = bytearray(0x30000)
    for j in range(4, len(x) - 6, 4101):
        p = int.from_bytes(x[j : j + 2], "big") * 4096
        if p < len(b):
            b[p : p + 4096] = x[j + 2 : j + 4098]
    return b


def u(a):
    return struct.unpack_from("<I", b, a)[0]


def g(a):
    return (u(a) + 0x8170) & 65535


def gp(addr, op):
    return [
        a
        for a in range(0, len(b), 4)
        if u(a) & 0xFFE0FFFF == (op << 26) | (28 << 21) | ((addr - 0x8170) & 65535)
    ]


def jc(a):
    return [j for j in range(0, len(b), 4) if u(j) == 0xF400000 + a // 4]


def hx(l):
    return [hex(i) for i in l]


def wd(a):
    return u(a) & 65535


import csv

rows = list(csv.DictReader(open(out / "tuning.csv")))


def setup(i):
    global b, start, cmp, jt, states, measure
    b = img(i)
    cmp = int(next(x["compare"] for x in rows if int(x["build"]) == i), 16)
    start = max(a for a in range(cmp - 900, cmp, 4) if jc2.get(a))

    def ptr(a):
        return u(a) & 0x3FFFF

    jt = next((a for a in range(0x10000, len(b), 4) if u(a) == 0x9D000000 + cmp - 4), 0)
    states = [ptr(jt + j * 4) for j in range(18)]
    measure = ptr(states[1]) * 4


def initA(i):
    global jc2
    blob = img(i)
    jc2 = {
        struct.unpack_from("<I", blob, a)[0] % 65536 * 4: a
        for a in range(0x2400, 0x4500, 4)
        if blob[a + 3] == 15
    }
    setup(i)


from unicorn import *
from unicorn.mips_const import *

BASE = 0x9D000000


def rd(a, n=1):
    return int.from_bytes(cpu.mem_read(a, n), "little")


def wr(a, v, n=1):
    cpu.mem_write(a, int(v).to_bytes(n, "little"))


def calls(a, z):
    return [wd(j) * 4 for j in range(a, z, 4) if u(j) >> 26 == 3]


def last(a):
    return calls(a, next(j for j in range(a, a + 360, 4) if u(j) == 0x03E00008))[-1]


def configure(i):
    global cpu, st, en, lc, band, F, R, delay, tries, ratio, passno, div
    initA(i)
    st = g(states[9] - (12 if i == 24 else 4))
    en = g(start if i == 24 else states[9] - 12)
    lc = wd(states[8] + 16)
    L = last(wd(states[1] + 68) * 4)
    C = calls(start - 72, start)[-1]
    side = wd((wd(states[8] + 52) * 4) + 8) * 4
    fn = wd(states[1] + 68) * 4
    step = calls(fn, fn + 68)[0]
    band = g(step + 12) if i != 24 else 0
    tab = wd(step + 44) + wd(step + 52) if i != 24 else 0xDAC + 10
    global table
    table = tab
    F = g(measure + 36)
    R = g(measure + (64 if i == 24 else 52))
    delay = wd(states[1] + 24)
    tries = wd(states[1] + 28)
    ratio = g(states[1] + 16)
    div = wd(wd(states[1] + 60) * 4 + 16)
    passno = g(states[8])
    cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    cpu.mem_map(0, 65536)
    cpu.mem_map(0x1D000000, len(b))
    cpu.mem_write(0x1D000000, bytes(b))
    cpu.mem_map(0x1F800000, 0x100000)
    cpu.reg_write(UC_MIPS_REG_GP, 0xA0008170)
    for a in [last(L), last(C), last(side)]:
        cpu.mem_write(0x1D000000 + a, struct.pack("<II", 0x03E00008, 0))


def reset():
    cpu.mem_write(0, bytes(0x9000))
    wr(st, 0)
    wr(en, 1)
    wr(lc + 2, 10)
    wr(lc + 6, 100, 2)


def cycle(f, r):
    wr(g(measure), 1)
    wr(F, f * 32, 4)
    wr(R, r * 32, 4)
    cpu.reg_write(UC_MIPS_REG_SP, 0xA000F000)
    cpu.reg_write(UC_MIPS_REG_RA, BASE + 0x2FF00)
    cpu.emu_start(BASE + start, BASE + 0x2FF00, count=3000)
    assert cpu.reg_read(UC_MIPS_REG_PC) == BASE + 0x2FF00, hex(
        cpu.reg_read(UC_MIPS_REG_PC)
    )
    return rd(st)


def exits(i):
    configure(i)
    a = next(
        a
        for a in range(start + 1800, 0x1B000, 4)
        if wd(a) == lc
        and u(a) >> 26 == 9
        and u(a + 4) >> 26 == 3
        and wd(a + 8) == 6
        and wd(a + 16) == 2
    )
    L, C = calls(a - 100, a)[-3:-1] if i != 24 else calls(a - 100, a)[-4:-2]

    def subs(a):
        return calls(a, next(j for j in range(a, a + 900, 4) if u(j) == 0x03E00008))

    reader = next(x for x in subs(L) if subs(C).count(x) == 2 and x < 0x5000)
    queue = calls(states[10], states[12])[-1]
    now = g(wd(states[15]) * 4)
    events = []

    def event(c, pc, size, x):
        events.append(c.reg_read(UC_MIPS_REG_A0))
        c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

    cpu.hook_add(UC_HOOK_CODE, event, begin=BASE + queue, end=BASE + queue)

    def stop(reason):
        reset()
        if reason == 13:
            cycle(250, 50)
            cycle(250, 50)
            for j in range(81):
                cycle(0, 0)
        if reason == 12:
            wr(g(states[0]), 500, 2)
            cycle(250, 50)
        if reason == 11:
            wr(g(states[0] + 12), 1)
            cycle(250, 50)
        if reason == 14:
            wr(g(states[13] + 20), 2, 4)
            cycle(250, 50)
        if reason == 9:
            cycle(250, 50)
            cycle(250, 2)
        assert rd(st) == reason, (i, reason, rd(st))
        if reason != 9:
            wr(now, 3001, 4)
            assert cycle(250, 50) == 10
        cycle(250, 50)
        assert rd(en) == 0 and events[-1] == (5 if reason == 9 else 4)

    for reason in [13, 12, 11, 14, 9]:
        stop(reason)
    reset()
    cycle(250, 50)
    wr(g(states[0]), 9999, 2)
    assert cycle(250, 2) == 9
    reset()
    cycle(250, 50)
    for k in range(8):
        assert cycle(200, 210 if i == 24 else 180) in range(1, 9)
    assert rd(ratio, 2) > 500

    def setlc(l, c, s):
        wr(lc + 2, l)
        wr(lc + 6, c, 2)
        wr(lc + 8, s)

    def getlc():
        return rd(lc + 2), rd(lc + 6, 2), rd(lc + 8)

    for value in [140, 150, 160]:
        reset()
        wr(st, 8)
        wr(ratio, 150, 2)
        setlc(12, 80, 0)
        cycle(250, 50)
        wr(st, 8)
        wr(ratio, value, 2)
        setlc(15, 90, 1)
        assert cycle(250, 50) == 9
        assert getlc() == ((12, 80, 0) if value > 150 else (15, 90, 1)), (
            i,
            value,
            getlc(),
        )
    reset()
    wr(en, 0)
    setlc(3, 4, 0)
    data = iter([35, 86, 65])

    def readbyte(c, pc, size, x):
        if pc == BASE + reader:
            wr(c.reg_read(UC_MIPS_REG_A1) & 65535, next(data))
        c.reg_write(UC_MIPS_REG_V0, 0)
        c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

    for addr in set(subs(L) + subs(C)):
        cpu.hook_add(UC_HOOK_CODE, readbyte, begin=BASE + addr, end=BASE + addr)
    for addr in (L, C):
        cpu.reg_write(UC_MIPS_REG_SP, 0xA000F000)
        cpu.reg_write(UC_MIPS_REG_RA, BASE + 0x2FF00)
        cpu.emu_start(BASE + addr, BASE + 0x2FF00, count=1000)
    assert getlc() == (35, 342, 1), (i, getlc())
    return [
        i,
        builds[i]["file"],
        hex(a - 4),
        hex(L),
        hex(C),
        hex(reader),
        *events,
        *getlc(),
    ]


with open(out / "exits.csv", "w", newline="") as h:
    w = csv.writer(h)
    w.writerow(
        "build file save_handler load_L load_C reader RF_loss high_ANT bypass status_bit_2 success L C side".split()
    )
    for i in range(25):
        w.writerow(exits(i))
