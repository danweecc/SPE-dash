"""Confirm key paths on virtual boards with the faults still present."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

from unicorn import UcError

from fw import Path, group, images
from lab import Rig, picture
from service import spans


def run(job):
    i, n, a, b, out, mode = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    if mode == "spi_off":
        r.link = False
    if mode == "bad_reset":
        m.ee[156] = 254
    if mode == "missing_editor":
        m.ee_absent = True
    if mode == "bad_ant":
        m.ee[156] = 254
    keys = {
        "spi_off": [10],
        "bad_reset": [1, 10],
        "missing_editor": [8, 12],
        "bad_ant": [4],
    }[mode]
    r.press_contacts(keys, 1150)
    rec = {"file": n, "mode": mode, "i": i}
    try:
        r.advance(1200)
        m.changes.clear()
        r.advance(2200)
        rec["first"] = m.screen()
        if i in (7, 8, 5, 6, 24, 9, 11):
            (out / f"{i:02}-{mode}.ppm").write_bytes(picture(m))
        r.advance(5400 if mode == "bad_reset" else 3100)
        rec.update(
            lcd=m.screen(),
            stores=len(m.changes),
            ranges=spans(int(x[1], 16) for x in m.changes),
            nonff=sum(x[-1] != 255 for x in m.changes),
            identity=m.ee[156],
            ops=dict(m.eeops),
        )
        if mode == "bad_reset":
            q = Rig((a, b), bytes(m.ee))
            q.advance(1950)
            rec.update(restart=q.m.screen(), restart_writes=q.m.changes)
    except UcError as ex:
        rec["error"] = str(ex)
    (out / f"{i:02}-{mode}.json").write_text(json.dumps(rec))
    print(i, mode, rec.get("stores"), rec.get("error", ""), flush=True)


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    ims = list(images(sys.argv[1]))
    ids = {
        "missing_editor": [4, 5, 9, 10, 11, 24],
        "spi_off": range(25),
        "bad_ant": [i for i in range(25) if i not in (4, 5, 10, 11, 24)],
        "bad_reset": [i for i in range(25) if i not in (4, 5, 10, 11, 24)],
    }
    with ProcessPoolExecutor(11) as pool:
        list(
            pool.map(
                run,
                [
                    (i, n, group(p, 0), group(p, 1), out, mode)
                    for mode in ids
                    for i, n, p in ims
                    if i in ids[mode]
                ],
            )
        )
