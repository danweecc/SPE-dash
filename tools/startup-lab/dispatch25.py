"""Continuous paired PIC32 experiments. Operates exclusively on Rig and virtual EEPROM."""

from rf_trials import *
from lab import PC, BASE
from unicorn.mips_const import UC_MIPS_REG_RA
import json


def trace(job):
    i, n, a, b, mode, case = job
    r = Rig((a, b))
    m = r.m
    peer = r.p
    identity, addr, cal = mode
    m.ee[156] = identity
    if n.endswith("pk1"):
        m.ee[0xB3] = 23
    m.ee[0x8029] = 0 if i in (3, 9, 11, 12, 13, 14, 20, 21) else 7
    m.ee[0x8100:0x8130] = bytes([0x21, 0]) * 24
    for slot in range(55, 83):
        at = 0x10400 + slot * 3
        m.ee[at : at + 3] = bytes([slot, slot + 100, 0])
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    events = []
    stages = []
    origin = r.time

    def log(*args):
        events.append([r.time - origin, *args])

    class Pins(dict):
        def __init__(self, c):
            self.c = c
            super().__init__(c.lines)

        def __setitem__(self, k, v):
            mask = (
                {0: 192, 5: 3, 6: 16387} if self.c is m else {0: 128, 5: 1, 6: 16387}
            ).get(k, 0)
            if (v ^ self.get(k, 0)) & mask:
                log(
                    ("M" if self.c is m else "P") + "ABCDEFG"[k],
                    v & mask,
                    hex(self.c.u.reg_read(PC) - BASE),
                    *(
                        [hex(self.c.u.reg_read(UC_MIPS_REG_RA) - BASE - 8)]
                        if mode != "trace"
                        else []
                    ),
                )
            super().__setitem__(k, v)

    m.lines = Pins(m)
    peer.lines = Pins(peer)

    if case == "off":
        r.board.mode(True)
    r.advance(1900)
    if any("CAT NONE" in line for line in m.screen()):
        r.advance(9000)
    log("band+" if case in ("off", "standby") else "operate")
    r.press(13)
    r.advance(r.time + 420)
    q = SimpleNamespace(khz=0, forward=False, drive=False)
    q.update = lambda rig: rig.board.inject(q)
    r.plant = q
    r.board.counter = True

    prev = None
    last = [None]
    m.adc[5] = 75
    peer.adc[1] = 500

    def phase(tag, f, dur, key=1):
        nonlocal prev
        if key != r.ptt:
            r.setptt(key)
        q.khz = f
        q.forward = q.drive = bool(f)
        m.adc[0] = m.adc[2] = 250 if f else 0
        start = r.time
        log("RF", tag, f, key)
        while r.time - start < dur:
            dt = r.time - start
            if tag == "probe":
                if not anchor and m.lines.get(5, 0) & 2:
                    anchor.append(dt)
                live = 105 <= dt < 600
                if live:
                    r.board.faults.add("SWR trip")
                if dt < 330:
                    u = m.u
                    from unicorn.mips_const import UC_MIPS_REG_SP

                    sp = u.reg_read(UC_MIPS_REG_SP) & 65535
                    stack = (
                        [
                            hex(a - BASE - 8)
                            for a in __import__("struct").unpack(
                                "<48I", u.mem_read(sp, 192)
                            )
                            if BASE <= a < BASE + 0x20000
                        ]
                        if sp < 65344
                        else []
                    )
                    log(
                        "tick",
                        hex(u.reg_read(PC) - BASE),
                        hex(u.reg_read(UC_MIPS_REG_RA) - BASE - 8),
                        *u.mem_read(0x204, 2),
                        u.mem_read(0x3D8, 1)[0],
                        u.mem_read(0x3A0, 1)[0],
                        stack,
                    )
                if case in ("SWR trip", "Drive trip", "AL high", "RD9 low"):
                    if live:
                        r.board.faults.add(case)
                    else:
                        r.board.faults.clear()
                if case == "heat":
                    m.adc[5] = 400 if live else 75
                if case == "supply":
                    peer.adc[1] = 1023 if live else 500
                if case == "link":
                    r.link = not live
                if case == "rf":
                    q.forward = q.drive = not live
                    m.adc[0] = m.adc[2] = 0 if live else 250
                    m.adc[4] = 0 if live else 180
                if case == "ptt" and dt == 105:
                    r.setptt(0)
            r.step()
            row = 0
            curr = (r.ptt, r.link, m.lines.get(6, 0) & 0x4003, *m.pots)
            if curr != prev:
                log("state", *curr)
                prev = curr
        stages.append(
            [
                tag,
                start - origin,
                dur,
                f,
                key,
                row,
                m.lines.get(0, 0) >> 7 & 1,
                m.lines.get(5, 0) & 3,
                peer.lines.get(5, 0) & 1,
                [hex(m.i2c.word(a)) for a in (32, 33, 34)],
                "|".join(x.strip(" ~") for x in m.screen()),
            ]
        )

    if i in (1, 2, 6, 7, 8, 16, 17, 18, 19):
        r.press(11)
    r.advance(r.time + 550)
    phase("key", 0, 160)
    phase("lock", 7140, case)
    m.adc[4] = 180
    anchor = []
    from unicorn import UC_HOOK_CODE
    from unicorn.mips_const import UC_MIPS_REG_A0

    def hook(u, pc, *args):
        a0 = u.reg_read(UC_MIPS_REG_A0)
        if pc - BASE == 0x18C4 and not a0:
            return
        log(
            "hook",
            hex(pc - BASE),
            a0,
            hex(u.reg_read(UC_MIPS_REG_RA) - BASE - 8),
            *u.mem_read(0x204, 2),
            u.mem_read(0x3A0, 1)[0],
            u.mem_read(0x220, 1)[0],
        )

    for pc in [
        0x1818,
        0x18C4,
        0x10668,
        0x106A0,
        0x10708,
        0x1080C,
        0x166B8,
        0x19704,
        0x19718,
        0x19728,
    ]:
        m.u.hook_add(UC_HOOK_CODE, hook, begin=BASE + pc, end=BASE + pc)
    phase("probe", 14200, 600)
    m.adc[4] = 0
    return dict(
        anchor=anchor,
        i=i,
        n=n,
        case=case,
        stages=stages,
        events=sorted(events, key=lambda e: e[0]),
        gp=hex(m.u.reg_read(UC_MIPS_REG_GP)),
    )


def safe(job):
    try:
        return trace(job)
    except Exception as e:
        return dict(i=job[0], case=job[-1], error=repr(e))


if __name__ == "__main__":
    from concurrent.futures import as_completed

    jobs = []
    for i, n, p in images(sys.argv[1]):
        from hardware import SERIES

        if i != 16:
            continue
        for case in [420, 1050]:
            jobs.append(
                (
                    i,
                    n,
                    group(p, 0),
                    group(p, 1),
                    (
                        SERIES.get(i, [61 if i == 6 else 25 if i == 3 else 13])[-1],
                        None,
                        False,
                    ),
                    case,
                )
            )
    with ProcessPoolExecutor(4) as pool, open("dispatch25.jsonl", "w") as f:
        for res in as_completed(pool.submit(safe, j) for j in jobs):
            print(json.dumps(res.result()), file=f, flush=True)
