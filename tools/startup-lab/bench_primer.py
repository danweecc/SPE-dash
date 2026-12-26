"""Offline native benchmark for the fixed August 2020 2K and optional recovery pair."""

import sys, platform, time, statistics
from pathlib import Path
from primer_probe import observe
from flash import load, digest, require
from lab import Rig
import unicorn

NORMAL_SHA = "68ceb5279a5fd545e481035e28a904d088046882a582e12f002b319c01791144"


def verify(r, expected):
    require(
        r.m.backend == r.p.backend == "native",
        "set SPE_FAST=native and build the native backend",
    )
    require((r.n, len(r.m.changes)) == (19497, 4), "unexpected SPI or EEPROM activity")
    lcd = " / ".join(x.strip(" ~") for x in r.m.screen() if x.strip(" ~"))
    require(expected in lcd, "unexpected final display")
    print(r.m.backend, r.p.backend, r.n, len(r.m.changes), lcd, flush=True)


def benchmark(normal, service=None):
    normal = Path(normal)
    require(digest(normal.read_bytes()) == NORMAL_SHA, "expected 13_08_20_A.pk1")
    peer = load(normal)[1]
    data = Path(service).read_bytes() if service else None
    print(
        platform.node(),
        platform.python_version(),
        unicorn.__version__,
        normal.name,
        NORMAL_SHA,
        flush=True,
    )
    rows = []
    for i in range(3):
        start = time.perf_counter()
        r = Rig(normal)
        built = time.perf_counter()
        r.advance(10500)
        done = time.perf_counter()
        verify(r, "Standby")
        row = [built - start, done - built]
        if data is not None:
            t = time.perf_counter()
            q, s = observe(data, peer, bytes([255]) * 262144)
            elapsed = time.perf_counter() - t
            verify(q, "NOW LOAD THE FIRMWARE")
            row.append(elapsed)
        rows.append(row)
        print(row, flush=True)
    for name, times in zip(
        ("construction", "normal advance", "whole recovery"), zip(*rows)
    ):
        median = statistics.median(times)
        print(
            name,
            median,
            "s",
            10.5 / median if name != "construction" else "",
            "x real time" if name != "construction" else "",
        )


if __name__ == "__main__":
    benchmark(*sys.argv[1:])
