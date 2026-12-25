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


results = []
for i in range(25):
    configure(i)
    assert div == 3 and wd(states[1] + 48) == 102
    cutoff = wd(measure + (88 if i == 24 else 84))
    passes = [wd(a) for a in range(states[7], states[8], 4) if u(a) >> 26 == 11][-1]
    inhibit = g(states[0] + 12)

    def test(kind, p=3, limit=50000):
        reset()
        wr(table, p)
        f = 250 if i != 24 else 200
        # 250:50 and 300:60 both give exactly 1.50 after scaling.
        r = 50 if i != 24 else 60
        end = cycle(f, r)
        assert rd(ratio, 2) == 150
        n = 0
        while end < 9 and n < limit:
            if kind == "inhibit":
                wr(inhibit, 1)
            if kind == "RF loss" or (kind == "intermittent" and n % 11 != 10):
                end = cycle(0, 0)
            elif kind == "1.00":
                end = cycle(f, 0)
            elif kind == "1.01":
                end = cycle(f, 2)
            elif kind == "1.02":
                end = cycle(f, 3)
            elif kind == "flat 1.20":
                end = cycle(220 if i != 24 else 148, 20 if i != 24 else 21)
            elif kind == "same bucket":
                end = cycle(f, r + n % 2)
            elif kind == "worse":
                end = cycle(f, r + (5 if end in (2, 3, 5, 6) else 0))
            else:
                end = cycle(f, r)
            n += 1
        results.append(
            dict(
                build=i,
                file=builds[i]["file"],
                entry=hex(start),
                measurement=hex(measure),
                window=delay,
                cutoff=cutoff,
                rounds=passes,
                case=kind,
                band_id=p,
                windows_after_initial=n,
                decision_seconds=round(n * delay / 1000, 3),
                state=end,
                L=rd(lc + 2),
                C=rd(lc + 6, 2),
                side=rd(lc + 8),
                last_ratio=rd(ratio, 2),
            )
        )
        return n, end

    for p in range(4):
        assert test("flat 1.50", p)[1] == 9
    assert test("RF loss") == (81, 13)
    assert test("1.00") == (4, 9)
    assert test("1.01") == (1, 9)
    test("1.02")
    test("worse")
    assert test("inhibit", limit=1000)[1] in [2, 5]
    if i == 7:
        test("flat 1.20")
        test("same bucket")
        test("intermittent", 0)
    print(i, results[-1]["state"], flush=True)
with open(out / "atu-cases.csv", "w", newline="") as h:
    w = csv.DictWriter(h, fieldnames=results[0])
    w.writeheader()
    w.writerows(results)
configure(7)


def full(f, r, count):
    for rep in range(count):
        adc = wd(measure + 0x11C) * 4
        # Channel 0 returns F, channel 1 returns R.
        cpu.mem_write(
            0x1D000000 + adc,
            struct.pack(
                "<IIII", 0x24020000 + f, 0x24030000 + r, 0x03E00008, 0x0064100B
            ),
        )
        if rep == 0:
            cpu.ctl_remove_cache(BASE + adc, BASE + adc + 16)
        cpu.reg_write(UC_MIPS_REG_SP, 0xA000F000)
        cpu.reg_write(UC_MIPS_REG_RA, BASE + 0x2FF00)
        cpu.emu_start(BASE + start, BASE + 0x2FF00, count=3000)


reset()
wr(table, 3)
cycle(250, 50)
full(250, 50, 46)
assert (rd(st), rd(0x18D), rd(F, 4), rd(R, 4)) == (4, 1, 8000, 1600)
full(250, 50, 1)
assert (rd(st), rd(0x18D), rd(ratio, 2), rd(lc + 6, 2)) == (5, 47, 150, 101)
wr(0x1A4, 1)
full(250, 50, 47 * 50)
assert (rd(st), rd(0x18D), rd(ratio, 2), rd(lc + 6, 2)) == (5, 47, 150, 101)
wr(0x1A4, 0)
full(250, 50, 47)
assert rd(lc + 6, 2) == 102
full(0, 0, 47 * 81)
assert rd(st) == 13
configure(7)
slope = []
for width in (1, 5, 20, 50, 100, 200, 400):
    reset()
    wr(table, 3)
    cycle(250, 50)
    for n in range(1, 50000):
        err = abs(rd(lc + 2) - 10) * 5 + abs(rd(lc + 6, 2) - 100)
        r = min(140, 50 + err // width)
        if cycle(250, r) >= 9:
            break
    slope.append(
        [width, n, round(n * 0.047, 3), rd(st), rd(lc + 2), rd(lc + 6, 2), rd(ratio, 2)]
    )
with open(out / "slope.csv", "w", newline="") as h:
    w = csv.writer(h)
    w.writerow("width windows seconds state L C final100".split())
    w.writerows(slope)
