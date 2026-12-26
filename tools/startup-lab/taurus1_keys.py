"""Isolated June 1K Taurus profile for disposable paired LCD and EEPROM trials."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

from flash import catalog, digest, halves, parse, require
from fw import dis
from keys_scan import scan
from lab import KEYS, Rig
from service import spans


def rig(data, identity):
    require(
        digest(data)
        == "c551e8b1e1d4ebecbbe643345d9ffb2d37fe65c73cfcd1f12a134abcf7ca8a55",
        "expected June PK5",
    )
    a, b = halves(parse(data))
    peer = catalog()[6]["images"][1]
    require(digest(b) == peer["sha"], "peer")
    spec = {
        "sha": digest(a),
        "irq": 0x1CB38,
        "end": 0x1CE0C,
        "entry": 0x18BBC,
        "lat": [0x7440, 0xB8B8, 0x16D58, 0x17084],
    }
    with patch(
        "continuous.catalog",
        return_value=[{"images": [spec, peer], "name": "08_06_26_A_T.pk5"}],
    ):
        r = Rig((a, b))
    r.m.ee[156] = identity
    return r


def run(job):
    data, name, identity, keys = job
    r = rig(data, identity)
    m = r.m
    m.ee[0x48:0x4C] = bytes(4)
    if name in ("reset", "clear", "serialize"):
        m.ee[177] = 1
    if name == "time":
        m.ee[0x48:0x4C] = bytes([1, 2, 3, 4])
    if name == "reset":
        m.ee[0x104B4] = 31
    result = []
    for k in [0, *keys]:
        m.changes.clear()
        old = bytes(m.ee)
        if not k:
            t = 1950
            label = "startup"
        elif type(k) == tuple:
            hold = 255 if 11 in k or 14 in k else 2200 if 10 in k else 1210
            r.press_contacts(k, hold)
            t = hold + (5000 if name == "reset" else 300)
            label = " + ".join(KEYS[j - 1] for j in k)
        elif k == -3:
            t = 3000
            label = "wait"
        elif k < 0:
            r.setptt(int(k == -1))
            t = 600
            label = "PTT" if k == -1 else "release"
        else:
            r.press(k)
            t = 1550 if k == 12 else 525 if k in (13, 14) else 365
            label = KEYS[k - 1]
        r.advance(r.time + t)
        loc = [int(x[1], 16) for x in m.changes]
        changed = [j for j in sorted(set(loc)) if old[j] != m.ee[j]]
        result.append(
            {
                "key": label,
                "lcd": "|".join(line.strip(" ~") for line in m.screen()),
                "writes": len(loc),
                "addresses": spans(loc),
                "changed": spans(changed),
                "values": {hex(j): [old[j], m.ee[j]] for j in changed[:15]},
                "marker": m.ee[177],
            }
        )
    print(name, result[-1]["lcd"], flush=True)
    return {"case": name, "identity": identity, "steps": result}


def menu(i):
    return [17] + [16] * i + [17]


if __name__ == "__main__":
    data = Path(sys.argv[1]).read_bytes()
    rig(data, 100)
    a, b = halves(parse(data))
    log = menu(8)
    arm = [(11, 7)]
    service = [(12, 8), 16, 17, 16, 17]
    cases = {
        "main": [13] + service + [6, 16, 12, 6, 16],
        "volts": [13, 12] + service + [6, 16],
        "standby": [(12, 8), -1, 16, 15, -2],
        "manual": menu(3) + [(12, 8), 16, 15],
        "lcd": [(12, 1)],
        "log": arm + log + [(12, 6), 12, 12, 14, 14, 13],
        "unarmed": log + [(12, 6), 12, 14, 13],
        "reset": [(10, 1)],
        "clear": arm + log + [(9, 13)],
        "serialize": arm + log + [(10, 4)],
        "config": menu(0) + [(10, 4)],
        "other": [(12, 7), (10, 7)],
        "coarse": menu(3) + [(k, j) for k in (11, 14) for j in (8, 7, 6, 5)],
        "info": [14, 14, (12, 5)],
    }
    if "--extra" in sys.argv:
        cases = {
            "time": menu(0) + [(10, 4)],
            "bare": arm + log + [12, 12, 14, 14, 13],
            "serialize": cases["serialize"] + [-3],
            "reset": cases["reset"] + [-3],
        }
    jobs = [(data, n, 100, v) for n, v in cases.items()] + [
        (data, "identity", i, []) for i in (41, 61, 255)
    ]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(run, jobs))
    report = {"sha256": digest(data), "scanner": scan(a, dis(a)), "trials": results}
    Path(
        "taurus1-extra.json" if "--extra" in sys.argv else "taurus1-keys.json"
    ).write_text(json.dumps(report, indent=1))
