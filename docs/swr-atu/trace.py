"""Read-only offline replay of PIC32 SWR routines. Pass extracted Menu Lab folder as first argument."""

import sys, os, hashlib, csv, struct
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from emulator import builds, firmware
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_HOOK_CODE
from unicorn.mips_const import *

out = Path(__file__).resolve().parent
BASE = 0x9D000000


def u(a):
    return struct.unpack_from("<I", b, a)[0]


def g(a):
    return (u(a) + 0x8170) & 65535


def wd(a):
    return u(a) & 65535


def op(a):
    return u(a) >> 26


def tgt(a):
    return (u(a) & 65535) * 4


def branch(a):
    return a + 4 + 4 * wd(a)


def find(a, z, p):
    return next(j for j in range(a, z, 4 if a < z else -4) if p(j))


def wr(a, v, n=1):
    cpu.mem_write(a, v.to_bytes(n, "little"))


def rd(a, n=1):
    return int.from_bytes(cpu.mem_read(a, n), "little")


def run(a, z):
    hook = cpu.hook_add(
        UC_HOOK_CODE, lambda c, *args: c.emu_stop(), begin=BASE + z, end=BASE + z
    )
    cpu.emu_start(BASE + a, BASE + 0x2FFF0, count=600)
    cpu.hook_del(hook)
    pc = cpu.reg_read(UC_MIPS_REG_PC)
    assert pc == BASE + z, (i, hex(a), hex(pc), hex(z))


def reg(n, v):
    cpu.reg_write(UC_MIPS_REG_0 + n, v)


def dump(name, rows):
    with (out / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def init():
    global cpu
    cpu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    cpu.mem_map(0, 65536)
    cpu.mem_map(0x1D000000, len(b))
    cpu.mem_write(0x1D000000, bytes(b))
    cpu.mem_map(0x1F800000, 0x100000)
    reg(28, 0xA0008170)
    reg(29, 0xA000F000)


def proc(i):
    global b
    h = builds[i]
    x = firmware(h)
    assert hashlib.sha256(x).hexdigest() == h["sha256"]
    b = bytearray(0x30000)
    for j in range(4, len(x) - 6, 4101):
        p = int.from_bytes(x[j : j + 2], "big") * 4096
        if p < len(b):
            b[p : p + 4096] = x[j + 2 : j + 4098]
    init()
    name = h["file"]
    events = [a for a in range(0x2400, 0x4000, 4) if u(a) == 0x24040015]
    fault = g(events[0] - 4)
    handler = find(
        0x9000,
        0x15000,
        lambda a: op(a) == 35
        and g(a) == fault
        and any(op(a + k) == 12 and wd(a + k) == 1 for k in [4, 8]),
    )
    frame = find(handler, handler - 200, lambda a: u(a) >> 16 == 0x27BD)
    entry = frame if i == 24 else frame - 4
    dispatch = max(
        a for a in range(handler + 4, 0x1B000, 4) if u(a) == 0xF400000 + entry // 4
    )
    assert op(dispatch - 16) == 3
    screen = g(tgt(dispatch - 16))
    mode = -struct.unpack_from("<h", b, tgt(dispatch - 16) + 4)[0]
    modecount = wd(tgt(dispatch - 16) + 8)
    if i == 24:
        operate = 0x2C7
    else:
        z = find(
            0x9000, 0x1B000, lambda a: wd(a) == 83 and op(a) == 9 and wd(a - 4) == 79
        )
        operate = g(
            find(
                z - 8,
                z - 156,
                lambda a: op(a) == 36 and (u(a) >> 16) & 31 == (u(z - 8) >> 21) & 31,
            )
        )
    clear = next(
        (
            a
            for a in range(handler - 4, handler - 100, -4)
            if u(a) >> 16 == 0xA380 and g(a) == operate
        ),
        0,
    )
    if not clear:
        print("NO DIRECT CLEAR", i)
    msg = b.find(b"SWR EXCEEDING LIMITS")
    assert msg > 0 and any(
        wd(a) == msg % 65536 for a in range(handler, handler + 32, 4)
    )
    swr = 0
    w = next(
        (
            a
            for a in range(0xD000, 0x16000, 4)
            if op(a) == 11 and wd(a) == 180 and wd(a + 8) == 170
        ),
        0,
    )
    if w:
        y = find(w - 4, w - 600, lambda a: op(a) == 11 and wd(a) == 170)
        swr = g(y - 20)
        cj = [a for a in range(w, w + 108, 4) if op(a) == 3][:2]
        tones = []
        for a in cj:
            r = tgt(a)
            data = (wd(r) & 3) * 65536 + struct.unpack_from("<h", b, r + 4)[0]
            tones.append(struct.unpack_from("<HHH", b, data))
        assert tones == [(18000, 50, 100), (18000, 50, 400)]
        gate = wd(w + 24) == 301
        wt = g(cj[0] + 4)
        ptr = g(tgt(cj[0]) + 12)
        for val in (169, 170, 179, 180, 190, 191, 200, 201, 249, 250, 9999):
            for power in (300, 301):
                for oper in (0, 1):
                    reg((u(w) >> 21) & 31, val)
                    reg((u(w - 4) >> 21) & 31, 0xA0000000)
                    wr(operate, oper)
                    wr(ptr, 0, 4)
                    wr(wt, 0)
                    if gate:
                        wr(g(w + 20), power, 2)
                    run(w, branch(cj[0] + 8))
                    pn = rd(ptr, 4)
                    tone = rd(pn - BASE + 0x1D000000 + 4, 2) if pn else 0
                    want = (
                        0
                        if val < 170 or (gate and oper and power < 301)
                        else 400 if val < 180 else 100
                    )
                    assert tone == want, (i, val, oper, power, tone, want)
                    sounds.append(
                        dict(
                            build=i,
                            swr100=val,
                            power_raw=power,
                            operate=oper,
                            pattern_gap=tone,
                            flag_after_tone_branch=rd(wt),
                        )
                    )
    else:
        gate = False
    print(i, name, hex(operate), hex(swr), hex(dispatch), flush=True)
    if w:
        screenfn = tgt(dispatch - 16)
        change = find(y, w, lambda a: op(a) == 40 and (u(a) >> 21) & 31 != 28)
        delayed = (u(change) >> 16) & 31 == 0
        baseReg = (
            u(find(change, change - 100, lambda a: u(a) & 63 == 33 and op(a) == 0))
            >> 16
        ) & 31
        level = 0x7000 + wd(change)
        tx = g(find(events[0] - 16, events[0] - 600, lambda a: op(a) == 3) + 16)
        if delayed:
            ready = g(change - 16)
            put = find(
                0x3200,
                0x4000,
                lambda a: op(a) == 40 and g(a) == ready and (u(a) >> 16) & 31 != 0,
            )
            countDown = find(put - 4, put - 84, lambda a: op(a) == 9 and wd(a) > 2)
            delay = wd(countDown)
        else:
            delay = 0
        endw = branch(cj[0] + 8)
        if wd(endw) == 250:
            endw = branch(endw + 4)

        def bypassOutput(c, pc, size, data):
            c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

        hooks = []
        for addr in set(
            tgt(a) for a in range(y, w, 4) if op(a) == 3 and tgt(a) != screenfn
        ):
            hooks.append(
                cpu.hook_add(
                    UC_HOOK_CODE, bypassOutput, begin=BASE + addr, end=BASE + addr
                )
            )
        mark = g(y + 8)
        for val in [169, 170, 179, 180, 190, 191, 200, 201, 249, 250, 9999]:
            for P in (300, 301):
                for oper in (0, 1):
                    for lev in (0, 1, 2):
                        for release in ([0, 1] if delayed else [0]):
                            cpu.mem_write(0, bytes(0x7600))
                            reg(baseReg, 0xA0007000)
                            reg((u(y - 4) >> 21) & 31, 0xA0000000)
                            wr(wd(y - 4), val, 2)
                            wr(level, lev)
                            wr(operate, oper)
                            wr(screen, mode)
                            wr(tx, 1)
                            if delayed:
                                wr(ready, release)
                            if gate:
                                wr(g(w + 20), P, 2)
                            cache = (
                                g(endw - 8)
                                if op(endw - 8) == 40 and wd(branch(cj[0] + 8)) == 250
                                else None
                            )
                            if cache:
                                wr(cache, 123)
                            run(y - 4, endw)
                            if cache:
                                assert rd(cache) == (
                                    0 if val >= 250 and not oper else 123
                                ), (i, cache, val, oper)

                            pn = rd(ptr, 4)
                            gap = rd(pn - BASE + 0x1D000000 + 4, 2) if pn else 0
                            flag = rd(wt)
                            assert flag == int(val >= 170), (i, val, flag)
                            data = dict(
                                build=i,
                                ATU100=val,
                                power_raw=P,
                                operate=oper,
                                level=lev,
                                delay_latch=release,
                                indication=rd(mark),
                                warning_flag=flag,
                                gap=gap,
                                level_after=rd(level),
                                delay_ticks=delay,
                                cache_after=rd(cache) if cache else "",
                            )
                            front.append(data)
        for hook in hooks:
            cpu.hook_del(hook)
    # Antenna-side tuning eligibility. Replay model selection and the decision separately.
    a = find(0x7700, 0xF000, lambda a: op(a) in (9, 11) and wd(a) == 350)
    p = find(a, a + 700, lambda z: wd(z) == 64 and op(z) == 13)
    ant = g(p - 20)
    status = g(p - 4)
    assert not swr or ant == swr - 2
    if op(a) == 11:
        off = 0
    elif i == 5:
        off = 16
    elif i == 20:
        off = 32
    elif i == 22:
        off = 76
    elif i in [3, 12, 13, 14, 21]:
        off = 60
    else:
        off = 24
    if off:
        assert op(a - off) == 36
    for sel in ([0, 1, 2, 3, 13, 15, 23, 24, 25, 26, 33, 35, 255] if off else [0]):
        cpu.mem_write(0, bytes(0x5000))
        reg(29, 0xA000F000)
        if off:
            wr(g(a - off), sel)
            run(a - off, a + 8 if off >= 60 else a + 28)
            threshold = cpu.reg_read(UC_MIPS_REG_A1)
        else:
            threshold = 350
        assert threshold in [350, 500], (i, sel, threshold)
        for v in [349, 350, 351, 499, 500, 501, 9999]:
            wr(status, 0, 4)
            wr(ant, v, 2)
            reg(5, threshold)
            run(p - 20, branch(p - 12) if v < threshold else p + 16)
            blocked = bool(rd(status, 4) & 64)
            assert blocked == (v >= threshold)
            tuning.append(
                dict(
                    build=i,
                    file=name,
                    compare=hex(p - 16),
                    source=hex(ant),
                    selector_ram=hex(g(a - off)) if off else "",
                    selector=sel,
                    limit100=threshold,
                    antenna100=v,
                    blocked=int(blocked),
                )
            )
    for idx, e in enumerate(events):
        start = find(e - 16, e - 600, lambda a: op(a) == 3)
        assert tgt(start) == tgt(dispatch - 16)
        end = branch(start + 8)
        state = g(start + 12)
        tx = g(start + 16)
        q = find(e - 4, e + 16, lambda a: op(a) == 3)
        queue = tgt(q)
        assert u(queue) >> 26 == 36
        head = g(queue)
        source = [
            g(a)
            for a in range(start + 20, e, 4)
            if op(a) in (36, 37) and 0x290 < g(a) < 0x600 and g(a) != tx
        ]
        typ = "pin" if idx == 0 else "warning" if max(source) > 0x400 else "ratio"
        gated = any(op(a) == 11 and wd(a) == 301 for a in range(start, e, 4))
        power = (
            max(source)
            if typ == "pin"
            else (
                min(source)
                if typ == "warning" and gated
                else max(source) if gated else 0
            )
        )
        valaddr = source[0] if idx else 0
        if typ == "ratio":
            assert valaddr == swr
        if typ == "warning":
            assert any(g(a) == valaddr and op(a) == 40 for a in range(w, w + 180, 4))
        if typ == "warning" and i != 21:
            end += 4

        def reset(value=9999, P=500, TX=1, M=mode, pin=0, comparison=0, selector=0):
            cpu.mem_write(0, bytes(0x6000))
            wr(tx, TX)
            wr(screen, M)
            wr(operate, 1)
            wr(0x1F886010, pin << 15, 4)
            if power:
                wr(power, P, 2)
            if idx == 0 and len(source) == 2:
                wr(min(source), comparison, 2)
            if typ == "ratio":
                wr(valaddr, value, 2)
            if typ == "warning":
                wr(valaddr, int(value >= 170))
            if i == 12 and not idx:
                wr(0x1A3, selector)

        def step():
            run(start - 44 if i == 12 and not idx else start, end)
            return rd(state), rd((state & ~1) + 4, 2), rd((state & ~1) + 2, 2)

        def normal():
            reset(comparison=120 if i in [9, 11] else 0)

        normal()
        s, t, unused = step()
        assert s == 1 and t > 0, (i, idx, source, s, t)
        if typ == "pin":
            wr(0x1F886010, 32768, 4)
        else:
            wr(valaddr, 0, 1 if typ == "warning" else 2)
        s, rem, gap = step()
        assert s == 2 and gap > 0, (i, idx, s, t, gap)
        normal()
        step()
        wr((state & ~1) + 4, 2, 2)
        assert step()[:2] == (1, 1)
        assert not rd(fault, 4)
        step()
        assert rd(fault, 4) == 1 and rd(head) == 1, (
            i,
            idx,
            hex(queue),
            hex(head),
            rd(head),
            rd(fault, 4),
        )
        # Replay repeated, uninterrupted ISR slices, then deliver the actual queued word.
        normal()
        hstop = cpu.hook_add(
            UC_HOOK_CODE,
            lambda c, *args: c.emu_stop(),
            begin=BASE + end,
            end=BASE + end,
        )
        for tick in range(t + 1):
            cpu.emu_start(
                BASE + (start - 44 if i == 12 and not idx else start),
                BASE + 0x2FFF0,
                count=400,
            )
            assert rd(head) == int(tick == t), (i, typ, tick)
        cpu.hook_del(hstop)
        event = rd(wd(queue + 40), 2)
        assert event == 21, (i, event)
        disp = find(
            dispatch - 20, dispatch - 0x1800, lambda j: op(j) == 10 and wd(j) == 21
        )
        reg((u(disp) >> 21) & 31, event)
        run(disp - 8 if i in [9, 11, 20] else disp, entry)

        # Run the alarm body. Elide output helpers while preserving delay-slot stores.
        def skip(c, pc, size, ctx):
            c.reg_write(UC_MIPS_REG_PC, c.reg_read(UC_MIPS_REG_RA))

        hooks = []

        def bypass(lo, hi):
            for j in range(lo, hi, 4):
                if op(j) == 3:
                    at = BASE + tgt(j)
                    hooks.append(cpu.hook_add(UC_HOOK_CODE, skip, begin=at, end=at))

        bypass(entry, handler + 48)
        run(entry, handler)
        assert rd(operate) == (0 if clear else 1), (i, typ, rd(operate))
        logger = find(handler, handler + 44, lambda a: op(a) == 3)
        run(handler, logger + 8)
        assert cpu.reg_read(UC_MIPS_REG_A0) == BASE + msg, (
            i,
            hex(cpu.reg_read(UC_MIPS_REG_A0)),
            hex(msg),
        )
        if not clear:
            # The two 2020 1.3 builds clear OPERATE through their alarm-screen followup.
            off = 0 if i == 12 else 0xB0
            bypass(0xC8A0 + off, 0xC950 + off)
            run(0xCC2C + off, 0xC950 + off)
            assert rd(operate) == 0
        for hook in hooks:
            cpu.hook_del(hook)
        # Recovery and dropout. The progress deadline continues during the grace interval.
        normal()
        step()

        def low():
            if not idx:
                wr(0x1F886010, 32768, 4)
            elif typ == "ratio":
                wr(valaddr, 169, 2)
            else:
                wr(valaddr, 0)

        low()
        for k in range(gap + 1):
            laststep = step()
        assert laststep[0] == 0, (i, idx, gap, laststep)
        normal()
        step()
        low()
        step()
        if idx == 0:
            wr(0x1F886010, 0, 4)
        elif typ == "ratio":
            wr(valaddr, 220, 2)
        else:
            wr(valaddr, 1)
        assert step()[:2] == (1, t - 2)
        normal()
        step()
        wr(tx, 0)
        assert step()[0] == 0
        normal()
        step()
        wr((state & ~1) + 4, 1, 2)
        low()
        step()
        expiry = rd(head)
        if gated:
            normal()
            step()
            wr(power, 300, 2)
            assert step()[0] == 1
            wr(power, 299, 2)
            assert step()[0] == 2
        if typ == "warning":
            latchstart = find(put, put - 400, lambda a: op(a) == 3)
            # All exits are either at the branch target or at the following instruction.
            normal()
            stop = branch(latchstart + 8)
            if any(
                op(j) in (4, 5, 20, 21) and branch(j) == stop + 4
                for j in range(latchstart, stop, 4)
            ):
                stop += 4
            hk = cpu.hook_add(
                UC_HOOK_CODE,
                lambda c, *args: c.emu_stop(),
                begin=BASE + stop,
                end=BASE + stop,
            )
            for tick in range(delay + 1):
                cpu.emu_start(BASE + latchstart, BASE + 0x2FFF0, count=400)
                assert rd(ready) == int(tick == delay), (i, tick, delay, rd(ready))
            cpu.hook_del(hk)
        testset = [dict(TX=0), dict(M=0), dict(M=mode + 1), dict(M=mode + modecount)]
        if idx == 0:
            testset += [dict(pin=1)] + [
                dict(P=p, comparison=c)
                for p in [0, 10, 11, 50, 51, 100, 101, 500]
                for c in [0, 100, 101, 500, 501]
            ]
            if i == 12:
                testset.extend(dict(selector=k) for k in [24, 25, 26])
        else:
            testset += [
                dict(value=v, P=p)
                for v in [169, 170, 179, 180, 190, 191, 200, 201, 249, 250, 9999]
                for p in (0, 299, 300, 301, 500)
            ]
        for params in testset:
            args = dict(
                value=9999,
                P=500,
                TX=1,
                M=mode,
                pin=0,
                comparison=120 if i in [9, 11] else 0,
                selector=0,
            )
            args.update(params)
            reset(**args)
            s, count, _ = step()
            tests.append(dict(build=i, path=typ, **args, armed=s, ticks=count))
        timers.append(
            dict(
                build=i,
                file=name,
                path=typ,
                entry=hex(start),
                state=hex(state),
                screen=hex(screen),
                enabled_screens=str(list(range(mode, mode + modecount))),
                tx=hex(tx),
                sources=hx2(source),
                gated=gated,
                ticks=t,
                gap=gap,
                last_tick_trip=expiry,
                post=hex(q),
                queue=hex(queue),
                fault=hex(fault),
                dispatch_call=hex(dispatch),
                handler=hex(entry),
                operate=hex(operate),
                clear=hex(clear),
                warning=hex(w),
                tone_gate=gate,
                ratio=hex(swr),
            )
        )
    # Read the actual alarm label and STATUS flag selected by each single fault bit.
    if i != 24:
        serial = find(
            z + 500,
            z + 2700,
            lambda a: wd(a) == 83
            and op(a) == 9
            and any(op(k) == 40 and wd(k) == 69 for k in range(a, a + 116, 4)),
        )
        aflag = g(find(serial - 8, serial - 44, lambda a: op(a) == 36))
        assert op(serial - 16) == 36 or aflag > 0
    else:
        aflag = None
    for bit in [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048]:
        cpu.mem_write(0, bytes(0x6000))
        wr(fault, bit, 4)
        reg(16, 1)
        reg(17, 0xFFFFFFBF)
        logfn = tgt(find(handler, handler + 44, lambda a: op(a) == 3))
        hook = cpu.hook_add(
            UC_HOOK_CODE,
            lambda c, *args: c.emu_stop(),
            begin=BASE + logfn,
            end=BASE + logfn,
        )
        last = find(
            handler + 32, handler + 560, lambda a: op(a) == 43 and g(a) == fault
        )
        cpu.emu_start(BASE + handler, BASE + last + 4, count=58)
        cpu.hook_del(hook)
        if cpu.reg_read(UC_MIPS_REG_PC) == BASE + logfn:
            m = cpu.reg_read(UC_MIPS_REG_A0) - BASE
            label = b[m : m + 48].split(bytes(1))[0].decode("ascii", errors="replace")
            if bit == 1 and aflag:
                assert rd(aflag), (i, hex(aflag), hex(serial))
            if bit == 1 or (aflag and rd(aflag)):
                alts.append(
                    dict(
                        build=i,
                        mask=hex(bit),
                        label=label,
                        serial_flag=hex(aflag) if aflag else "",
                        message_offset=hex(m),
                    )
                )
    # A separate abnormal reading can reuse the S alarm flag.
    low = next((a for a in range(0x2400, 0x4000, 4) if u(a) == 0x2404001D), 0)
    if low:
        begin = find(low - 12, low - 512, lambda a: op(a) == 3)
        end = branch(begin + 8)
        st = g(begin + 12)
        tx = g(begin + 16)
        t0 = find(low - 8, low - 100, lambda a: op(a) == 11 and wd(a) == 120)
        first = g(find(t0 - 4, t0 - 72, lambda a: op(a) == 37 and g(a) > 0x280))
        other = g(find(t0, low, lambda a: op(a) == 11 and wd(a) == 11) - 4)
        for h1, h2 in [(119, 10), (120, 11), (120, 10)]:
            cpu.mem_write(0, bytes(0x6000))
            wr(screen, mode)
            wr(operate, 1)
            wr(tx, 1)
            wr(0x181, 1)
            wr(first, h1, 2)
            wr(other, h2, 2)
            run(begin, end)
            assert rd(st) == int(h1 >= 120 and h2 < 11), (
                i,
                rd(st),
                h1,
                h2,
                hex(first),
                hex(other),
            )
        time = rd(st + 4, 2)
        assert time == 3000
        wr(st + 4, 1, 2)
        run(begin, end)
        assert rd(wd(queue + 40), 2) == 29
        alternate = rd(fault, 4)
        assert alternate in (32, 64)
        label = next(
            r["label"] for r in alts if r["build"] == i and r["mask"] == hex(alternate)
        )
        aux.append(
            dict(
                build=i,
                first_raw=hex(first),
                second_raw=hex(other),
                entry=hex(begin),
                post=hex(low),
                mask=hex(alternate),
                count=time,
                label=label,
            )
        )


def hx2(l):
    return " ".join(hex(a) for a in sorted(set(l)))


aux = []
alts = []
tuning = []
front = []
sounds = []
tests = []
timers = []
for i in range(25):
    proc(i)
for name, rows in [
    ("alternate", aux),
    ("alarm", alts),
    ("tuning", tuning),
    ("warning", front),
    ("timers", timers),
    ("probes", tests),
    ("tone", sounds),
]:
    dump(name + ".csv", rows)
