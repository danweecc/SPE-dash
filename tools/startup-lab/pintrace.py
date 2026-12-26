"""Collect observed GPIO and timer SFR accesses under controlled stimulus."""

from lab import Rig, PC, BASE, IO, UC_MEM_READ, Device
import sys, csv
from pathlib import Path
from collections import defaultdict
from flash import load
from fw import dis

regs = {}
stage = "boot"
original = Device.io


def tap(self, u, op, a, size, v, data):
    k = a - IO
    original(self, u, op, a, size, v, data)
    if 0x86000 <= k < 0x861C0 or 0x600 <= k < 0x1400:
        rd = op == UC_MEM_READ
        if rd:
            v = self.c.get(a)
        pc = u.reg_read(PC) - BASE
        t = self.now / 36000
        key = (stage, self.peer, k, rd, pc)
        if key not in regs:
            regs[key] = [t, t, 0, v, v, v, v]
        b = regs[key]
        b[1] = t
        b[2] += 1
        b[4] = v
        b[5] &= v
        b[6] |= v


def run(path):
    global stage
    images = load(path)
    Device.io = tap
    r = Rig(images)
    try:
        for name, n, fn in [
            ("boot", 1900, None),
            ("operate", 450, lambda: r.press(13)),
            ("ptt1", 450, lambda: r.setptt(1)),
            ("rx", 350, lambda: r.setptt(0)),
            ("ptt2", 400, lambda: r.setptt(2)),
            ("rx2", 350, lambda: r.setptt(0)),
            ("off", 2500, lambda: r.press(10)),
        ]:
            stage = name
            if fn:
                fn()
            try:
                r.advance(r.time + n)
            except Exception as e:
                print(e)
                break
            print(
                name,
                r.time,
                [{hex(i): hex(j) for i, j in c.lines.items()} for c in [r.m, r.p]],
                r.m.screen()[4],
                flush=True,
            )
    finally:
        Device.io = original
        z = [dis(b) for b in images]
        with open("pintrace.csv", "w", newline="") as fp:
            w = csv.writer(fp)
            w.writerow(
                "stage cpu offset access pc start end count first last AND OR instruction".split()
            )
            for (s, i, k, rd, pc), b in regs.items():
                w.writerow(
                    [
                        s,
                        "MP"[i],
                        hex(k),
                        "R" if rd else "W",
                        hex(pc),
                        *b[:3],
                        *map(hex, b[3:]),
                        z[i].get(pc),
                    ]
                )


if __name__ == "__main__":
    run(sys.argv[1])
