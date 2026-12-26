"""Exercise real panel contacts on isolated Startup Lab boards."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_V0

from fw import Path, group, images
from lab import Rig, picture


def trial(job):
    i, n, a, b, start, out, mode = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    m.ee[0x48:0x4C] = bytes(4)
    t = 0
    events = []

    def hook(u, pc, *args):
        v = u.reg_read(UC_MIPS_REG_V0)
        if v & 256:
            events.append([round(r.time - t), hex(v)])

    site = 0x9D000000 + start
    m.u.hook_add(UC_HOOK_CODE, hook, begin=site, end=site)
    m.ee[0x7FFF:0x8003] = bytes([14, 98, 99, 27])
    r.advance(1950)
    rec = []

    def press(k, h=125, wait=275, save=False):
        nonlocal t
        t = r.time
        events.clear()
        m.changes.clear()
        flag = m.u.mem_read(0x8170 + m.display_policy[0], 1)[0]
        if mode in ("remote", "log"):
            r.command(k)
        else:
            r.press(k, hold=h)
        if save:
            r.advance(t + 900)
            (out / f"{i:02}-{mode}.ppm").write_bytes(picture(m))
        r.advance(t + h + wait)
        rec.append(
            {
                "key": k,
                "hold": h,
                "flag": flag,
                "events": events.copy(),
                "writes": [x[1:] for x in m.changes],
                "lcd": m.screen(),
            }
        )

    t = r.time
    if mode == "display":
        for k in [17] + [16] * (3 if i in (9, 11, 24) else 4) + [17]:
            press(k)
        press(6)
        press(8)
        press(13)
        (out / f"{i:02}-idle.ppm").write_bytes(picture(m))
        press(13, 1250, 650, True)
    elif mode == "log":
        if i in CIV:
            r.press_contacts([11, 7], 255)
            r.advance(r.time + 425)
        for k in [17] + [16] * (7 if i in (9, 11, 24) else 8) + [17]:
            press(k, 0, 225)
        press(12, 0, 600)
    elif mode == "remote":
        for k in [17] + [16] * (3 if i in (9, 11, 24) else 4) + [17]:
            press(k, 0, 320)
        press(13, 0, 1450)
    elif mode == "menu":
        press(17, 1250)
        press(12)
        press(12, 1250)
    elif mode == "civ":
        for k in [17, 16, 16, 17, 17, 13]:
            press(k)
        press(13, 1250)
    elif mode == "vpa":
        for k in [13, 12, 17]:
            press(k)
        press(17, 1250)
    elif mode == "normal":
        for k in (12, 13, 17):
            press(k, 1250)
    (out / f"{i:02}-{mode}.json").write_text(
        json.dumps({"i": i, "file": n, "mode": mode, "steps": rec})
    )
    print(i, mode, rec[-1]["events"], rec[-1]["writes"][:3], flush=True)


CIV = (0, 1, 2, 6, 7, 8, 15, 16, 17, 18, 19, 22, 23)
MODES = {
    "log": range(25),
    "display": range(25),
    "remote": range(25),
    "menu": range(25),
    "normal": range(25),
    "vpa": [11],
    "civ": CIV,
}


def verify(records):
    assert len(records) == 139
    assert {(r["mode"], r["i"]) for r in records} == {
        (mode, i) for mode, ids in MODES.items() for i in ids
    }
    for r in records:
        i, mode, steps = r["i"], r["mode"], r["steps"]
        small = i not in (4, 5, 10, 24)
        assert small == (not r["file"].endswith(".pk1"))
        a, b = steps[-2:]
        for step in steps:
            k = step["key"]
            flag = step["flag"]
            delay = {12: 1, 13: 2, 17: 4}.get(k, 0)
            delayed = bool(flag & delay)
            if mode in ("remote", "log"):
                delayed = False
            ev = step["events"]
            if delayed and step["hold"] == 125:
                assert not ev, (i, mode, step)
            else:
                assert len(ev) == 1 and ev[0][1] == hex(256 + k), (i, mode, step)
                target = (
                    (1000 if k == 17 or (k == 12 and i in (4, 5, 9, 10)) else 500)
                    if delayed
                    else 0
                )
                assert target <= ev[0][0] < target + 100, (i, mode, step)
            expected = []
            if mode == "display" and k in (6, 8):
                expected = [["0x7fff", 14, 15]] if k == 6 else [["0x8000", 98, 99]]
            if mode in ("display", "remote") and step is b and small:
                contrast, light = (99, 15) if mode == "display" else (98, 14)
                expected = [["0x8001", 99, contrast], ["0x8002", 27, light]]
            assert step["writes"] == expected, (i, mode, step)
        if mode in ("display", "remote"):
            assert "DISPLAY SETTINGS" in a["lcd"][0] and b["key"] == 13
            assert bool(b["flag"] & 2) == small
        elif mode == "log":
            assert "ALARMS LOG" in a["lcd"][0] and b["flag"] == 1
            assert ("OP Time:" in b["lcd"][0]) == (i not in (11, 24))
        elif mode == "menu":
            assert "SETUP OPTIONS" in steps[0]["lcd"][0]
            assert a["flag"] == int(i in (4, 5, 9, 10, 11, 20, 24))
            assert ("SETUP OPTIONS" in a["lcd"][0]) == bool(a["flag"])
            assert "SETUP OPTIONS" not in b["lcd"][0]
        elif mode == "vpa":
            assert a["flag"] == b["flag"] == 4 and "V PA" in b["lcd"][1]
        elif mode == "civ":
            assert a["flag"] == b["flag"] == 2 and "CIV ADDRESS" in b["lcd"][0]
        elif mode == "normal":
            assert all(not s["flag"] for s in steps)
    print("PASS 139 paired-CPU trials across 25 packages")


def collect(out):
    records = [
        json.loads((out / f"{i:02}-{mode}.json").read_text())
        for mode, ids in MODES.items()
        for i in ids
    ]
    verify(records)
    (out / "hold-results.jsonl").write_text(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records)
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        verify(
            [
                json.loads(line)
                for line in Path("hold-results.jsonl").read_text().splitlines()
            ]
        )
    elif len(sys.argv) == 3 and sys.argv[1] == "--collect":
        collect(Path(sys.argv[2]))
    else:
        import argparse

        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("menu_lab")
        parser.add_argument("output", type=Path)
        parser.add_argument("--workers", type=int, default=6)
        args = parser.parse_args()
        ims = list(images(args.menu_lab))
        from emulator import builds

        out = args.output
        out.mkdir(exist_ok=True, parents=True)
        with ProcessPoolExecutor(args.workers) as pool:
            list(
                pool.map(
                    trial,
                    [
                        (i, n, group(p, 0), group(p, 1), builds[i]["start"], out, mode)
                        for mode, ids in MODES.items()
                        for i, n, p in ims
                        if i in ids
                    ],
                )
            )
        collect(out)
