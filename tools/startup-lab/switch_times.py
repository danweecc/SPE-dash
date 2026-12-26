"""Summarise paired switching events, preserving CPU1 transaction order within slices."""

import csv
import json
import sys
from pathlib import Path


def analyse(d):
    two = d["file"].endswith("pk1")
    old = {}
    for stage, start, dur, f, ptt, row, mf, pf, lcd in d["stages"]:
        events = []
        for t, k, *v in d["events"]:
            if not start <= t < start + dur:
                continue
            t -= start
            if k in ("MI", "PI"):
                addr, reg, val, _pc = v
                name = k[0] + addr[2:] + {18: "A", 19: "B"}.get(reg, str(reg))
                if k == "MI" or old.get(name) != val:
                    events.append((t, name, val))
                old[name] = val
            elif k in ("MF", "PF", "MG", "MA"):
                for bit in {"MF": [1], "PF": [0], "MG": [14], "MA": [7]}[k]:
                    name = k + str(bit)
                    val = v[0] >> bit & 1
                    if old.get(name) != val:
                        events.append((t, name, val))
                    old[name] = val
            elif k == "state":
                for name, val in zip(("row", "khz", "pot0", "pot1"), v):
                    if old.get(name) != val:
                        events.append((t, name, val))
                    old[name] = val
            elif k == "SPI":
                word = int(v[0], 16)
                if word >> 26 == 35:
                    val = (word >> 8 & 15) * 10 + (word >> 6 & 1)
                    if old.get("band_op") != val:
                        events.append((t, "band_op", val))
                    old["band_op"] = val
            elif k in ("EE", "write"):
                events.append((t, k, int(v[0], 16)))

        def times(key, value=None, mask=0xFFFFFFFF, events=events):
            return [
                t
                for t, n, x in events
                if n == key and (value is None or x & mask == value)
            ]

        def first(*args):
            return next(iter(times(*args)), None)

        def edges(name, events=events):
            return " ".join(f"{t:g}={x}" for t, n, x in events if n == name)

        slot = row if d["id"] == 24 else row - 20
        second = stage == "ant2"
        l = slot + 10 * second
        addr = 0x10400 + 1024 * second + 3 * slot
        ops = [(t, n, val) for t, n, val in events if n.startswith("M2")]
        index_l = next(
            (j for j, (_, n, val) in enumerate(ops) if n == "M21A" and val & 127 == l),
            None,
        )
        index_c = next(
            (j for j, (_, n, val) in enumerate(ops) if n == "M20A" and val == l + 100),
            None,
        )
        if stage in ("adjacent", "reverse", "up", "down", "ant1", "ant2"):
            assert (
                first("EE", addr) is not None
                and index_l is not None
                and index_c is not None
            ), (d["id"], stage, row, ops[:18])
            assert index_l < index_c
            assert slot == {"adjacent":61, "up":77}.get(stage,60)
            assert any(n=="M20B" and val&12==(12 if second else 0) for _,n,val in ops[:index_l])
            if stage in ("up","down"):
                target=stage=="up"
                assert any((n=="M21B" and val>>2&7==(2 if target else 4)) if two else
                           (n=="M22A" and val==(32 if target else 128)) for _,n,val in ops[:index_l]), (d["id"],stage,ops[:index_l])
        yield {
            "id": d["id"],
            "file": d["file"],
            "stage": stage,
            "khz": f,
            "ptt": ptt,
            "slot": slot,
            "measured": first("khz", f),
            "selected": first("row", row),
            "MF1": edges("MF1"),
            "PF0": edges("PF0"),
            "MA7": edges("MA7"),
            "MG14": edges("MG14"),
            "band_op": edges("band_op"),
            "filter_port": edges("M21B" if two else "M22A"),
            "route": first("M20B", 12 if second else 0, 12),
            "read": first("EE", addr),
            "L": first("M21A", l, 127),
            "C_low": first("M20A", l + 100),
            "stores": len(times("write")),
            "lcd": lcd,
            "events": " ".join(f"{t:g}:{n}={v}" for t, n, v in events),
        }


if __name__ == "__main__":
    data = sorted(
        map(json.loads, Path(sys.argv[1]).read_text().splitlines()),
        key=lambda d: d["id"],
    )
    rows = [row for d in data for row in analyse(d)]
    print(len(rows), "stages")
    if len(data) == 25:
        assert [d["id"] for d in data] == list(range(25))
        with open("switch-times.csv", "w", newline="", encoding="utf8") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
