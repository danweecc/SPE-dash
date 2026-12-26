"""Enumerate all modeled cut points, branching from the actual partial flash."""

import sys
from copy import deepcopy
from pathlib import Path

from flash import MARK, halves, parse, profile, require
from upload_trials import save
from virtual_loader import Loader


def blocked(action, reason):
    try:
        action()
    except ValueError as e:
        require(reason in str(e), str(e))
        return
    raise AssertionError("unexpected acceptance")


def sweep(old, new, ee):
    loader = Loader(old, ee)
    before = loader.snapshot()
    loader.begin(new)
    target = halves(parse(new))
    for side, page, op in loader.steps():
        cut = deepcopy(loader)
        blocked(cut.readback, "incomplete")
        good = [c.pf[: len(b)] == b for c, b in zip(cut.pair.chips, target)]
        markers = all(c.pf[MARK : MARK + 4] == b"\xff" * 4 for c in cut.pair.chips)
        retry = deepcopy(cut)
        require(retry.retry() == target and retry.ee == ee, "retry failed")
        cut.restore()
        require(cut.snapshot() == before, "rollback failed")
        yield {
            "source": profile(old)["name"],
            "target": profile(new)["name"],
            "cpu": side + 1,
            "page": page,
            "phase": op,
            "markers_clear": int(markers),
            "main_exact": int(good[0]),
            "peer_exact": int(good[1]),
            "launch_blocked": 1,
            "retry_verified": 1,
            "restore_verified": 1,
        }
    require(loader.readback() == target, "commit failed")


def negative(old, new, ee):
    l = Loader(old, ee)
    snap = l.snapshot()
    for data, reason in [
        (new[:-1], "unknown"),
        (new[:10] + bytes([new[10] ^ 1]) + new[11:], "unknown"),
    ]:
        blocked(lambda data=data: l.begin(data), reason)
        require(l.snapshot() == snap, "preflight mutated state")
    l.begin(new)
    stale = l.steps()
    next(stale)
    l.restore()
    blocked(lambda: next(stale), "obsolete")
    require(l.snapshot() == snap, "stale writer")
    l.begin(new)
    steps = l.steps()
    for event in steps:
        if event == (1, 0, "program"):
            break
    l.pair.chips[1].pf[0] ^= 1
    blocked(lambda: next(steps), "page readback")
    blocked(l.readback, "incomplete")
    l.retry()
    l.ee = bytes(len(ee))
    l.restore()
    require(l.snapshot() == snap, "EEPROM rollback")
    l.begin(new)
    l.pair.chips[0].boot[0] ^= 1
    blocked(l.restore, "boot guard")
    blocked(l.retry, "boot or config")
    blocked(l.readback, "incomplete")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import builds, firmware

    ee = bytes(range(256)) * 1024
    files = {i: firmware(builds[i]) for i in (1, 7, 19)}
    negative(files[19], files[7], ee)
    rows = []
    for i in (1, 19):
        cases = list(sweep(files[i], files[7], ee))
        require(len(cases) == 2 + 3 * len(parse(files[7])), "case count")
        rows.extend(cases)
        print(
            i,
            len(cases),
            sum(
                r["markers_clear"] and not (r["main_exact"] and r["peer_exact"])
                for r in cases
            ),
            flush=True,
        )
    save("upload-cuts.csv", rows)
