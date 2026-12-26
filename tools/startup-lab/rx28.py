"""Paired standby routing with either CI-V or local band keys. Virtual EEPROM only."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from flash import catalog, load
from fw import group, images
from lab import Rig
from service import spans


def jobs():
    for i, n, p in images(sys.argv[1]):
        yield i, n, group(p, 0), group(p, 1)
    extra = {p.name: p for p in map(Path, sys.argv[2:5])}
    for s in catalog()[25:28]:
        yield s["id"], s["name"], *load(extra[s["name"]])


def configured(job, cat=False, tuner=False, *, identity=None):
    i, n, a, b = job
    r = Rig((a, b))
    m = r.m
    m.ee[156] = (
        61
        if i in (6, 28)
        else 100
        if i == 25
        else 46
        if i in (2, 8)
        else 25
        if i in (3, 20, 21, 22, 23, 29, 30)
        else 255
    )
    if identity is not None:
        m.ee[156] = identity
    two = n.endswith("pk1")
    base = 0x8001 if i == 24 else 0x8100
    size = 40 if i == 24 else 44 if two else 48
    m.ee[base : base + size] = bytes([0x21, 3] if two else [0x31, 0]) * (size // 2)
    if two:
        m.ee[0x80DA] = 251
        m.ee[0x80DC] = 2
    else:
        m.ee[0x80E2:0x80E4] = bytes([251, 251])
    m.ee[0x8029] = 0 if i in (3, 9, 11, 12, 13, 14, 20, 21, 29, 30) else 7
    if cat:
        m.ee[0x8029] = 255
    if tuner:
        # Same synthetic single-antenna configuration as tune_windows.py.
        m.ee[base:base + 40] = bytes([1, 0]) * 20
        m.ee[0x80DF] = m.ee[0x80D9] = 0
        m.ee[0x104B4:0x104BA] = bytes([4, 22, 0, 12, 90, 0])
    return r


def fixture(job, cat=False, tuner=False, *, identity=None):
    r = configured(job, cat, tuner, identity=identity)
    r.advance(1950)
    if any("CAT NONE" in s for s in r.m.screen()):
        r.advance(9000)
    return r


def run(job):
    i, n, *_ = job
    cat = "--cat" in sys.argv
    r = fixture(job, cat)
    m = r.m
    rows = []
    for k in (
        ["start", 4, 11, "14MHz", "7MHz", 9]
        if cat
        else ["start", 4, "tx", "rx", 3, 2, 1, 1, 11, 9]
    ):
        m.changes.clear()
        if isinstance(k, int):
            r.press(k)
        elif k in ("14MHz", "7MHz"):
            r.send(
                bytes.fromhex(
                    "fefe00a400"
                    + ("0000251400" if k == "14MHz" else "0000100700")
                    + "fd"
                ),
                1,
                True,
            )
        elif k != "start":
            r.setptt(int(k == "tx"))
        r.advance(r.time + 400)
        rows.append(
            {
                "key": k,
                "mask": m.i2c.decode()["ant_mask"],
                "lcd": "|".join(x.strip(" ~") for x in m.screen()),
                "changes": spans([int(x[1], 16) for x in m.changes]),
            }
        )
    print(i, [x["mask"] for x in rows], rows[0]["lcd"][-75:], flush=True)
    return {"id": i, "file": n, "steps": rows}


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(run, jobs()))
    Path("rx-cat-28.jsonl" if "--cat" in sys.argv else "rx-28.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in rows)
    )
