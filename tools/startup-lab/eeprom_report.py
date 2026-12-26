"""Offline interpretation only. Never open a live device or modify an input file."""

import csv, json, argparse, hashlib
from pathlib import Path
from functools import lru_cache
from flash import catalog
import calibration

ROOT = Path(__file__).resolve().parent
RATES = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)


@lru_cache(None)
def table(name, i):
    with (ROOT / name).open() as f:
        return [x for x in csv.DictReader(f) if int(x["id"]) == i]


def cat(i, e, side):
    p = 0x8029 + 27 * (side - 1)
    b = e[p : p + 27]
    result = dict(offset=hex(p), raw=b.hex(), warnings=[])
    code = b[0] & 127
    for x in table("cat-choices.csv", i):
        if int(x["code"]) != code:
            continue
        if (
            x["model_code"]
            and int(x["model_code"]) != b[2 if x["radio"] == "TEN-TEC" else 1]
        ):
            continue
        if x["bit7"] and int(x["bit7"]) != b[0] >> 7:
            continue
        result.update(radio=x["radio"], model=x["model"], option=x["option"] or None)
        if x["baud_index_offset"]:
            index = b[int(x["baud_index_offset"])]
            result["baud"] = RATES[index] if index < len(RATES) else None
            if index >= len(RATES):
                result["warnings"].append("unknown baud code")
        if int(x["civ_max"]):
            v = e[0x80E3 + side]
            result["civ"] = "DISABLED" if v == 255 else f"{v:02X}h"
            if v != 255 and not 1 <= v <= int(x["civ_max"]):
                result["warnings"].append("outside selectable CI-V range")
        if b[0] & 128 and not x["bit7"]:
            result["warnings"].append("bit 7 present without a menu option")
        return result
    result["warnings"].append("unknown or uninitialized interface/model")
    return result


def decode(i, e):
    if len(e) != 262144:
        raise ValueError("full 256 KiB simulation image required")
    spec = next(x for x in catalog() if x["id"] == i)
    two = spec["name"].endswith("pk1")
    grid = 0x8001 if i == 24 else 0x8100
    n = 10 if i == 24 else 11 if two else 12
    out = dict(
        build=i,
        file=spec["name"],
        sha256=hashlib.sha256(e).hexdigest(),
        identity_raw=e[179 if two else 156],
        settings_byte=hex(e[1]),
        settings_masks={
            k: bool(e[1] & v)
            for k, v in [("beep", 2), ("start", 4), ("temperature", 8)]
        }
        if e[1] != 255
        else None,
        bank_raw=None if two else e[44],
        cat=[cat(i, e, s) for s in (1, 2)],
        calibration=calibration.inspect(spec["images"][0]["sha"], e),
        assignments=[],
        atu=[],
    )
    for g in range(2):
        scope = f"input {g + 1}" if two else "bank " + "AB"[g]
        for j in range(n):
            p = grid + 2 * (g * n + j)
            w = int.from_bytes(e[p : p + 2], "little")
            out["assignments"].append(
                dict(
                    scope=scope,
                    index=j,
                    offset=hex(p),
                    word=hex(w),
                    selected=((w >> 12) & 3) + 1 if w != 65535 else None,
                    slots=[
                        dict(port=(w >> k) & 7, flag=bool(w & (8 << k)))
                        for k in range(0, 12 if two else 8, 4)
                    ]
                    if w != 65535
                    else [],
                )
            )
        for a in range(1, 7):
            for row in table("atu-ranges-29.csv" if i<29 else "atu-ranges-extra.csv", i):
                if row["status"] == "special":
                    continue
                s = int(row["selector"])
                p = (
                    65536
                    + g * 32768
                    + (a * 1024 + 3 * s if s < 256 else 8192 + a * 2048 + 3 * (s - 256))
                )
                l, c, h = e[p : p + 3]
                raw = e[p : p + 3].hex()
                data = dict(
                    scope=scope,
                    antenna=a,
                    selector=s,
                    offset=hex(p),
                    raw=raw,
                    kHz=[int(row["low"]), int(row["high"])],
                    status=row["status"],
                )
                if raw == "ffffff":
                    data["record"] = "erased"
                elif l > 127 or h & 188:
                    data["record"] = "unknown"
                else:
                    data.update(
                        record="zero or unused" if not (l or c or h) else "encoded",
                        L=l,
                        C=c + 256 * (h & 3),
                        side=h >> 6,
                    )
                out["atu"].append(data)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=int, choices=range(29))
    p.add_argument("snapshot", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--compare-as", type=int, choices=range(29))
    a = p.parse_args()
    e = a.snapshot.read_bytes()
    report = decode(a.build, e)
    if a.compare_as is not None:
        report["same_bytes_other_profile"] = decode(a.compare_as, e)
    with a.report.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2)
