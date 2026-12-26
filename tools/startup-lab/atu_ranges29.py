"""Identify frequency records, with selector metadata preceding limits."""

from migration29 import all_jobs, write, Path, sys
import struct, csv


def ranges(j):
    i, n, a, _ = j
    (start,) = [
        k
        for k in range(0, len(a) - 32, 2)
        if a[k : k + 2] == b"\xf4\x06" and b"\xfe\x06" in a[k : k + 32]
    ]
    small = n.endswith("pk1")
    stride = 12 if i == 24 else 18 if small else 28
    for ix in range(256):
        off = start + stride * ix
        lo, hi, holdlo, holdhi = struct.unpack_from("<4H" if small else "<4I", a, off)
        if lo in (65535, 4294967295):
            return
        selector = struct.unpack_from(
            "<H", a, off - (2 if i == 24 else 8 if small else 10)
        )[0]
        assert selector < 512 and lo <= hi
        yield dict(
            id=i,
            file=n,
            index=ix,
            selector=selector,
            low=lo,
            high=hi,
            hold_low=holdlo,
            hold_high=holdhi,
            table_offset=hex(off),
            review_hold=int(not holdlo <= lo <= hi <= holdhi),
            status="special" if lo >= 65000 else "candidate",
        )
    raise ValueError(n)


if __name__ == "__main__":
    data = [x for j in all_jobs() for x in ranges(j)]
    with (
        Path(__file__).resolve().parent.parent / "menu-lab" / "atu-bands.csv"
    ).open() as f:
        bykey = {(x["firmware"], x["index"]): x for x in csv.DictReader(f)}
    for x in data:
        y = bykey.get((x["file"], str(x["index"])))
        if y and y["status"] == "regular":
            assert (x["selector"], x["low"], x["high"]) == tuple(
                int(y[k]) for k in ("selector", "first_kHz", "last_kHz")
            ), (x, y)
            x["status"] = "verified"
    write(Path(sys.argv[6]) / "atu-ranges-29.csv", [r for r in data if r["id"] < 29])
    extra=[r for r in data if r["id"]>=29]
    if extra:
        write(Path(sys.argv[6]) / "atu-ranges-extra.csv", extra)
