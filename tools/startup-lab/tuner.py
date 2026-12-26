"""Run the June application tuner as an isolated ADC-driven firmware test."""

from plant import *
from flash import catalog, digest, Path, json
from unicorn.mips_const import UC_MIPS_REG_PC
from functools import lru_cache


@lru_cache(8)
def settings(buf):
    i = next(row["id"] for row in catalog() if row["images"][0]["sha"] == digest(buf))
    if i == 28:
        return dict(start=0xD310, st=0x2D8, en=0x3AD, lc=0x7A4, tab=0x162F,
                    delay=47, ratio=0x312, stubs=[0xBF68, 0xBA18, 0xBCE0],
                    counter=0x18D), dis(buf)
    return json.loads(Path(__file__).with_name("atu-profiles.json").read_text())[
        i
    ], dis(buf)


from continuous import package, Board, BASE
from matrix import CPU, dis, UC_MIPS_REG_RA
import sys, csv


def trial(buf, z, flip=False, khz=7100, band=2, limit=3000):
    h, zmap = settings(buf)
    cpu = CPU(buf, zmap)
    m = Board(cpu)
    u = m.c.u
    for j in h["stubs"]:
        u.mem_write(0x1D000000 + j, bytes.fromhex("0800e00300000000"))
    cpu.put(h["en"], 1, 1)
    cpu.put(h["tab"], band, 1)
    cpu.put(h["lc"] + 2, 10, 1)
    cpu.put(h["lc"] + 6, 100, 2)
    cpu.put(h["counter"], h["delay"], 1)
    rows = []
    for i in range(limit):
        for _ in range(h["delay"]):
            l, c, s = codes(m, h["lc"])
            zi = network(khz, z, l, c, bool(s) ^ flip)
            f, r = counts(zi, 25)
            m.adc[:2] = [f, r]
            u.reg_write(UC_MIPS_REG_RA, BASE + 0x3F000)
            u.emu_start(BASE + h["start"], BASE + 0x3F000, count=5000)
            if u.reg_read(UC_MIPS_REG_PC) != BASE + 0x3F000:
                raise RuntimeError("tuner call exceeded budget")
            if cpu.get(h["st"]) & 255 >= 9:
                break
        state = cpu.get(h["st"]) & 255
        rows.append(
            (
                i,
                l,
                c,
                s,
                round(swr(zi), 4),
                f,
                r,
                (cpu.get(h["ratio"]) & 65535) / 100,
                state,
            )
        )
        if state >= 9:
            break
    l, c, s = codes(m, h["lc"])
    return rows, (l, c, s, round(swr(network(khz, z, l, c, bool(s) ^ flip)), 4))


if __name__ == "__main__":
    b = package(sys.argv[1])[0]
    with open("summary.csv", "w", newline="") as summary, open(
        "tuner.csv", "w", newline=""
    ) as f:
        stats = csv.writer(summary)
        stats.writerow(
            "load flip windows initial_SWR selected_L selected_C side final_SWR".split()
        )
        w = csv.writer(f)
        w.writerow(
            "load flip window L C side model_SWR AN0 AN1 firmware_SWR state".split()
        )
        for z in [50 + 0j, 100 + 0j, 25 - 20j, 75 + 25j]:
            for swap in (False, True):
                rows, end = trial(b, z, swap)
                assert rows[-1][-1] == 9 and end[-1] < rows[0][4]
                stats.writerow([z, swap, len(rows), rows[0][4], *end])
                print(z, swap, len(rows), rows[0], rows[-1], end, flush=True)
                for row in rows:
                    w.writerow([z, swap, *row])
