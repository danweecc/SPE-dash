"""Host-side simulated dual loader, with no transport or hardware interfaces."""

from dataclasses import dataclass

from flash import MARK, PAGE, PF, Pair, digest, halves, parse, profile, require


@dataclass(frozen=True)
class Snapshot:
    flash: tuple
    boot: tuple
    ee: bytes
    image: bytes


def known(data):
    require(profile(data) is not None, "unknown application profile")
    return halves(parse(data))


class Loader:
    """The host retains the checkpoint and commit state across virtual power cuts."""

    def __init__(self, old, ee):
        self.pair = Pair(known(old))
        self.ee = bytes(ee)
        require(len(self.ee) == 262144, "full virtual EEPROM required")
        self.current = bytes(old)
        self.pending = None
        self.backup = None

    def snapshot(self):
        require(self.pending is None, "update incomplete")
        self.readback()
        return Snapshot(
            tuple(bytes(c.pf) for c in self.pair.chips),
            tuple(bytes(c.boot) for c in self.pair.chips),
            self.ee,
            self.current,
        )

    def readback(self):
        require(self.pending is None, "update incomplete")
        target = known(self.current)
        self.pair.verify(target)
        return tuple(bytes(c.pf[: len(b)]) for c, b in zip(self.pair.chips, target))

    def begin(self, data):
        require(self.pending is None, "update incomplete")
        target = known(data)
        for c, b in zip(self.pair.chips, target):
            require(len(b) <= len(c.pf), "capacity")
            require(b[MARK : MARK + 4] == b"\xff" * 4, "marker")
        self.backup = self.snapshot()
        self.pending = bytes(data)

    def steps(self):
        """Each yield is a possible cut. Re-enter from the start after a cut."""
        data = self.pending
        require(data is not None, "no update")
        self.attempt = token = object()
        for side in (1, 0):
            self.pair.chips[side].mark()
            yield side, 1, "mark"
            require(self.pending is data and self.attempt is token, "obsolete upload")
        for j, b in parse(data):
            side = int(j >= 64)
            page = j % 64
            c = self.pair.chips[side]
            k = page * PAGE
            c.erase(PF + k)
            yield side, page, "erase"
            require(self.pending is data and self.attempt is token, "obsolete upload")
            mid = PAGE // 2
            c.write(PF + k, b[:mid])
            yield side, page, "half"
            require(self.pending is data and self.attempt is token, "obsolete upload")
            c.write(PF + k + mid, b[mid:])
            yield side, page, "program"
            require(self.pending is data and self.attempt is token, "obsolete upload")
            require(c.pf[k : k + PAGE] == b, "page readback")
        target = halves(parse(data))
        self.pair.verify(target)
        for c, b, old in zip(self.pair.chips, target, self.backup.flash):
            require(c.pf[len(b) :] == old[len(b) :], "tail changed")
        require(self.ee == self.backup.ee, "EEPROM changed during upload")
        self.current = data
        self.pending = None

    def retry(self):
        for _ in self.steps():
            pass
        return self.readback()

    def restore(self):
        """External host rollback only. Never reconstruct missing boot contents."""
        cp = self.backup
        require(cp is not None, "no checkpoint")
        for c, boot in zip(self.pair.chips, cp.boot):
            require(
                bytes(c.boot) == boot and digest(c.boot) == c.seal, "boot guard changed"
            )
        self.pair = Pair(cp.flash)
        self.ee = cp.ee
        self.current = cp.image
        self.pending = None
        require(self.snapshot() == cp, "restore mismatch")
        return self.readback()
