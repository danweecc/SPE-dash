"""Offline consistency checks for the frequency-meter evidence, without PK files."""

from pathlib import Path
from csv import DictReader
from collections import Counter
from meter import direct_count


def read(name):
    with Path(name + ".csv").open(encoding="utf8") as f:
        return list(DictReader(f))


def check():
    clocks = {r["file"]: r for r in read("rf-clocks")}
    rows = read("rf-trials")
    assert len(clocks) == 25 and Counter(x["low"] for x in clocks.values()) == {
        "8": 19,
        "16": 6,
    }
    assert Counter(r["file"] for r in rows) == {n: 5 for n in clocks}
    for n, p in clocks.items():
        low = int(p["low"])
        mult = int(p["mult"])
        assert int(p["high"]) * 8 == low and low * mult == 16
        cases = [r for r in rows if r["file"] == n]
        assert [(x["mode"], int(x["kHz"])) for x in cases] == [
            ("effective", 7148),
            ("drawing", 7148),
            ("effective", 14200),
            ("direct", 7148),
            ("effective", 0),
        ]
        for r in cases:
            for chip in ("cpu1", "cpu2"):
                seq = r[chip + "_osc"].split()
                assert [w.split("/")[1] for w in seq] == [
                    "f008=180000",
                    "f004=100000",
                ] * 3
                assert all(
                    hex(int(w.split("/")[0], 16)) in p[chip + "_OSCCON"].split()
                    for w in seq
                )
            assert r["pb1"] == r["pb2"] == "36000000"
            assert (
                r["T4CON"] == "0x800a"
                and r["U1BRG"] == "233"
                and r["U1MODE"] == "0x8000"
            )
            target = int(r["kHz"])
            result = int(r["result"])
            assert result == int(r["count"]) * mult
            if r["mode"] == "direct":
                assert direct_count(target, mult) == int(r["count"])
            else:
                ms = float(r["RD0_ms"])
                assert abs(ms - 0.5 * low) <= low * 20 / 36000
                divisor = 4 if r["mode"] == "drawing" else 8
                assert abs(target * ms / divisor - int(r["count"])) <= 1
                if divisor == 4:
                    target *= 2
            assert abs(result - target) <= mult and (target != 0 or result == 0)
    trim = read("rf-trim")
    assert len(trim) == 6
    for x in trim:
        t = 18000 + int(x["trim"])
        assert (
            abs(float(x["gate_ms"]) - int(clocks[x["file"]]["low"]) * t / 36000) < 1e-8
        )
        assert abs(int(x["interrupts_1100ms"]) - 39600000 / t) < 1
    print("PASS: 25 pairs, 125 frequency observations, 6 long trim trials")


if __name__ == "__main__":
    check()
