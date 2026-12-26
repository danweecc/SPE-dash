"""Replay one contact set per distinct decoded key from paired application reset."""

import csv
import json
from concurrent.futures import ProcessPoolExecutor

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_V0

from fw import Path, dis, group, images
from lab import Rig


def run(job):
    i, n, a, b, start, out, keys = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    d = dis(a)
    read = next(k for k, v in d.items() if "0x6050(" in v)
    scan = next(k for k, v in d.items() if v == "lbu $a2, 3($a0)" and k < 0x6000)
    rec = {
        "i": i,
        "file": n,
        "keys": keys,
        "first": {},
        "queue": [],
        "delivered": [],
        "screens": [],
    }

    def hook(u, pc, size, tag):
        t = r.time
        rec["first"].setdefault(tag, t)
        if tag in ("queue", "delivered"):
            v = u.reg_read(UC_MIPS_REG_V0 if tag == "delivered" else UC_MIPS_REG_A0)
            if v & 256 and len(rec[tag]) < 12:
                rec[tag].append([t, hex(v)])

    for tag, k in [
        ("read", read),
        ("scan", scan),
        ("queue", 0x1818),
        ("delivered", start),
    ]:
        m.u.hook_add(UC_HOOK_CODE, hook, tag, 0x9D000000 + k, 0x9D000000 + k)
    if keys:
        r.press_contacts(keys, 2750 if keys == [17] else 1650)
    times = (1000, 1950, 3050) if keys in ([], [17]) else (1200, 1750, 2100)
    if keys == [1, 10]:
        times += (5400,)
    for t in times:
        r.advance(t)
        rec["screens"].append([t, len(m.changes), m.screen()])
    from service import spans

    post = m.changes[rec["screens"][0][1] :]
    rec.update(
        reset=spans(int(x[1], 16) for x in post),
        nonff=sum(x[-1] != 255 for x in post),
        writes=m.changes[:80],
        total=len(m.changes),
        addresses=spans(int(x[1], 16) for x in m.changes),
        peer=r.p.changes,
    )
    (out / filename(i, keys)).write_text(json.dumps(rec))
    print(
        i,
        keys,
        rec["first"],
        rec["queue"][:2],
        rec["delivered"][:2],
        len(m.changes),
        flush=True,
    )


def cases():
    from keys_scan import labels

    with open("boot-masks.csv") as f:
        for row in csv.DictReader(f):
            keys = (
                []
                if row["raw_hex"] == "00"
                else [labels.index(k) for k in row["representative"].split(" + ")]
            )
            yield row["file"], keys, int(row["raw_hex"], 16)


def filename(i, keys):
    return f"{i:02}-" + "-".join(map(str, keys)) + ".json"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menu_lab")
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    ims = {n: (i, group(p, 0), group(p, 1)) for i, n, p in images(args.menu_lab)}
    from emulator import builds

    out = args.output
    out.mkdir(exist_ok=True, parents=True)
    jobs = []
    for n, keys, _ in cases():
        i, a, b = ims[n]
        jobs.append((i, n, a, b, builds[i]["start"], out, keys))
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(run, jobs))
