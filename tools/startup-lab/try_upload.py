"""Offline upload and boot trial for two local catalogue packages."""

import argparse
import json
from pathlib import Path

from flash import profile
from lab import Rig
from upload_trials import boot
from virtual_loader import known


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old", type=Path)
    p.add_argument("new", type=Path)
    p.add_argument(
        "--cut",
        nargs=3,
        metavar=("CPU", "PAGE", "PHASE"),
        help="CPU 1 or 2, local page number, erase/half/program",
    )
    p.add_argument(
        "--restore",
        action="store_true",
        help="restore the original checkpoint instead of retrying after a cut",
    )
    a = p.parse_args()
    phase = None
    if a.cut:
        cpu, page, op = a.cut
        if (
            cpu not in ("1", "2")
            or not page.isdecimal()
            or op not in ("erase", "half", "program")
        ):
            p.error("expected e.g. --cut 2 1 half")
        phase = int(cpu) - 1, int(page), op
    elif a.restore:
        p.error("--restore needs a cut point")
    old, new = a.old.read_bytes(), a.new.read_bytes()
    known(new)
    r = Rig(known(old))
    if "fixture_identity" in profile(old):
        r.m.ee[156] = profile(old)["fixture_identity"]
    r.advance(1900)
    result = boot(
        ("rollback" if a.restore else "upload", old, new, bytes(r.m.ee), phase)
    )
    print(json.dumps(result, indent=2))
    return 0 if result[0]["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
