"""Offline CPU1 serial probes with synthetic working serial numbers in virtual RAM."""

import sys, csv
from pathlib import Path
from multiband_atu import fixture, job_for, select_band


def probe(job):
    i, name = job[:2]
    ip, sn = {28: (0x3C0, 0x4D2), 6: (0x3D0, 0x4E6)}[i]
    r = fixture(job, cat=True, tuner=True)
    m = r.m
    select_band(r, 4, 14050)

    def info():
        for _ in range(4):
            r.press(14)
            r.advance(r.time + 500)
            if "SYSTEM INFO" in m.screen()[0]:
                return
        raise AssertionError(m.screen())

    info()

    def send(label, data, ch=1):
        before = len(m.changes)
        m.tx[ch].clear()
        if data:
            r.send(data, ch)
        else:
            info()
        r.advance(r.time + 500)
        reply = bytes(m.tx[ch])
        return dict(
            package=name,
            test=label,
            channel=["antenna", "remote"][ch],
            request=data.hex(" "),
            length=len(reply),
            response=reply[:40].hex(" "),
            ram=bytes(m.u.mem_read(ip, 4)).hex(" "),
            series=m.screen()[3].strip(),
            indicator=m.screen()[4].strip(),
            writes=len(m.changes) - before,
        )

    def frame(payload):
        p = bytes.fromhex(payload)
        return b"UUU" + bytes([len(p)]) + p + bytes([sum(p) % 256])

    addr = frame("942a01a8c0")
    for label, data, ch in [
        ("status", frame("90"), 1),
        ("lcd", frame("80"), 1),
        ("read", frame("94"), 1),
        ("bad sum", addr[:-1] + b"\0", 1),
        ("wrong channel", addr, 0),
        ("announce", addr, 1),
        ("reopen", b"", 1),
        ("sentinel", frame("94ff000000"), 1),
        ("reopen FF", b"", 1),
        ("clear", frame("9400000000"), 1),
        ("reopen zero", b"", 1),
        ("remote ASCII", b"FA;IF;", 1),
        ("FA", b"FA;", 0),
        ("IF", b"IF;", 0),
    ]:
        yield send(label, data, ch)
    for serial in (0x1200, 0x1234, 0x12EE, 0x12FF):
        m.c.put(sn, serial, 2)
        yield send(hex(serial), frame("94"))


if __name__ == "__main__":
    may, june, out = map(Path, sys.argv[1:])
    rows = [row for p in (may, june) for row in probe(job_for(p))]
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
