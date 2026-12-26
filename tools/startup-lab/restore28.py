"""Paired-board 40 m antenna backup/change/restore and EEPROM transaction audit."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
from rx28 import jobs
from lab import Rig


def trial(job):
    i, n, a, b = job
    r = Rig((a, b))
    m = r.m
    m.ee[156] = (
        61
        if i == 6
        else 100
        if i == 25
        else 46
        if i in (2, 8)
        else 25
        if i in (3, 20, 21, 22, 23)
        else 255
    )
    base = 0x8001 if i == 24 else 0x8100
    m.ee[base : base + 40] = bytes([0x21, 0]) * 20
    if i == 5:
        # As in rx28.fixture, configure a valid 2K antenna pair and CAT NONE.
        m.ee[base : base + 44] = bytes([0x21, 3]) * 22
        m.ee[0x80DA] = 251
        m.ee[0x80DC] = 2
        m.ee[0x8029] = 7
    r.advance(2450)
    before = bytes(m.ee)

    def read():
        s = m.screen()[-1].replace(" ", "").split("~")
        if len(s) < 3 or s[1] != "40m":
            raise ValueError(s)
        return s[2]

    def change():
        m.changes.clear()
        r.press(4)
        r.advance(r.time + 450)
        return dict(
            selection=read(),
            mask=m.i2c.decode()["ant_mask"],
            writes=len(m.changes),
            changes=[[k, v, w] for _, k, v, w in m.changes if v != w],
        )

    saved = read()
    altered = change()
    restored = change() if read() != saved else None
    diff = [hex(k) for k, (a1, b1) in enumerate(zip(before, m.ee)) if a1 != b1]
    result = dict(
        id=i, file=n, saved=saved, altered=altered, restored=restored, remaining=diff
    )
    print(i, saved, altered["selection"], read(), len(diff), flush=True)
    return result


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(trial, list(jobs())[::-1]))
    Path("restore-28.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in reversed(rows))
    )
    assert all(
        x["saved"] == "1"
        and x["altered"]["selection"] == "2"
        and x["restored"]["selection"] == "1"
        and not x["remaining"]
        for x in rows
    )
