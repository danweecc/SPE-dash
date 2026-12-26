"""Offline cut, retry, restore and application trials on private catalogued packages."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from flash import halves, parse, profile, require
from virtual_loader import Loader


def boot(job):
    label, old, new, ee, phase = job
    from startup import run_readback

    loader = Loader(old, ee)
    loader.begin(new)
    if phase:
        for side, page, op in loader.steps():
            if (side, page, op) == phase:
                break
        else:
            raise AssertionError("cut not reached")
    if label == "rollback":
        loader.restore()
    else:
        loader.retry()

    def check(case, link=True):
        d, _ = run_readback(
            loader.pair,
            loader.readback(),
            loader.ee,
            case,
            profile(loader.current)["name"],
            link=link,
            retain=loader,
        )
        d["healthy"] = bool(
            d["LCD"]
            and d["SET"]
            and not d["wrong"]
            and not d["fault"]
            and d["main_active"]
            and d["peer_active"]
            and d["main_irq"]
            and d["peer_irq"]
        )
        d["ee_changed_bytes"] = sum(a != b for a, b in zip(loader.ee, ee))
        return d

    result = [check(label, label != "link-loss")]
    if not result[0]["healthy"]:
        loader.restore()
        result.append(check(label + "-restored"))
    return result


def save(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(files):
    from lab import Rig

    initial = {}
    for i in (19, 1, 7):
        r = Rig(halves(parse(files[i])))
        r.advance(1900)
        initial[i] = bytes(r.m.ee)
        print(i, len(initial[i]), initial[i][156], flush=True)
    trials = [
        ("normal", 1, 7, None),
        ("both-changed", 19, 7, None),
        ("peer-cut", 19, 7, (1, 1, "half")),
        ("mixed-cut", 19, 7, (0, 0, "erase")),
        ("main-cut", 19, 7, (0, 12, "half")),
        ("rollback", 19, 7, (0, 12, "half")),
        ("wrong-build", 7, 0, None),
        ("link-loss", 19, 7, None),
    ]
    with ProcessPoolExecutor(4) as pool:
        results = list(
            pool.map(
                boot,
                [
                    (name, files[a], files[b], initial[a], cut)
                    for name, a, b, cut in trials
                ],
            )
        )
    rows = [row for trial in results for row in trial]
    save("upload-startup.csv", rows)
    for row in rows:
        print(row["case"], row["healthy"], row["wrong"], row["fault"])
    for row in rows:
        require(
            row["healthy"] == (row["case"] not in ("wrong-build", "link-loss")),
            row["case"],
        )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import builds, firmware

    run({i: firmware(builds[i]) for i in (0, 1, 7, 19)})
