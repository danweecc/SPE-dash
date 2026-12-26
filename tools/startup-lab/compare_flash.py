"""Offline application startup with a retained virtual EEPROM."""

import argparse, json
from pathlib import Path
from flash import parse, halves, profile, require
from startup import test
from lab import Rig


def known(path):
    data = Path(path).read_bytes()
    require(profile(data), f"Unknown execution profile for {path}")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--peer", help="Artificially substitute peer at execution")
    p.add_argument(
        "--identity", type=lambda s: int(s, 0), choices=range(256), metavar="BYTE"
    )
    p.add_argument(
        "--eeprom",
        help="Use a saved 64 KiB virtual EEPROM instead of starting the old pair",
    )
    a = p.parse_args()
    old = halves(parse(known(a.old)))
    data = known(a.new)
    peer = halves(parse(known(a.peer)))[1] if a.peer else None
    if a.eeprom:
        ee = bytearray(Path(a.eeprom).read_bytes())
        require(len(ee) in (65536, 262144), "EEPROM length")
    else:
        r = Rig(old)
        r.advance(1900)
        ee = bytearray(r.m.ee)
    if a.identity is not None:
        ee[156] = a.identity
    d, s = test(("comparison", old, data, bytes(ee), peer, Path(a.new).name))
    print(
        json.dumps(
            dict(
                old=Path(a.old).name,
                peer=Path(a.peer).name if a.peer else None,
                result=d,
                screens=s,
            ),
            indent=2,
        )
    )
