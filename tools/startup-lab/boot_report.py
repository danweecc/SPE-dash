"""Compare application-start contacts with no-key trials. See POWER-UP-KEYS.md."""

import csv
import json
import sys
from pathlib import Path

from boot_matrix import cases, filename
from keys_scan import labels
from service import spans


def values(items):
    return " ".join(f"{int(a, 16):04X}={old:02X}>{new:02X}" for t, a, old, new in items)


def screen(lines):
    return "|".join(x.strip(" ~") for x in lines).strip("|")


def read(p):
    return json.loads(p.read_text())


def generate(root, controls, partial=False):
    with open("boot-paths.csv") as f:
        paths = list(csv.DictReader(f))
    builds = [r["file"] for r in paths]
    with open("service-reset.csv") as f:
        old = list(csv.DictReader(f))
    summary = []
    trials = []
    follow = []
    for n, keys, raw in cases():
        i = builds.index(n)
        base = read(root / filename(i, []))
        file = root / filename(i, keys)
        if partial and not file.exists():
            continue
        r = read(file)
        assert r["file"] == n and r["keys"] == keys and not r["peer"]
        start = r["screens"][0][1]
        assert r["writes"][:start] == base["writes"], (n, keys, "startup")
        q = r["queue"]
        d = r["delivered"]
        assert bool(q) == bool(keys) and len(q) == len(d) < 12, (n, keys, q, d)
        if keys:
            assert all(v == hex(256 + (raw & 63)) for t, v in q + d)
            assert q[0][0] < r["first"]["delivered"] <= d[0][0]
        extra = r.get("total", len(r["writes"])) - start
        details = r["writes"][start:]
        if keys == [1, 10]:
            assert r["nonff"] == 0
            addr = r["reset"]
            data = "FF throughout"
        else:
            assert extra == len(details)
            addr = spans(int(x[1], 16) for x in details)
            data = values(details)
        expected = {
            4: 20 if i == 24 else 24 if n.endswith(".pk2") else 22,
            19: 2,
            32: int(old[i]["stores"]) - 5 * int(n.endswith(".pk3")),
            33: 33 if i == 9 else 0,
        }
        assert extra == expected.get(raw & 63, 0), (n, keys, extra)
        if extra:
            assert details[0][0] / 36000 >= d[0][0], (n, keys)
        trials.append(
            [
                n,
                " + ".join(labels[k] for k in keys) or "none",
                f"{raw:02X}",
                0 if not keys else 2750 if keys == [17] else 1650,
                r["first"]["read"],
                r["first"].get("scan", ""),
                q[0][1] if q else "",
                len(q),
                " ".join(str(t) for t, v in q),
                " ".join(str(t) for t, v in d),
                start,
                extra,
                addr,
                data,
                r["screens"][-1][0],
                screen(r["screens"][-1][2]),
            ]
        )
    for i, n in enumerate(builds):
        base = read(root / filename(i, []))
        reset = read(root / filename(i, [1, 10]))
        addr = reset["reset"]
        previous = old[i]
        assert previous["file"] == n
        delta = int(previous["stores"]) - (reset["total"] - len(base["writes"]))
        assert delta == (5 if n.endswith("pk3") else 0)
        if not delta:
            assert addr == previous["reset_FF"]
        summary.append(
            [
                n,
                base["screens"][-1][2][1].strip(" ~"),
                len(base["writes"]),
                values(base["writes"]),
                base["first"]["delivered"],
                reset["queue"][0][0],
                reset["delivered"][0][0],
                reset["total"] - len(base["writes"]),
                addr,
                delta,
            ]
        )
    for f in sorted(controls.glob("*.json")):
        r = read(f)
        mode = r["case"]
        n = r["file"]
        i = builds.index(n)
        if mode in ("blank", "late", "released", "alias"):
            assert r["nonff"] == 0 and r["addresses"] == (
                old[i]["reset_FF"] if mode == "blank" else summary[i][8]
            ), (i, mode)
        elif mode == "local":
            assert (
                not r["live"]
                and (partial or r["writes"] == len(r["sample"]))
                and "STORING DATA" in screen(r["first"])
            ), (i, r["writes"])
        else:
            assert not r["writes"]
            if mode == "access":
                assert "OP Time:" in screen(r["screen"])
            if mode == "early":
                assert "SETUP OPTIONS" in screen(r["screen"])
        follow.append(
            [
                n,
                mode,
                "INPUT + OFF"
                if mode == "late"
                else " + ".join(labels[k] for k in r["keys"]),
                1250 if mode == "late" else r["hold"],
                r["end"],
                r["live"],
                r["writes"],
                r["addresses"],
                values(r["sample"])
                if r["writes"] <= len(r["sample"])
                else "FF throughout",
                screen(r["first"]),
                screen(r["screen"]),
            ]
        )
    print(len(trials), "main trials,", len(follow), "controls")
    from collections import Counter

    print(Counter((row[1], row[11]) for row in trials if row[11]))
    if partial:
        return
    assert len(trials) == 872 and len(follow) == 49
    for path, fields, rows in [
        (
            "boot-cases",
            "file contacts raw hold read decode event count queued delivered startup_stores extra_stores extra_addresses extra_values end lcd",
            trials,
        ),
        (
            "boot-summary",
            "file lcd_identity startup_stores startup_values first_dispatch reset_queued reset_delivered reset_stores reset_ranges fewer_than_service_fixture",
            summary,
        ),
        (
            "boot-controls",
            "file test contacts hold end live stores addresses values lcd_1950 lcd_final",
            follow,
        ),
    ]:
        with open(path + ".csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(fields.split())
            w.writerows(rows)


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
