"""Summarize fault fixtures with explicit raw readings, stop points and virtual writes."""

import csv
import json
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def screen(rows):
    return "|".join(x.strip(" ~") for x in rows).strip("|")


def writes(items):
    return " ".join(f"{int(a, 16):04X}={old:02X}>{new:02X}" for t, a, old, new in items)


def table(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols.split())
        w.writerows(rows)


def report(boots, nacks, confirm):
    data = []
    restores = []
    checks = []
    for f in sorted(boots.glob("*.json")):
        r = read(f)
        s = r["states"]
        n = r["file"]
        i = r["i"]
        mode = r["mode"]
        assert not r["peerwrites"] and bool(r["queue"]) != (
            mode == "absent" and i in (3, 12)
        )
        assert "error" not in r or mode == "absent"
        if mode == "spi":
            assert s[2]["link"] == 0 and s[3]["link"] > 0
        if mode == "absent":
            assert s[min(2, len(s) - 1)]["writes"] == 0
        if mode in ("clean", "spi", "cal"):
            assert "SETUP OPTIONS" in screen(s[1]["screen"])
        if mode in ("cross", "id"):
            assert ("Wrong Firmware" in screen(s[1]["screen"])) == (
                i not in (4, 5, 10, 11, 24)
            )
        if mode == "absent" and "error" in r:
            assert read(nacks / f"{i:02}-2250.json")["trap"][2:] == [0, 0]
        data.append(
            [
                n,
                mode,
                r["identity"],
                r["first"],
                r["queue"][0][0] if r["queue"] else "",
                r["delivered"][0][0] if r["delivered"] else "",
                r.get("lcd", ""),
                r.get("error", ""),
                s[min(2, len(s) - 1)]["writes"],
                len(r["writes"]),
                writes(r["writes"]),
                screen(s[1]["screen"]) if len(s) > 1 else "",
                screen(s[-1]["screen"]),
            ]
        )
    for f in sorted(nacks.glob("*.json")):
        r = read(f)
        s = r["steps"]
        trap = r.get("trap", ["", ""])
        assert "error" not in r or trap[2:] == [0, 0]
        restores.append(
            [
                r["file"],
                r["restore"],
                s[0][0],
                s[0][2]["nack"],
                r["first"][0] if r["first"] else "",
                r.get("caller", ""),
                trap[0],
                trap[1],
                len(r["writes"]),
                writes(r["writes"]),
                screen(s[0][-1]),
                screen(s[-1][-1]),
            ]
        )
    for f in sorted(confirm.glob("*.json")):
        r = read(f)
        assert "error" not in r
        if r["mode"] == "bad_reset":
            assert (
                r["identity"] == 254
                and r["nonff"] == 0
                and "Wrong Firmware" in screen(r["restart"])
            ), r["file"]
        checks.append(
            [
                r["file"],
                r["mode"],
                r["stores"],
                r["ranges"],
                r["nonff"],
                r["identity"],
                screen(r["first"]),
                screen(r["lcd"]),
                screen(r.get("restart", [])),
                writes(r.get("restart_writes", [])),
            ]
        )
    assert (len(data), len(restores), len(checks)) == (150, 50, 71)
    table(
        "fault-starts.csv",
        "file mode initial_identity_decimal dispatch queued delivered lcd_reply stop stores_to_2250 total_stores values screen_1950 final_screen",
        data,
    )
    table(
        "fault-reconnect.csv",
        "file planned_restore first_sample nack_bytes dispatch caller trap instruction stores values first_screen final_screen",
        restores,
    )
    table(
        "fault-confirm.csv",
        "file mode stores ranges non_FF_stores final_identity_decimal first_screen final_screen restart_screen restart_writes",
        checks,
    )
    print("PASS", len(data), len(restores), len(checks))


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
