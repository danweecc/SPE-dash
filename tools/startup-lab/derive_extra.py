import json
import sys
from pathlib import Path

import cal_drive
import cal_timer
import cal_trace
import guard_cal
import guard_heat
import guard_map
from flash import catalog, load


def build(i, n, a, b):
    ref = {
        "file": n,
        "tx": hex([0x3C6, 0x323, 0x33B, 0x3B4, 895, 897][i - 25]),
        "operate": hex([0x3C0, 0x321, 0x339, 0x3AE, 891, 892][i - 25]),
        "screen": hex([0x4D5, 0x3F1, 0x411, 0x4BD, 1125, 1129][i - 25]),
        "handler": hex([0x10740, 0xD4E4, 0xE13C, 0x10704, 0xE1D0, 0xF6FC][i - 25]),
        "fault": hex([0x3F4, 0x344, 0x35C, 0x3E4, 928, 932][i - 25]),
        "enabled_screens": "[21,22]" if i in (25, 28) else "[18,19,20]",
        "queue": "0x1818",
    }
    # SWR pin countdown reload in the state machine just after the drive comparator.
    reload_pc = 0x3244 if i in (25, 28) else {29: 0x2F34, 30: 0x2FCC}.get(i, 0x2E20)
    reload = int.from_bytes(a[reload_pc : reload_pc + 4], "little")
    assert reload >> 21 == 0x120 and reload & 65535 in (50, 100, 1000)
    mp = guard_map.study(i, n, a, ref)
    h = guard_heat.test(n, a, ref, mp)
    c = guard_cal.calibration(n, a)
    t = cal_trace.trace(n, a, c)
    timer = cal_timer.measure(a, t)
    # Inject the verified P0 MAX load PC. PK5 does not reach this level via POWER.
    live = {
        "reads": {
            "P0 MAX": [hex([0x7568, 0x6470, 0x669C, 0x7290, 0x7040, 0x7028][i - 25])]
        }
    }

    drive = cal_drive.sweep(a, t, live)
    two = i in (26, 27)
    lim = [s[1] for s in h["tests"] if s[0] == 2 and s[1]] + [
        next(s[0] for s in h["recovery"] if s[1][1] == 0)
    ]
    # Retain the inspector fields, excluding intermediate sweep traces.
    t["rows"] = [
        {k: row[k] for k in ("ee", "field", "ram", "fallback", "site")}
        for row in t["rows"]
    ]
    return {
        "supply": {
            "file": n,
            "files": [n],
            "two": two,
            "taurus": i in (25, 28),
            "codes": []
            if two
            else [r["fallback"] for r in t["rows"] if r["field"].startswith("P1 ")],
            "volts": [30, 35, 48] if two else [32, 38, 48],
            "gain": c["rows"][0]["mul_ram"] / 100,
            "tx": mp["tx"],
            "op": mp["operate"],
            "temperature": mp["temp"],
        },
        "protection": {
            "limits": lim,
            "drive": mp["drive_timer"][0][0],
            "swr": reload & 65535,
            "fault": int(mp["fault"], 16),
        },
        "calibration": {
            "names": [n],
            "t": t,
            "timer_gate": timer["timer_gate"],
            "cold": 120 - min(drive["values"][120]),
            "gate": int(c["edit"]["gate"], 16),
            "marker": [0xB1, None, 0xAD, 0xB1, 0xB1, 0xB1][i - 25],
            "mirror": [0x41F, None, 0x37C, 0x40B, 961, 965][i - 25],
        },
    }


if __name__ == "__main__":
    extra = {p.name: p for p in map(Path, sys.argv[1:])}
    out = {}
    for s in catalog()[25:]:
        n = s["name"]
        if n not in extra and s["id"] == 28:
            raise ValueError(f"Include {n} to regenerate all profiles")
        out[s["images"][0]["sha"]] = build(s["id"], n, *load(extra[n]))
    Path("extra-profiles.json").write_text(json.dumps(out, indent=1) + "\n")
