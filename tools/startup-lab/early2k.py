"""Read-only inputs. All key trials use fresh virtual boards."""

import json
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from flash import Pair, digest, require
from fw import dis
from keys_scan import scan
from lab import KEYS
from service import spans

hashes = {
    "11_10_17_C_3s": "d7b4d4b18a6eee3bb76fd3cbfdba833b5e8e069f54a933c2e17aed8903001300",
    "16_03_16_A_3s": "26cc16f455faebfdb894e28c96ec17bfd579d443fe5773e9942cbf7d261a2ced",
}


def images(p):
    with zipfile.ZipFile(p) as z:
        x = z.read(p.stem + ".pk1")
    require(digest(x) == hashes[p.stem], "unknown image")
    return Pair().install(x)


def run(job):
    p, case, keys = job
    a, b = images(p)
    from unittest.mock import patch

    from lab import Rig

    spec = []
    for h in (a, b):
        z = dis(h)
        irq = next(
            k - 4
            for k, s in z.items()
            if "0x1008(" in s and z[k - 4].startswith("jal ")
        )
        lat = [k for k, s in z.items() if "0x61a0(" in s and z[k - 4] == "jr $ra"]
        end = max(k for k, s in z.items() if s == "jr $ra") + 4
        entry = (
            (int(z[0x104C].split()[-1], 0) << 16)
            + int(z[0x1050].split()[-1], 0)
            - 0x9D000000
        )
        spec.append(
            {"sha": digest(h), "irq": irq, "lat": lat, "end": end, "entry": entry}
        )
    with patch(
        "continuous.catalog", return_value=[{"images": spec, "name": p.stem + ".pk1"}]
    ):
        r = Rig((a, b))
    m = r.m
    m.ee[0x48:0x4C] = bytes(4)
    result = []
    for k in [0, *keys]:
        m.changes.clear()
        if not k:
            t = 1950
            name = "startup"
        elif type(k) == tuple:
            hold = 255 if 11 in k else 1230
            r.press_contacts(k, hold)
            t = hold + 300
            name = " + ".join(KEYS[j - 1] for j in k)
        else:
            r.press(k)
            t = 1550 if k == 12 else 475
            name = KEYS[k - 1]
        r.advance(r.time + t)
        result.append(
            {
                "key": name,
                "lcd": "|".join(s.strip(" ~") for s in m.screen()),
                "writes": len(m.changes),
                "addresses": spans(int(x[1], 16) for x in m.changes),
            }
        )
    print(p.stem, case, result[-1]["lcd"][:75], flush=True)
    if case == "main":
        ee = bytes(m.ee)
        with patch(
            "continuous.catalog",
            return_value=[{"images": spec, "name": p.stem + ".pk1"}],
        ):
            fresh = Rig((a, b), ee)
        fresh.advance(1950)
        print(p.stem, ee[0xAD], fresh.m.screen(), flush=True)
        return {
            "file": p.stem,
            "case": case,
            "steps": result,
            "marker": ee[0xAD],
            "restart": fresh.m.screen(),
        }
    return {"file": p.stem, "case": case, "steps": result}


if __name__ == "__main__":
    paths = [Path(sys.argv[1]) / (n + ".zip") for n in hashes]
    meta = {}
    jobs = []
    for p in paths:
        a, b = images(p)
        meta[p.stem] = {
            "sha256": hashes[p.stem],
            "CPU1": digest(a),
            "CPU2": digest(b),
            "scanner": scan(a, dis(a)),
        }
        for case, keys in {
            "main": [13, (12, 8)],
            "volts": [13, 12, (12, 8)],
            "standby": [(12, 8), 13],
            "log": [(11, 7), 17] + [16] * 7 + [17, (12, 6), 12, 14, 13],
            "direct": [17] + [16] * 7 + [17, (12, 6), 12],
            "manual": [17, 16, 16, 17, (12, 8)],
            "info": [14, 14],
        }.items():
            jobs.append((p, case, keys))
    with ProcessPoolExecutor(5) as pool:
        trials = list(pool.map(run, jobs))
    Path("early2k.json").write_text(
        json.dumps({"meta": meta, "trials": trials}, indent=1)
    )
