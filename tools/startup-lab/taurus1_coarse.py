"""PK5 coarse tuning with a synthetic midrange network."""

import json
import sys
from pathlib import Path

from lab import KEYS
from taurus1_keys import menu, rig


def test(data):
    r = rig(data, 100)
    m = r.m
    m.ee[0x8100:0x8130] = bytes([1, 0]) * 24
    for slot in range(172):
        start = 0x10400 + 3 * slot
        m.ee[start : start + 3] = bytes([64, 0, 2])
    r.advance(1950)
    for k in menu(3):
        r.press(k)
        r.advance(r.time + 365)
    rows = []
    for k in [None, *[(i, j) for i in (11, 14) for j in (8, 7, 6, 5)]]:
        m.changes.clear()
        if k:
            r.press_contacts(k, 125)
            r.advance(r.time + 420)
        d = m.i2c.decode()
        rows.append(
            {
                "key": " + ".join(KEYS[i - 1] for i in k) if k else "enter",
                "L": m.c.get(0x7BE) & 255,
                "C": m.c.get(0x7C2) & 65535,
                "bus": [d["L"], d["C"]],
                "writes": len(m.changes),
                "lcd": m.screen(),
            }
        )
    print([(x["L"], x["C"], x["bus"], x["writes"]) for x in rows])
    print(rows[0]["lcd"])
    Path("taurus1-coarse.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    test(Path(sys.argv[1]).read_bytes())
