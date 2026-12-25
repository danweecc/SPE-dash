import sys, hashlib
from pathlib import Path

out = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from emulator import *
import struct


def img(i):
    x = firmware(builds[i])
    assert hashlib.sha256(x).hexdigest() == builds[i]["sha256"]
    b = bytearray(196608)
    for j in range(4, len(x) - 6, 4101):
        p = int.from_bytes(x[j : j + 2], "big") * 4096
        if p < len(b):
            b[p : p + 4096] = x[j + 2 : j + 4098]
    return b


def u(a):
    return struct.unpack_from("<I", b, a)[0]


def g(a):
    return u(a) + 33136 & 65535


def gp(addr, op):
    return [
        a
        for a in range(0, len(b), 4)
        if u(a) & 4292935679 == op << 26 | 28 << 21 | addr - 33136 & 65535
    ]


def jc(a):
    return [j for j in range(0, len(b), 4) if u(j) == 255852544 + a // 4]


def hx(l):
    return [hex(i) for i in l]


def wd(a):
    return u(a) & 65535


import csv

rows = list(csv.DictReader(open(out / "tuning.csv")))


def setup(i):
    global b, start, cmp, jt, states, measure
    b = img(i)
    cmp = int(next((x["compare"] for x in rows if int(x["build"]) == i)), 16)
    start = max((a for a in range(cmp - 900, cmp, 4) if jc2.get(a)))

    def ptr(a):
        return u(a) & 262143

    jt = next((a for a in range(65536, len(b), 4) if u(a) == 2634022912 + cmp - 4), 0)
    states = [ptr(jt + j * 4) for j in range(18)]
    measure = ptr(states[1]) * 4


def initA(i):
    global jc2
    blob = img(i)
    jc2 = {
        struct.unpack_from("<I", blob, a)[0] % 65536 * 4: a
        for a in range(9216, 17664, 4)
        if blob[a + 3] == 15
    }
    setup(i)


from unicorn import *
from unicorn.mips_const import *

BASE = 2634022912


def rd(a, n=1):
    return int.from_bytes(cpu.mem_read(a, n), "little")


def wr(a, v, n=1):
    cpu.mem_write(a, int(v).to_bytes(n, "little"))


def calls(a, z):
    return [wd(j) * 4 for j in range(a, z, 4) if u(j) >> 26 == 3]


def last(a):
    return calls(a, next((j for j in range(a, a + 360, 4) if u(j) == 65011720)))[-1]


def configure(i):
    global cpu, st, en, lc, band, F, R, delay, tries, ratio, passno, div
    initA(i)
    st = g(states[9] - (12 if i == 24 else 4))
    en = g(start if i == 24 else states[9] - 12)
    lc = wd(states[8] + 16)
    L = last(wd(states[1] + 68) * 4)
    C = calls(start - 72, start)[-1]
    side = wd(wd(states[8] + 52) * 4 + 8) * 4
    fn = wd(states[1] + 68) * 4
    step = calls(fn, fn + 68)[0]
    band = g(step + 12) if i != 24 else 0
    tab = wd(step + 44) + wd(step + 52) if i != 24 else 3500 + 10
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
    cpu.mem_map(486539264, len(b))
    cpu.mem_write(486539264, bytes(b))
    cpu.mem_map(528482304, 1048576)
    cpu.reg_write(UC_MIPS_REG_GP, 2684387696)
    for a in [last(L), last(C), last(side)]:
        cpu.mem_write(486539264 + a, struct.pack("<II", 65011720, 0))


def reset():
    cpu.mem_write(0, bytes(36864))
    wr(st, 0)
    wr(en, 1)
    wr(lc + 2, 10)
    wr(lc + 6, 100, 2)


def cycle(f, r):
    wr(g(measure), 1)
    wr(F, f * 32, 4)
    wr(R, r * 32, 4)
    cpu.reg_write(UC_MIPS_REG_SP, 2684416000)
    cpu.reg_write(UC_MIPS_REG_RA, BASE + 196352)
    cpu.emu_start(BASE + start, BASE + 196352, count=3000)
    assert cpu.reg_read(UC_MIPS_REG_PC) == BASE + 196352, hex(
        cpu.reg_read(UC_MIPS_REG_PC)
    )
    return rd(st)


def prep(i):
    global flag, setter, tx, filterpc, queue, outs, writer, maskfn, eventpc, txpc, rxpc
    configure(i)
    flag = g(states[0] + 12)
    writer = gp(flag, 40)[-2]
    setter = next((j for j in range(writer, writer - 400, -4) if u(j) == 666763232))
    while (
        u(setter - 4) >> 26 not in [2, 3]
        and u(setter - 8) != 65011720
        and (setter > writer - 400)
        and (u(setter - 4) >> 26 != 43)
        and (wd(setter - 4) != 32)
        and (writer - setter < 200)
    ):
        if u(setter - 4) >> 26 not in [36, 9, 15, 28, 0] or u(setter - 4) == 0:
            break
        setter -= 4
    outs = calls(setter, writer)
    maskfn = outs[-1]
    tx = g(states[16]) if i != 24 else g(setter + 84)
    filterpc = [
        a for a in gp(en, 36) if any((wd(j) == 265 for j in range(a, a + 64, 4)))
    ]
    queue = calls(states[10], states[12])[-1]
    setter = next((a for a in range(setter - 20, setter + 4, 4) if jc(a)))
    eventpc = jc(setter)
    txpc = gp(tx, 40)


def run(a, stop=196352):
    cpu.reg_write(UC_MIPS_REG_SP, 2684416000)
    cpu.reg_write(UC_MIPS_REG_RA, BASE + stop)
    cpu.emu_start(BASE + a, BASE + stop, count=8000)
    assert cpu.reg_read(UC_MIPS_REG_PC) == BASE + stop, (
        hex(a),
        hex(cpu.reg_read(UC_MIPS_REG_PC)),
    )
    return cpu.reg_read(UC_MIPS_REG_V0)


def refs(a, n):
    return [
        g(j)
        for j in range(a, a + n, 4)
        if u(j) >> 26 in [9, 36] and u(j) >> 21 & 31 == 28
    ]


def trial(i):
    prep(i)
    inp = g(outs[2])
    screen = g(states[9])
    ant = wd(outs[0] + 28)
    two = i in [4, 5, 10, 24]
    mask = refs(maskfn + 40, 32)[-1]
    rx = refs(outs[2], 112)[-1]
    stride = wd(outs[0] + 4)
    src = [
        wd(j) * 4
        for j in range(7168, 9728, 4)
        if u(j) >> 26 == 3
        and wd(j) * 4 in range(min(txpc[-3:]) - 320, max(txpc[-3:]) + 260)
    ]
    assert len(src) == 3
    fp = filterpc[0] if filterpc else 26776

    def key(event):
        cpu.reg_write(UC_MIPS_REG_V1, event)
        wr(61456, BASE + 196352, 4)
        return run(fp)

    spi = next((a for a in range(6144, 9728, 4) if u(a) >> 26 == 12 and wd(a) == 3))
    stops = [
        a + 8 for a in range(7168, 9728, 4) if u(a) >> 26 == 3 and wd(a) * 4 in src
    ]
    for j in stops:
        cpu.hook_add(
            UC_HOOK_CODE, lambda c, *_: c.emu_stop(), begin=BASE + j, end=BASE + j
        )
    ev = []

    def trap(c, pc, size, x):
        if pc == BASE + queue:
            ev.append(c.reg_read(UC_MIPS_REG_A0))
        c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

    skip = {queue, wd(eventpc[0] - 8) * 4}
    if len(outs) > 4:
        skip.add(outs[-2])
    skip.add(
        wd(next((j for j in range(writer, writer + 60, 4) if u(j) >> 26 == 2))) * 4
    )
    skip.update(set(calls(eventpc[0] - 620, eventpc[0])) - set(outs) - set(src))
    skip.discard(setter)
    for addr in skip:
        cpu.hook_add(UC_HOOK_CODE, trap, begin=BASE + addr, end=BASE + addr)

    def route(p):
        ev.clear()
        cpu.reg_write(UC_MIPS_REG_0 + (u(spi) >> 21 & 31), p)
        if i == 24:
            cpu.reg_write(UC_MIPS_REG_V1, p)
        run(8140 if i == 24 else spi, stops[p])
        if 3 in ev:
            assert key(3) == 3
            cpu.reg_write(UC_MIPS_REG_V0, 3)
            cpu.reg_write(
                UC_MIPS_REG_S2,
                2684354560 + table - (12 if wd(outs[2] + 4) == 22 else 10),
            )
            run(builds[i]["start"], eventpc[0] + 8)
        return (rd(inp), rd(tx), rd(flag), tuple(ev))

    def seed():
        reset()
        wr(screen, 0)
        wr(mask, 63)
        wr(rx, 63)
        if len(outs) == 8:
            wr(g(outs[3] + 44), 63)
        if u(outs[1]) >> 26 == 36:
            wr(g(outs[1]), stride)
        wr(table, 3)
        wr(table + wd(outs[2] + 4) if not two else table + (16 if i == 24 else 20), 4)
        for j in range(stride * 2):
            wr(ant + j * 2, 1, 2)
        wr(ant + 2 * (4 + stride * int(two)), 10, 2)
        if i != 24:
            wr(g(states[10] + 16), 1)

    seed()

    def good():
        return cycle(250, 60 if i == 24 else 50)

    def begin():
        seed()
        wr(st, 15)
        if i != 24:
            wr(en, 0)
        assert good() == 16
        assert route(1)[:3] == (0, 1, 0)
        now = g(wd(states[15]) * 4)
        if i != 24:
            assert good() == 17
        wr(now, 1600, 4)
        assert good() == 0
        assert good() == 4 and good() == 5

    def cap():
        return rd(lc + 6, 2)

    begin()
    blocked = [key(256 + k) for k in [1, 2, 3, 4, 9]]
    v = cap()
    for j in range(5):
        good()
    assert cap() != v
    route(0)
    rxkeys = [key(256 + k) for k in [1, 2, 3, 4, 9]]
    for j in range(10):
        cycle(0, 0)
    route(1)
    v = cap()
    good()
    assert cap() != v
    begin()
    route(0)
    for j in range(10):
        cycle(0, 0)
    switched = route(2)
    v = cap()
    for j in range(1000):
        assert good() == 5 and cap() == v and rd(en)
    route(0)
    route(1)
    good()
    assert cap() != v
    begin()
    route(0)
    for j in range(81):
        cycle(0, 0)
    assert rd(st) == 13

    def rxcase():
        seed()
        wr(rx, 61)
        wr(ant + 6, 33, 2)
        if i == 11:
            wr(rx, 61)
        route(1)
        good()
        good()
        v = cap()
        r = route(0)
        run(setter)
        x = rd(flag)
        for j in range(5):
            cycle(0, 0)
        route(1)
        good()
        assert rd(flag) == 0 and cap() != v
        return (x, r[2])

    assert blocked == [0] * 5 and rxkeys[:4] == [0] * 4
    x, y = rxcase()
    assert x == y == 1
    begin()
    wr(ant + 2 * (4 + stride * int(two)), 2, 2)
    route(0)
    cycle(0, 0)
    assert route(2)[:3] == (1, 1, 0)
    c = cap()
    good()
    assert cap() != c
    begin()
    wr(ant + 2 * (4 + stride * int(two)), 2, 2)
    wr(mask, 1)
    route(0)
    cycle(0, 0)
    assert route(2)[:3] == (1, 1, 1)
    c = cap()
    for _ in range(50):
        assert good() == 5 and cap() == c
    for _ in range(81):
        cycle(0, 0)
    assert rd(st) == 13
    return [
        i,
        builds[i]["file"],
        hex(flag),
        hex(setter),
        hex(writer),
        hex(eventpc[0]),
        hex(fp),
        hex(spi),
        rxkeys[4],
        y,
        switched[2],
        v,
        1000,
        50,
        rd(st),
    ]


import emulator as em


def manual(i, mode):
    ant = wd(outs[0] + 28)
    ca, k, w = new(i)
    seq = "s>>s" if i in [9, 11, 24] else "s>>>s"
    assert "MANUAL TUNE" in em.rows(k(seq))[0]

    def write(a, v):
        ca.mem_write(a, bytes([v]))

    if u(outs[1]) >> 26 == 36:
        write(g(outs[1]), wd(outs[0] + 4))
    write(ant, 1)
    write(lc + 2, 35)
    ca.mem_write(lc + 6, bytes([86, 1, 1]))

    def codes():
        return (
            ca.mem_read(lc + 2, 1)[0],
            int.from_bytes(ca.mem_read(lc + 6, 2), "little"),
            ca.mem_read(lc + 8, 1)[0],
        )

    vals = []
    queued = []

    def hook(c, pc, *a):
        if pc == BASE + queue:
            queued.append(c.reg_read(UC_MIPS_REG_A0))
        else:
            vals.append((c.reg_read(UC_MIPS_REG_A0), c.reg_read(UC_MIPS_REG_A1)))

    for addr in [builds[i]["writer"], queue]:
        ca.hook_add(UC_HOOK_CODE, hook, begin=BASE + addr, end=BASE + addr)
    if mode == "auto":
        ca.reg_write(UC_MIPS_REG_V0, 5)
        ca.reg_write(UC_MIPS_REG_RA, BASE + 196352)
        ca.reg_write(UC_MIPS_REG_SP, 2684416000)
        ca.emu_start(BASE + builds[i]["start"], BASE + builds[i]["end"], count=350000)
        return (vals, queued)
    codes_seen = []
    for ch in "LlCkLC":
        k(ch)
        codes_seen.append(codes())
    assert not vals
    assert [x[:2] for x in codes_seen] == [
        (36, 342),
        (35, 342),
        (35, 343),
        (35, 342),
        (36, 342),
        (36, 343),
    ]
    write(tx, int(mode in ("TX", "high") or isinstance(mode, int)))
    if mode == "high":
        ca.mem_write(g(states[0]), bytes([15, 39]))
    if isinstance(mode, int):
        ca.mem_write(g(states[0]), mode.to_bytes(2, "little"))
    k("d" if mode == "exit" else "t")
    if mode == "exit":
        assert 4 in queued
    return (vals, queued)


bresults = []
mresults = []
for i in range(25):
    bresults.append(trial(i))
    runs = [
        manual(i, mode) for mode in ("RX", "TX", "exit", "high", 351, 352, 501, 502)
    ]
    writes = [len(v) for v, q in runs]
    assert writes[:3] == ([3, 0, 0] if i == 24 else [0, 3, 0])
    actual = runs[int(i != 24)][0]
    assert [v for a, v in actual] == [36, 87, 65]
    automatic = dict(manual(i, "auto")[0])
    assert automatic == {actual[0][0]: 35, actual[1][0]: 86, actual[2][0]: 65}, (
        i,
        automatic,
        actual,
    )
    mresults.append(
        [
            i,
            builds[i]["file"],
            0,
            *writes,
            *[hex(a) for a, v in actual],
            int(set(automatic) == set(dict(actual))),
        ]
    )
for name, fields, data in [
    (
        "bypass",
        "id file bypass_ram refresh set_store dispatcher_call filter spi rx_tune_key rx_bypass switched_bypass stopped_C blocked_windows mask_blocked_windows loss_state",
        bresults,
    ),
    (
        "manual",
        "id file adjustment_writes RX_tune TX_tune display_exit TX_9999 TX_351 TX_352 TX_501 TX_502 L_addr C_lo_addr C_hi_addr same_as_auto",
        mresults,
    ),
]:
    with open(out / (name + ".csv"), "w", newline="") as h:
        w = csv.writer(h)
        w.writerow(fields.split())
        w.writerows(data)
print("Verified", len(bresults), "firmware profiles")
