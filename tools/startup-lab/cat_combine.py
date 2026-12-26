"""Collate two CAT scans. Validate each saved choice and per-input address."""

import csv, sys
from pathlib import Path
from hardware_cycles import write

RATES = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)


def combine(dirs, dest):
    rows = []
    profiles = []
    addresses = []
    for i in range(31):
        choices = []
        for side, d in enumerate(dirs, 1):
            with (d / f"{i}.csv").open() as f:
                data = list(csv.DictReader(f))
            assert {int(x["rate"]) for x in data if x["radio"] == "ICOM"} == set(RATES)
            cap = max(
                [int(x["civ"][:-1], 16) for x in data if x["civ"].endswith("h")] or [0]
            )
            if cap:
                for v in [255] + list(range(1, cap + 1)):
                    addresses.append(
                        dict(
                            id=i,
                            input=side,
                            offset=hex(0x80E3 + side),
                            display=f"{v:02X}h" if v != 255 else "DISABLED",
                            value=f"{v:02X}",
                            saved_sample=v in [1, cap, 255],
                        )
                    )
            choices.append(set())
            for x in data:
                assert int(x["input"]) == side and int(x["id"]) == i
                b = bytes.fromhex(x["block"])
                code = b[0] & 127
                if x["rate"]:
                    assert b[3 + code] == RATES.index(int(x["rate"])), x
                if x["civ"]:
                    val = 255 if x["civ"] == "DISABLED" else int(x["civ"][:-1], 16)
                    assert f"{hex(0x80E3 + side)}={val:02x}" in x["extra"], x
                model = (
                    b[1]
                    if x["radio"] in ("YAESU", "BAND DATA")
                    else b[2]
                    if x["radio"] == "TEN-TEC"
                    else ""
                )
                mode = b[0] >> 7 if x["option"] else ""
                choice = (x["radio"], x["model"], x["option"], code, model, mode)
                choices[-1].add(choice)
                rows.append(x)
        assert choices[0] == choices[1], (i, choices[0] ^ choices[1])
        for radio, model, option, code, num, mode in sorted(choices[0]):
            profiles.append(
                dict(
                    id=i,
                    file=x["file"],
                    radio=radio,
                    model=model,
                    option=option,
                    code=code,
                    model_code=num,
                    bit7=mode,
                    baud_index_offset=3 + code
                    if radio not in ("BAND DATA", "NONE") and model != "BAND-DATA"
                    else "",
                    civ_max=cap if radio == "ICOM" else 0,
                )
            )
    write(dest / "cat-choices.csv", profiles)
    write(dest / "cat-addresses.csv", addresses)
    write(dest / "cat-saves.csv", rows)
    print(len(profiles), len(addresses), len(rows))


if __name__ == "__main__":
    combine(list(map(Path, sys.argv[1:3])), Path(sys.argv[3]))
