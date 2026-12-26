"""Paired application RX-only and hidden-contact probes on virtual boards."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lab import KEYS, Rig
from service import spans


def run(job):
    path, case = job
    r = Rig(path)
    m = r.m
    m.ee[0x8100:0x812C] = bytes([0x21, 3]) * 22
    m.ee[0x48:0x4C] = bytes([1, 2, 3, 4])
    if case in ("log", "fan", "config"):
        m.ee[0xAD] = 1
    if case.startswith("fixed"):
        m.ee[0x80DA] = 251
        m.ee[0x80DC] = 2
        if case == "fixed1":
            m.ee[0x8100:0x812C] = bytes([0x31, 0]) * 22
    r.advance(1950)
    if case.startswith("fixed"):
        addr = 0x200 if path.stem.startswith("11") else 0x1F8
        before = m.c.get(addr)
        r.advance(2950)
        print(path.name, case, "clock", m.c.get(addr) - before, flush=True)
    rows = []

    def step(k, t=350):
        m.changes.clear()
        if k in ("on", "off"):
            r.setptt(int(k == "on"))
        elif isinstance(k, tuple):
            r.press_contacts(k, 2200)
            t = 3200
        elif isinstance(k, int):
            r.press(k)
        watch = []
        stop = r.time + t
        while r.time < stop:
            r.step()
            bits = (
                m.i2c.decode()["ant_mask"],
                m.i2c.word(33) >> 7 & 1,
                r.p.i2c.word(33),
            )
            if not watch or watch[-1][1:] != list(bits):
                watch.append([r.time - stop + t, *bits])
        writes = [int(x[1], 16) for x in m.changes]
        rows.append(
            {
                "key": KEYS[k - 1] if isinstance(k, int) else str(k),
                "lcd": "|".join(s.strip(" ~") for s in m.screen()),
                "writes": len(writes),
                "addresses": spans(writes),
                "values": {hex(j): m.ee[j] for j in sorted(set(writes))[:12]},
                "marker": m.ee[0xAD],
                "bus": watch,
            }
        )

    def menu(j):
        for key in [17] + [16] * j + [17]:
            step(key)

    if case.startswith("fixed"):
        for k in ["idle", 4, "on", "off", 4, "on", "off", 4, 4]:
            step(k, 450)
    elif case == "rx":
        menu(9)
        for k in [16, 17, 15, 15, 17]:
            step(k)
        for k in [4, "on", "off", 4, "on", "off", 4, 4, 4]:
            step(k, 500)
    elif case in ("log", "fan"):
        menu(7 if case == "log" else 10)
        step((10, 4))
    elif case == "config":
        step(13)
        step(12)
        step((10, 4))
    print(
        path.name,
        case,
        [
            (x["key"], x["addresses"], x["lcd"][:14], x["lcd"][-39:])
            for x in rows[-(10 if case == "rx" else 1) :]
        ],
        flush=True,
    )
    return {"file": path.name, "case": case, "rows": rows}


if __name__ == "__main__":
    from early2k import hashes

    paths = [Path(sys.argv[1]) / name / (name + ".pk1") for name in hashes]
    assert paths[0].stem == "11_10_17_C_3s"
    if "--fixed" in sys.argv:
        jobs = [(p, c) for p in paths for c in ("fixed1", "fixed2")]
    else:
        jobs = [(p, "rx") for p in paths] + [
            (paths[0], case) for case in ("log", "fan", "config")
        ]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(run, jobs))
    Path(
        "early2k-fixed.json" if "--fixed" in sys.argv else "early2k-switch.json"
    ).write_text(json.dumps(results, indent=1))
