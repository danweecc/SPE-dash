"""Paired panel trials. No external I/O."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import group, images
from lab import Rig
from plant import Drive, Plant, codes, swr
from relay_bank import Contacts, Timing


def run(job, samples=None):
    a, b, mode, delay = job
    r = Rig((a, b))
    m = r.m
    m.ee[0x8029] = 7
    m.ee[0x8100:0x8130] = bytes([1, 0]) * 24
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    m.ee[0x104B4:0x104BA] = bytes([4, 22, 0, 12, 90, 0])
    rack = r.board.contacts = Contacts(Timing(delay, delay))
    if samples is not None:
        from unicorn import UC_HOOK_CODE

        def capture(u, pc, size, data):
            bus = m.i2c.decode()
            samples.append(
                [
                    delay,
                    r.time - 9500,
                    hex(pc - 0x9D000000),
                    m.c.get(397) & 255,
                    bus["L"],
                    bus["C"],
                    bus["C_IN"],
                    *rack.network,
                    m.adc[0],
                    m.adc[1],
                ]
            )

        for offset in (0xCD34, 0xCC3C):
            m.u.hook_add(
                UC_HOOK_CODE,
                capture,
                begin=0x9D000000 + offset,
                end=0x9D000000 + offset,
            )
    r.advance(9000)
    q = r.plant = Plant(khz=7140, resistance=50 if mode == "recall" else 100, watts=6)
    r.board.counter = True
    if mode in ("recall", "auto"):
        q.loads.route = (1, 0, 1)
        q.drive = Drive(1, 7140, 6, 0, True)
    out = []

    def stage(tag, duration, key=None):
        if key:
            r.press(key)
        last = None
        finished = None
        start = r.time
        while r.time < start + duration:
            r.step()
            reg = m.i2c.decode()
            st = (
                m.c.get(728) & 255,
                m.c.get(0x1A4) & 255,
                m.c.get(0x1644) & 65535,
                *codes(m),
                reg["L"],
                reg["C"],
                reg["C_IN"],
                m.i2c.word(33) >> 7 & 1,
                *rack.network,
                int(rack.k_out),
                m.adc[0],
                m.adc[1],
                round(swr(q.z), 3),
                m.c.get(790) & 65535,
            )
            if (
                tag == "tx"
                and finished is None
                and r.time - start > 500
                and st[0] in (9, 10, 11, 12, 13, 14, 15)
            ):
                finished = r.time + 250
            end = r.time >= start + duration or (
                finished is not None and r.time >= finished
            )
            if st != last or end:
                out.append(
                    [
                        mode,
                        delay,
                        tag,
                        r.time - start,
                        r.time,
                        *st,
                        "|".join(x.strip(" ~") for x in m.screen())[:190]
                        if end
                        else "",
                    ]
                )
                last = st
            if end:
                break

    if mode == "manual":
        for k in (17, 16, 16, 16, 17, 6, 8, 5, 7):
            stage(str(k), 350, k)
    elif mode == "auto":
        stage("tune", 500, 9)
        r.setptt(1)
        stage("tx", 1250 if samples is not None else 20000)
    else:
        stage("operate", 420, 13)
        r.setptt(1)
        q.drive.enabled = False
        stage("ptt", 160)
        q.drive.enabled = True
        stage("lock", 420)
        q.drive.khz = q.khz = 7160
        stage("excursion", 160)
        q.drive.khz = q.khz = 7140
        stage("return", 2000)
        r.setptt(0)
        stage("release", 500)
        r.setptt(1)
        stage("rekey", 300)
    return out


if __name__ == "__main__":
    _, _, p = next(x for x in images(sys.argv[1]) if x[0] == 7)
    jobs = [
        (group(p, 0), group(p, 1), mode, t)
        for mode, t in [
            ("manual", 5),
            ("auto", 5),
            ("auto", 35),
            ("auto", 60),
            ("recall", 5),
        ]
    ]
    with ProcessPoolExecutor(5) as pool, open("relay-full.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "mode",
                "delay",
                "stage",
                "elapsed",
                "tick",
                "tuner",
                "bypass",
                "slot",
                "L",
                "C",
                "side",
                "cmdL",
                "cmdC",
                "cmdIn",
                "cmdK",
                "actualL",
                "actualC",
                "actualIn",
                "contactK",
                "forward",
                "reverse",
                "swr",
                "ratio",
                "lcd",
            ]
        )
        for rows in pool.map(run, jobs):
            w.writerows(rows)
            print(rows[-1], flush=True)
            f.flush()
