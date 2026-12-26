"""Verify packaged observations without access to firmware."""
import csv
import json
import wave
from pathlib import Path
from collections import Counter


def rows(name):
    with open(name + ".csv", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


w, c, b, g = map(rows, ("wake", "counter", "expander-check", "gpio"))
names = {x["file"] for x in w}
assert len(w) == len(c) == len(names) == 25
assert {x["file"] for x in c} == names
assert Counter(x["file"] for x in b) == {k: 7 for k in names}
assert all(not x["error"] for x in b + w)
assert all(x["bit_before"] == "1" and x["bit_after"] == "0"
           and "SHUTDOWN" in x["screens"] for x in w)
assert all(x["result4"] == "14296" and x["result8"] == "7148" for x in c)
assert len(g) == len({(x["CPU"], x["package_pin"]) for x in g}) == 200
for file, warning in [("drive-trip", "INPUT OVERDRIVING"), ("comparator", "SWR EXCEEDING")]:
    assert warning in "".join(json.loads(Path(file + ".json").read_text())["display"])
with wave.open("buzzer.wav") as audio:
    assert audio.getnframes() > 0
print("PASS 25 remote releases, 50 counter trials, 175 bus samples, 200 pins, both alarms and buzzer export")


for name in ("bias", "08_06_26_A_V3.pk2-bias", "08_06_26_A.pk1-bias", "17_05_11_A.pk1-bias"):
    assert [x["RF1"] for x in rows(name+"-edges")] == list("1010101")
ptt = rows("ptt-bias")
assert "0x40000001" in ptt[0]["type16"]
assert "0x40000000" in ptt[1]["type16"] and "0x40000002" in ptt[1]["type16"]
assert all(x["RF1"] == str(int(x["mask"] == "0")) for x in ptt)
print("PASS RF1 transitions and dual PTT handover")

assert rows("08_06_26_A_V3.pk2-bias") == rows("08_06_26_A_V3.pk3-bias")
for suffix in ["bias-edges", "latches"]:
    a, b = (rows("08_06_26_A_V3.pk" + i + "-" + suffix) for i in "23")
    print(suffix, "identical" if a == b else "differences")

for code in ["3d", "3e", "ff"]:
    data = rows("08_06_26_A_T.pk4-id" + code + "-bias")
    assert [x["pot0"] for x in data if x["phase"] == "tx"] == (
        [""] * 3 if code == "ff" else ["64", "96", "131"])
print("PASS Taurus accepted and rejected virtual identities")
