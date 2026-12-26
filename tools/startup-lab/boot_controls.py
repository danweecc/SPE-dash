"""Controls for boot timing, remote sense and model-dependent reset ranges."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import Path, group, images
from lab import Rig
from service import spans


def run(job):
    i, n, a, b, mode, out = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    if mode == "local":
        r.board.schematic = True
    if mode == "blank":
        m.ee[156] = 255
    keys, hold, end = {
        "local": ([10], 1650, 4700),
        "invalid": ([1, 2], 1650, 2100),
        "early": ([17], 180, 1950),
        "short": ([1, 10], 850, 1950),
        "released": ([1, 10], 1150, 5400),
        "blank": ([1, 10], 1650, 5400),
        "late": ([], 0, 6200),
        "alias": ([1, 5, 10], 1650, 5400),
        "access": ([7, 11], 180, 4900),
    }[mode]
    if keys:
        r.press_contacts(keys, hold)
    r.advance(1200)
    m.changes.clear()
    r.advance(1950)
    first = m.screen()
    if mode == "late":
        r.press_contacts([1, 10], 1250)
    if mode == "access":
        for k in [17] + [16] * 8 + [17, 12]:
            r.command(k)
            r.advance(r.time + 225)
    r.advance(end)
    rec = {
        "file": n,
        "case": mode,
        "keys": keys,
        "hold": hold,
        "end": end,
        "first": first,
        "screen": m.screen(),
        "live": r.board.live,
        "writes": len(m.changes),
        "nonff": sum(x[-1] != 255 for x in m.changes),
        "addresses": spans(int(x[1], 16) for x in m.changes),
        "sample": m.changes[:300] if mode == "local" else m.changes[:12],
    }
    (out / f"{i:02}-{mode}.json").write_text(json.dumps(rec))
    print(i, mode, rec["writes"], rec["live"], rec["screen"][0], flush=True)


if __name__ == "__main__":
    ims = list(images(sys.argv[1]))
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    tasks = {
        "early": [7, 11, 24],
        "invalid": [7, 11, 24],
        "local": range(25),
        "short": [7],
        "access": [7],
        "released": [7],
        "alias": [7],
        "blank": [8, 3, 2, 20, 21, 22, 23],
        "late": [8, 3, 2, 20, 21, 22, 23],
    }
    with ProcessPoolExecutor(10) as pool:
        list(
            pool.map(
                run,
                [
                    (i, n, group(p, 0), group(p, 1), mode, out)
                    for mode, ids in tasks.items()
                    for i, n, p in ims
                    if i in ids and (len(sys.argv) == 3 or mode in sys.argv[3:])
                ],
            )
        )
