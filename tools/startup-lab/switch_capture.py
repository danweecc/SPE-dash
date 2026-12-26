"""Continuous paired PIC32 experiments. Operates exclusively on Rig and virtual EEPROM."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from types import SimpleNamespace

from unicorn.mips_const import UC_MIPS_REG_GP

from fw import dis, group, images
from lab import BASE, PC, Rig


def trace(job, pulses=False, isolated=None, monitor=None):
    i, n, a, b = job
    if isolated is not None:
        from pathlib import Path

        lc = json.loads(Path(__file__).with_name("atu-profiles.json").read_text())[i][
            "lc"
        ]
    r = Rig((a, b))
    m = r.m
    peer = r.p
    if n.endswith("pk4"):
        m.ee[156] = 61
    m.ee[0x8029] = 0 if i in (3, 9, 11, 12, 13, 14, 20, 21) else 7
    base = 0x8001 if i == 24 else 0x8100
    m.ee[base : base + 40] = bytes([0x21, 0]) * 20
    for slot in range(55, 83):
        at = 0x10400 + slot * 3
        m.ee[at : at + 3] = bytes([slot, slot + 100, 0])
        m.ee[at + 1024 : at + 1027] = bytes([slot + 10, slot + 110, 0])
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    r.advance(1900)
    if any("CAT NONE" in line for line in m.screen()):
        r.advance(9000)
    r.press(13)
    r.advance(r.time + 420)
    p = m.rf_profile
    z = dis(a)
    k = p["read"] + 4 * p["mult"]
    j = int(z[k + 4].split()[-1], 0) & 0x7FFFF
    loc = (
        m.u.reg_read(UC_MIPS_REG_GP) + int(z[k].split(", ")[1].split("(")[0], 0)
    ) & 65535
    s = next(
        int(z[x].split()[-1], 0)
        for x in range(j, j + 1024, 4)
        if z[x].startswith("addiu")
        and z[x].split()[-1].startswith(("0x1", "0xdac"))
        and len(z[x].split()[-1]) >= 5
    )
    ix = (
        14
        if any(
            " 0xe(" in z[x] and z[x].startswith("sh ") for x in range(j, j + 1024, 4)
        )
        else 12
    )
    q = SimpleNamespace(khz=0, forward=False, drive=False)
    q.update = lambda rig: rig.board.inject(q)
    r.plant = q
    r.board.counter = True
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
            mask = ({0: 192, 5: 3, 6: 16387} if self.c is m else {5: 1, 6: 3}).get(k, 0)
            if (v ^ self.get(k, 0)) & mask:
                log(
                    ("M" if self.c is m else "P") + "ABCDEFG"[k],
                    v & mask,
                    hex(self.c.u.reg_read(PC) - BASE),
                )
            super().__setitem__(k, v)

    m.lines = Pins(m)
    peer.lines = Pins(peer)

    def watch(c, label):
        orig = c.i2c.write

        def write(t, x):
            dev = x[0] >> 1
            if len(x) >= 3:
                log(
                    label,
                    hex(dev),
                    c.i2c.chips[dev].addr() if dev in c.i2c.chips else x[1],
                    x[-1],
                    hex(c.u.reg_read(PC) - BASE),
                )
            orig(t, x)

        c.i2c.write = write

    watch(m, "MI")
    watch(peer, "PI")

    class Watch(bytearray):
        def __getitem__(self, k):
            if type(k) == int and k >= 65536:
                log("EE", hex(k))
            return super().__getitem__(k)

    m.ee = Watch(m.ee)
    wc = len(m.changes)
    prev = None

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
            r.step()
            row = int.from_bytes(m.u.mem_read(s + ix, 2), "little")
            curr = (row, m.c.get(loc), *m.pots)
            if curr != prev:
                log("state", *curr)
                prev = curr
        if isolated is not None:
            log(
                "work",
                tag,
                bytes(m.u.mem_read(lc + 2, 1) + m.u.mem_read(lc + 6, 3)).hex(),
            )
        stages.append(
            [
                tag,
                start - origin,
                dur,
                f,
                key,
                row,
                m.lines.get(5, 0) & 3,
                peer.lines.get(5, 0) & 1,
                m.screen()[-1].strip(),
            ]
        )

    initial = [[hex(k), hex(c.word), c.reg[:2]] for k, c in m.i2c.chips.items()]
    phase("key", 0, 160)
    phase("lock", 7140, 420)
    if monitor:
        monitor(r, z, s + ix)
    if isolated is not None:
        phase("excursion", 7160, isolated)
        phase("return", 7140, 2000)
        phase("unkey", 0, 500, 0)
        phase("ptt", 0, 160)
        phase("reacquire", 7140, 650)
    elif pulses:
        for dwell in (60, 100, 120, 160, 200, 240, 320):
            phase(f"pulse{dwell}", 7160, dwell)
            phase(f"back{dwell}", 7140, 750)
    else:
        phase("adjacent", 7160, 520)
        phase("reverse", 7140, 520)
        phase("up", 14200, 620)
        phase("down", 7140, 620)
        phase("release", 0, 500, 0)
        r.press(4)
        phase("ant2", 0, 650, 0)
        r.press(4)
        phase("ant1", 0, 650, 0)
    for _, t, w, v, *_ in r.trace:
        if t >= origin and (w >> 26 == 35 or v >> 26 == 16):
            events.append([t - origin, "SPI", hex(w), hex(v)])
    for t, pc, w in m.spi1:
        if t >= origin:
            events.append([t - origin, "pot", hex(w), hex(pc)])
    for t, h, old, new in m.changes[wc:]:
        events.append([t / 36000 - origin, "write", h, old, new])
    return {
        "id": i,
        "file": n,
        "initial": initial,
        "stages": stages,
        "events": sorted(events, key=lambda e: e[0]),
    }


if __name__ == "__main__":
    jobs = [(i, n, group(p, 0), group(p, 1)) for i, n, p in images(sys.argv[1])]
    with ProcessPoolExecutor(8) as pool, open(sys.argv[2], "w") as f:
        for future in as_completed([pool.submit(trace, j) for j in jobs]):
            d = future.result()
            print(d["id"], len(d["events"]), flush=True)
            f.write(json.dumps(d) + "\n")
            f.flush()
