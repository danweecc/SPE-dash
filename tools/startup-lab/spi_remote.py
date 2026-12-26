"""Verify type 07 mirror decoding and update timing on all supported application pairs."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import dis, group, images
from lab import Rig


def test(job):
    i, n, a, b, start = job
    d = dis(a)
    peer = dis(b)
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    r.board.schematic = True
    r.io.set(4, True)
    slot = r.m.remote_slot
    assert slot is not None
    suffix = hex(slot - 0x8170) + "($gp)"
    refs = [k for k, v in d.items() if v.endswith(suffix)]
    (store,) = [k for k in refs if d[k].startswith("sb ")]
    (off,) = [k for k in refs if k >= start and d[k].startswith("lbu ")]
    (pin,) = [
        k
        for k, v in peer.items()
        if v.startswith("andi ")
        and v.endswith(", 0x8000")
        and peer.get(k + 12, "").endswith(", 0x10")
    ]
    (post,) = [
        k for k, v in d.items() if v.endswith(" $zero, 0x10a") and 0x4000 < k < 0x9000
    ]
    waits = [
        x.split(", ")[-1]
        for k, x in d.items()
        if post - 160 <= k < post and x.startswith("addiu $a1, $a0,")
    ]
    assert len(waits) == 2
    r.advance(1650)
    before = r.remote_status()
    r.link = False
    r.io.set(4, False)
    r.advance(1900)
    during = r.remote_status()
    r.link = True
    r.advance(2150)
    after = r.remote_status()
    assert before[:2] == (1, 1) and before[3] == 1
    assert during[:2] == (0, 1) and during[2] >= 250 and during[3] == 1
    assert after[:2] == (0, 0) and after[2] < 150 and after[3] == 0
    return [
        n,
        *[f"{k:X}" for k in (pin, store, slot, off, post)],
        *waits,
        *before,
        *during,
        *after,
    ]


if __name__ == "__main__":
    ims = list(images(sys.argv[1]))
    from emulator import builds

    with ProcessPoolExecutor(10) as pool, open("spi-remote.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "file",
                "peer_pin_test",
                "main_store",
                "ram",
                "off_load",
                "post_off",
                "assertion_wait",
                "release_wait",
            ]
            + [
                s + "_" + x
                for s in ("before", "cut", "restored")
                for x in ("pin", "rx", "age", "ram")
            ]
        )
        for row in pool.map(
            test,
            [(i, n, group(p, 0), group(p, 1), builds[i]["start"]) for i, n, p in ims],
        ):
            w.writerow(row)
            f.flush()
            print(row[:8], flush=True)
