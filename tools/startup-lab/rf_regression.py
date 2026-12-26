"""Offline regression matrix. Same four private inputs as speed_matrix.py."""

from concurrent.futures import ProcessPoolExecutor
import csv
import gc
import os
from pathlib import Path

from checkpoint import Checkpoint
from rx28 import fixture, jobs
from timeline import apply, result, fingerprint


class Detector:
    """Fixed receiver inputs from tune_windows, independent of firmware RAM layout."""
    temp, khz, load, fans = 23, 7140, 100, None
    forward = drive = False
    lc = None

    def update(self, r):
        r.board.inject(self)
        r.m.adc[:4] = [122, 41, 122, 37] if self.forward else [0] * 4
        d = r.m.i2c.decode()
        self.lc = tuple(d[k] for k in ("L", "C", "C_IN", "C_OUT"))


def observe(r):
    s = result(r)
    for name, c in (("main", r.m), ("peer", r.p)):
        s[name]["devices"] = fingerprint(
            c.spi, c.pending, c.latch, c.adc, sorted(c.adcounts.items()),
            c.pots, c.spi1, c.bus, c.ptr, c.i2c.frames,
            sorted((i, d.reg, d.ptr) for i, d in c.i2c.chips.items()),
            c.pm, c.pointer, c.args, c.cmd, c.writes,
        )
    return s


def exercise(job, backend):
    os.environ["SPE_FAST"] = backend
    r = fixture(job, tuner=True)
    start = Checkpoint(r)
    actual = {"startup": observe(r)}
    if not r.n:
        raise AssertionError("No startup SPI traffic")

    def advance(ms):
        r.advance(r.time + ms)

    for cmd in (0x90, 0x80):
        r.send(bytes([85, 85, 85, 1, cmd, cmd]))
        advance(150)
        actual[f"serial {cmd:x}"] = observe(r)
    tx = len(r.m.tx[1])
    r.press(3)
    advance(400)
    actual["band+"] = observe(r)
    r.press(2)
    advance(400)
    actual["band-"] = observe(r)
    r.press(4)
    advance(400)
    actual["antenna"] = observe(r)
    writes = len(r.m.changes)
    # Deliberately perturb both volatile and persistent state before rollback.
    r.m.ee[-1] ^= 1
    r.p.ee[-1] ^= 1
    start.restore()
    if observe(r) != actual["startup"]:
        raise AssertionError("Incomplete rollback")
    r.plant = Detector()
    r.board.counter = True
    r.press(9)
    advance(500)
    r.setptt(1)
    states = set()
    r.plant.forward = r.plant.drive = True
    before = r.m.adcounts[0]
    for _ in range(2900):
        r.step()
        states.add(r.plant.lc)
    samples = r.m.adcounts[0] - before
    actual["tune request"] = observe(r)
    active = Checkpoint(r)

    def trip():
        r.board.faults.add("SWR trip")
        advance(100)
        if r.m.pins(0) & 32768:
            raise AssertionError("Missing protection stimulus")
        return observe(r)

    actual["trip"] = trip()
    active.restore()
    if trip() != actual["trip"]:
        raise AssertionError("Protection replay diverged")
    start.restore()
    apply(r, "load", [[7100, 0, 0]], 7100, 0)
    r.plant.temp = 95
    advance(250)
    if r.m.adc[5] < 250:
        raise AssertionError("Missing thermal stimulus")
    actual["heat"] = observe(r)
    start.restore()
    r.link = False
    advance(75)
    actual["link loss"] = observe(r)
    r.link = True
    advance(275)
    actual["recovery"] = observe(r)
    return actual, (tx, writes, samples, len(states))


def compare(job):
    ref, info = exercise(job, "hybrid")
    gc.collect()
    new, details = exercise(job, "native")
    gc.collect()
    diffs = [k for k in ref if ref[k] != new[k]]
    if info != details:
        diffs.append("metrics")
    row = (*job[:2], len(ref), *details, "|".join(diffs) or "match")
    print(*row, flush=True)
    return row


def validate(rows):
    with Path(__file__).with_name("rf-regression.csv").open(newline="") as f:
        baseline = list(csv.reader(f))[1:]
    if [int(row[0]) for row in rows] != list(range(28)):
        raise ValueError("Incomplete matrix")
    if [list(map(str, row)) for row in rows] != baseline:
        raise ValueError("Regression detected. Compare printed rows with rf-regression.csv")


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(compare, jobs()))
    validate(rows)
    print("28 builds matched both backends and recorded activity")
