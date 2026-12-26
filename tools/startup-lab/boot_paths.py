"""Map the CPU1 boot input path and exhaustively classify stable matrix snapshots."""

import csv
import sys
from collections import Counter

from fw import dis, group, images
from keys_scan import labels, scan


def check(i, n, p):
    from emulator import builds

    b = group(p, 0)
    d = dis(b)
    peer = dis(group(p, 1))
    loads = lambda z: [k for k, v in z.items() if "0x6050(" in v]
    assert not loads(peer)
    (read,) = loads(d)
    reader = read - 80
    assert d[reader].startswith("addiu $sp")
    decoder = next(k for k, v in d.items() if v == "lbu $a2, 3($a0)" and k < 0x6000)

    def calls(target):
        return [
            k
            for k, v in d.items()
            if v in ("jal " + hex(0xD000000 + target), "j " + hex(0xD000000 + target))
        ]

    refs = calls(reader)
    (decode,) = calls(decoder)
    assert len(refs) == 5 and refs[0] < decode < refs[-1] and refs[-1] - refs[0] < 512
    (pop,) = calls(0x1884)
    dispatch = builds[i]["start"]
    assert calls(pop - 8) == [dispatch - 8]
    sends = [
        k - 4
        for k, v in d.items()
        if decoder < k < decoder + 1800
        and v.startswith("ori ")
        and v.endswith(", 0x100")
        and d[k - 4] == "jal 0xd001818"
    ]
    assert len(sends) == 2
    res = scan(b, d, raw=True)
    vals = Counter(res)
    names = {}
    for j, v in enumerate(res):
        if j.bit_count() <= 2 and v:
            name = " + ".join(labels[k + 1] for k in range(17) if j >> k & 1)
            if v not in names or j.bit_count() == 1:
                names[v] = name
    assert set(vals) == {0, *names} and len(names) == (
        33 if i == 11 else 32 if i == 24 else 34
    )

    def fmt(xs):
        return " ".join(f"{k:X}" for k in xs)

    print(i, len(vals), vals[0], flush=True)
    return (
        [
            n,
            fmt([read]),
            fmt(refs),
            fmt([decoder, decode]),
            fmt(sends),
            fmt([pop, dispatch - 8, dispatch]),
            len(names),
            vals[0],
            sum(c for k, c in vals.items() if 0 < (k & 63) <= 17) - 17,
        ],
        [[n, f"{v:02X}", names.get(v, "none"), c] for v, c in sorted(vals.items())],
        res,
    )


if __name__ == "__main__":
    with (
        open("boot-paths.csv", "w", newline="") as f,
        open("boot-masks.csv", "w", newline="") as g,
    ):
        a = csv.writer(f)
        b = csv.writer(g)
        a.writerow(
            [
                "file",
                "portb_load",
                "reader_calls",
                "decoder_and_call",
                "queue_calls",
                "pop_call_filter_call_dispatch",
                "distinct_nonzero",
                "zero_masks",
                "multi_masks_aliasing_single",
            ]
        )
        b.writerow(["file", "raw_hex", "representative", "masks"])
        cols = []
        for i, n, p in images(sys.argv[1]):
            path, masks, res = check(i, n, p)
            cols.append((n, res))
            a.writerow(path)
            b.writerows(masks)

    with open("boot-pairs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["contacts"] + [n for n, res in cols])
        for j in range(1, 18):
            for k in range(j + 1, 18):
                idx = (1 << (j - 1)) | (1 << (k - 1))
                w.writerow(
                    [labels[j] + " + " + labels[k]]
                    + [f"{res[idx]:02X}" for n, res in cols]
                )
