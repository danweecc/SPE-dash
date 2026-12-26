"""Offline PK record placement. No host, bootloader code, programmer or live transport."""

from pathlib import Path
from hashlib import sha256
from dataclasses import dataclass
import json

PAGE = 4096
PF = 0x1D000000
BF = 0x1FC00000
MARK = 0x17F4
ERASED = bytes([255]) * PAGE


def digest(x):
    return sha256(x).hexdigest()


def require(test, text):
    if not test:
        raise ValueError(text)


def parse(x):
    require(
        x[:5] == b".PK1\0" and len(x) >= 10 and (len(x) - 10) % 4101 == 0,
        "header or length",
    )
    require(x[-5] == 255, "terminator")
    records = []
    for k in range(5, len(x) - 5, 4101):
        j = x[k]
        b = x[k + 1 : k + 4097]
        require(sum(b) == int.from_bytes(x[k + 4097 : k + 4101], "little"), "page sum")
        records.append((j, b))
    require(
        sum(sum(b) for j, b in records) == int.from_bytes(x[-4:], "little"), "total sum"
    )
    n = sum(j >= 64 for j, b in records)
    m = len(records) - n
    require(
        2 <= m <= 64
        and 2 <= n <= 64
        and [j for j, b in records] == [*range(64, 64 + n), *range(m)],
        "unexpected page order, gap, duplicate or size",
    )
    return records


def catalog():
    return json.loads(Path(__file__).with_name("builds-lab.json").read_text())


def profile(x):
    h = digest(x)
    return next((r for r in catalog() if r["sha256"] == h), None)


def halves(records):
    return tuple(
        b"".join(b for j, b in records if (j >= 64) == side) for side in (0, 1)
    )


class Flash:
    def __init__(self, old=None, capacity=0x80000):
        self.pf = bytearray(b"\xff" * capacity)
        self.boot = bytearray((i * 37 + 51) & 255 for i in range(0x3000))
        self.seal = digest(self.boot)
        if old is not None:
            require(len(old) <= capacity, "old image too large")
            self.pf[: len(old)] = old

    def mark(self):
        self.pf[MARK : MARK + 4] = bytes(4)

    def write(self, addr, b):
        k = addr - PF
        require(k >= 0 and k + len(b) <= len(self.pf), "outside PFM")
        require(k % 4 == 0 and len(b) % 4 == 0, "word alignment")
        require(
            all((u & v) == v for u, v in zip(self.pf[k : k + len(b)], b)),
            "erase required",
        )
        self.pf[k : k + len(b)] = b

    def erase(self, addr):
        k = addr - PF
        require(k >= 0 and k % PAGE == 0 and k + PAGE <= len(self.pf), "invalid erase")
        self.pf[k : k + PAGE] = ERASED


class Pair:
    def __init__(self, old=(None, None), capacity=0x80000):
        self.chips = [Flash(b, capacity) for b in old]

    def install(self, x, reserved=(), observer=None):
        rec = parse(x)
        target = halves(rec)
        for i, b in enumerate(target):
            require(len(b) <= len(self.chips[i].pf), "capacity")
            for side, lo, hi in reserved:
                require(0 <= side < 2 and 0 <= lo < hi, "bad reservation")
                require(
                    side != i or PF + len(b) <= lo or hi <= PF,
                    "reserved region intersects page erase",
                )
        tails = [bytes(c.pf[len(b) :]) for c, b in zip(self.chips, target)]
        for order, (j, b) in enumerate(rec, 1):
            i = int(j >= 64)
            c = self.chips[i]
            k = (j % 64) * PAGE
            c.erase(PF + k)
            if observer:
                observer(order, j, "erase", self, target)
            c.write(PF + k, b)
            if observer:
                observer(order, j, "program", self, target)
            require(c.pf[k : k + PAGE] == b, "page readback")
        self.verify(target)
        require(
            all(c.pf[len(b) :] == t for c, b, t in zip(self.chips, target, tails)),
            "tail modified",
        )
        return tuple(bytes(c.pf[: len(b)]) for c, b in zip(self.chips, target))

    def verify(self, target):
        for c, b in zip(self.chips, target):
            require(digest(c.boot) == c.seal, "boot or config changed")
            require(c.pf[: len(b)] == b, "payload readback mismatch")
            require(c.pf[MARK : MARK + 4] == b"\xff" * 4, "marker not erased")


def load(path):
    x = Path(path).read_bytes()
    require(
        profile(x) is not None,
        "Unrecognized package. Use flash_test.py for placement-only inspection.",
    )
    return Pair().install(x)
