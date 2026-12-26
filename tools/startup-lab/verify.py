"""Check exported bus evidence. Run after study.py, capture.py, thermal.py and frequency.py."""

import csv, json
from pathlib import Path


def data(name):
    return json.loads(Path(name + ".json").read_text())


total = 0
for name in ("keys", "ptt", "cat", "adc", "panel", "thermal", "capture", "frequency"):
    rows = list(csv.DictReader(open(name + ".csv")))
    total += len(rows)
    for j, r in enumerate(rows, 1):
        assert int(r["seq"]) == j
        assert int(r["main_loads"]) == int(j != 1) and int(r["peer_loads"]) == 1
        assert r["main_RX"] == r["peer_RX"] == "1"
        for d in ("main", "peer"):
            assert int(r[d + "_tx"], 16) >> 26 == int(r[d + "_type"])
    if name == "ptt":
        assert [r["peer_tx"] for r in rows if r["peer_type"] == "16"] == [
            "40000001",
            "40000000",
            "40000002",
            "40000000",
        ]
    if name == "frequency":
        assert {"140037AA", "18001BBC", "1400526C"} <= {r["peer_tx"] for r in rows}
        assert {"8C002202", "8C002402", "8C002602"} <= {r["main_tx"] for r in rows}
    if name == "keys":
        assert {"8C002202", "8C002203", "8C002213", "8C002253", "C8002814"} <= {
            r["main_tx"] for r in rows
        }
    if name == "adc":
        assert {"080000DE", "094D0000", "1C000000"} <= {r["peer_tx"] for r in rows}
    if name == "thermal":
        assert {"8C202202", "8C3A2202"} <= {r["main_tx"] for r in rows}
        assert "1C00001F" in {r["peer_tx"] for r in rows}
    if name == "panel":
        x = data(name)["samples"]
        assert x[-1]["attrs"] == 13 and "SETUP OPTIONS" in x[-1]["screen"][0]
        assert x[0]["led"] == "0xf8" and x[-1]["led"] == "0xd8"
print("PASS", total, "SPI2 transfers, 8 scenarios")
