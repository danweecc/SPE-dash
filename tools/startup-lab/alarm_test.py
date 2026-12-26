from lab import Rig
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys, json


def test(args):
    path, name = args
    r = Rig(path)
    r.m.adc[5] = 75
    r.advance(1900)
    r.press(13)
    r.advance(2350)
    r.setptt(1)
    r.advance(2500)
    m, p = r.m, r.p
    before = m.events.copy()
    if name == "RA14":
        m.port[0] &= ~16384
    if name == "RA15":
        m.port[0] &= ~32768
    if name == "AL high":
        p.port[0] = 16384
    if name == "hot":
        m.adc[5] = 270
    if name == "peer hot":
        p.adc[0] = p.adc[8] = 270
    rows = []
    for t in [2600, 2900, 3500, 4000]:
        r.advance(t)
        rows.append(
            [
                t,
                m.c.get(0x3B2) & 255,
                m.c.get(0x3B8) & 255,
                hex(m.led),
                m.screen(),
                str(m.events - before),
                [p.c.get(0x1F803020), p.c.get(0x1F803220)],
            ]
        )
    return name, rows


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        d = dict(
            pool.map(
                test,
                [
                    (sys.argv[1], n)
                    for n in ("base", "RA14", "RA15", "AL high", "hot", "peer hot")
                ],
            )
        )
    Path("alarms.json").write_text(json.dumps(d, indent=1))
    for n, v in d.items():
        print(n, v[-1][:4], v[-1][4][3:6], v[-1][-1])
