"""Remote hold, peer status loss and return. No hardware or host serial connection."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_V0

from fw import Path, group, images
from lab import Rig
from service import spans


def run(job):
    i, n, a, b, start, out, mode = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    r.board.schematic = True
    r.io.set(4, mode != "rise")
    r.link = mode != "cold"
    events = []

    def hook(u, *args):
        if u.reg_read(UC_MIPS_REG_V0) == 0x10A:
            events.append(r.time)

    m.u.hook_add(UC_HOOK_CODE, hook, begin=0x9D000000 + start, end=0x9D000000 + start)
    rec = {"i": i, "file": n, "mode": mode, "off": events, "states": []}

    def sample(t):
        r.advance(t)
        reports = [(x[1], (x[3] >> 4) & 1) for x in r.trace if x[8] and x[3] >> 26 == 7]
        rec["states"].append(
            [
                t,
                r.board.live,
                len(m.changes),
                reports[-1] if reports else None,
                "|".join(w.strip(" ~") for w in m.screen()[:5]).strip("|"),
            ]
        )

    r.advance(1950)
    m.changes.clear()
    if mode == "cold":
        sample(2000)
        r.link = True
        sample(2450)
        r.press(10, hold=1150)
        sample(3900)
    else:
        sample(3600)
        r.link = False
        r.io.set(4, mode == "rise")
        sample(4300)
        if mode in ("rise", "fall"):
            r.press(10, hold=1150)
            sample(5700)
        else:
            sample(5700)
            r.link = True
            sample(6200)
            sample(7900)
    rec.update(stores=len(m.changes), ranges=spans(int(x[1], 16) for x in m.changes))
    (out / f"{i:02}-{mode}.json").write_text(json.dumps(rec))
    print(i, mode, events, len(m.changes), rec["states"][-1][3:], flush=True)


def report(out):
    import csv

    with open("spi-remote.csv") as f:
        maps = list(csv.DictReader(f))
    assert len(maps) == 25
    rows = []
    for i, m in enumerate(maps):
        for mode in ("cold", "fall", "rise", "return"):
            rec = json.loads((out / f"{i:02}-{mode}.json").read_text())
            states = rec["states"]
            last = states[-1]
            (off,) = rec["off"]
            assert rec["file"] == m["file"]
            assert states[-2][2] == 0 and last[2] == rec["stores"]
            if mode == "cold":
                assert states[0][3] is None and states[1][3][1] == 1
            else:
                assert states[0][3] == states[1][3] == states[2][3]
                assert states[0][3][1] == (mode != "rise")
            if mode == "return":
                assert states[3][3][1] == 0 and last[3][1] == 0
                assert (
                    5700 + int(m["release_wait"], 16)
                    <= off
                    <= 5700 + int(m["release_wait"], 16) + 200
                )
            if mode in ("cold", "fall"):
                assert rec["stores"] == 0 and "HELD BY REMOTE" in last[-1]
            else:
                assert rec["stores"] > 0 and "STORING DATA" in last[-1]
            rows.append(
                [
                    rec["file"],
                    mode,
                    "firmware" if mode == "return" else "contact",
                    off,
                    rec["stores"],
                    rec["ranges"],
                    last[-1],
                    " ".join(
                        f"{t:g}=" + (f"{v[1]}@{v[0]:g}" if v else "-")
                        for t, live, w, v, lcd in states
                    ),
                ]
            )
    with open("spi-loss.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "file",
                "trial",
                "off_source",
                "off_tick",
                "stores",
                "addresses",
                "lcd",
                "sample_bit_at_report_tick",
            ]
        )
        w.writerows(rows)
    print("PASS", len(rows), "SPI loss and recovery cases")


if __name__ == "__main__" and sys.argv[1] == "--report":
    report(Path(sys.argv[2]))
elif __name__ == "__main__":
    ims = list(images(sys.argv[1]))
    from emulator import builds

    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(12) as pool:
        jobs = [
            (i, n, group(p, 0), group(p, 1), builds[i]["start"], out, mode)
            for i, n, p in sorted(ims, key=lambda x: x[0] not in (5, 7, 24))
            for mode in ("cold", "fall", "rise", "return")
        ]
        for task in as_completed([pool.submit(run, j) for j in jobs]):
            task.result()
