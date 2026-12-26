"""Observe the modeled receive buffer and the actual CPU1 mirror store separately."""

import csv
import sys
from collections import deque

from unicorn import UC_HOOK_CODE

from fw import group, images
from lab import Rig


def trace(i, name, pages, store):
    r = Rig((group(pages, 0), group(pages, 1)))
    r.board.schematic = True
    r.io.set(4, True)
    r.advance(2000)
    r.reset_cpu(0)
    events = []

    def log(kind):
        events.append((name, r.time - 2000, kind))

    class Buffer(deque):
        def popleft(self):
            word = super().popleft()
            if word >> 26 == 7:
                log("read")
            return word

        def clear(self):
            if self and self[0] >> 26 == 7:
                log("overwritten")
            super().clear()

        def append(self, word):
            if word >> 26 == 7:
                log("received")
            super().append(word)

    assert not r.m.spi
    r.m.spi = Buffer()
    pc = 0x9D000000 + int(store, 16)
    r.m.u.hook_add(UC_HOOK_CODE, lambda *_: log("store instruction"), begin=pc, end=pc)
    r.advance(2200)
    assert r.remote_status()[3] == 1 and any(
        e[2] == "store instruction" for e in events
    )
    first_read = next(dt for _, dt, kind in events if kind == "read")
    assert r.spi_restart.read - first_read in (0.25, 0.5), (vars(r.spi_restart), events)
    assert r.spi_restart.match == r.spi_restart.read
    return events


if __name__ == "__main__":
    with open("spi-remote.csv") as src:
        stores = {x["file"]: x["main_store"] for x in csv.DictReader(src)}
    with open("spi-buffer.csv", "w", newline="") as out:
        w = csv.writer(out)
        w.writerow(["file", "slice_start", "event"])
        for i, name, pages in images(sys.argv[1]):
            if i in (7, 11, 24):
                rows = trace(i, name, pages, stores[name])
                print(rows, flush=True)
                w.writerows(rows)
