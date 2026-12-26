"""Offline controlled RG15 release. Menu Lab ordering from builds-lab.json."""

import sys, csv
from pathlib import Path
from lab import Rig
from flash import halves, parse
from concurrent.futures import ProcessPoolExecutor


def probe(args):
    name, images = args
    r = Rig(images)
    m, p = r.m, r.p
    signals = []
    flags = set()
    changes = []
    pm = None
    released = False
    f = ""
    try:
        while r.time < 7300:
            if not released and r.time >= 3600:
                p.port[6] = 32768
                released = True
                before = len(m.changes)
            r.step()
            if m.pm & 4 != pm:
                pm = m.pm & 4
                changes.append((r.time, pm))
            if r.time % 25 == 0:
                for s in ["Wrong Firmware", "SHUTDOWN", "STORING DATA"]:
                    if s.upper() in "".join(m.screen()).upper() and s not in flags:
                        signals.append((r.time, s))
                        flags.add(s)
    except Exception as e:
        f = str(e)
    word = [(t, (v >> 4) & 1) for _, t, _, v, *_ in r.trace if v >> 26 == 7]
    return dict(
        file=name,
        bit_before=next((b for t, b in reversed(word) if t < 3600), None),
        bit_after=next((b for t, b in word if t >= 3700), None),
        screens=str(signals),
        PM2=str(changes[:10]),
        writes=len(m.changes) - (before if released else 0),
        endPC=hex(m.last),
        error=f,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import firmware, builds

    order = [7, 24, 5, 6, 1, 2] + [i for i in range(25) if i not in (1, 2, 5, 6, 7, 24)]
    with ProcessPoolExecutor(5) as pool, open("wake.csv", "w", newline="") as f:
        for j, x in enumerate(
            pool.map(
                probe,
                [
                    (builds[i]["file"], halves(parse(firmware(builds[i]))))
                    for i in order
                ],
            )
        ):
            if not j:
                w = csv.DictWriter(f, x.keys())
                w.writeheader()
            w.writerow(x)
            f.flush()
            print(x, flush=True)
