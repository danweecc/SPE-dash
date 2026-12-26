from lab import Rig
from plant import *
import sys, json

assert swr(network(7100, 50, 0, 0, False)) == 1 and abs(swr(100) - 2) < 1e-8
assert counts(100, 25) == (250, 83)
r = Rig(sys.argv[1])
q = r.plant = Plant(speed=100, flip=True)
rows = []


def log(t):
    r.advance(t)
    row = [
        r.time,
        q.temp,
        q.lc,
        r.m.adc[0],
        r.m.adc[1],
        r.m.adc[5],
        r.m.screen()[-1],
        r.m.c.get(0x3B2) & 255,
        r.m.c.get(0x3B8) & 255,
    ]
    print(row, flush=True)
    rows.append(row)


log(1900)
r.press(13)
log(2300)
r.setptt(1)
log(2700)
log(3200)
r.setptt(0)
log(3800)
open("heat.json", "w").write(json.dumps(rows, indent=2))
assert rows[2][3] == 250 and rows[-1][3] == 0 and rows[3][1] > rows[1][1]
