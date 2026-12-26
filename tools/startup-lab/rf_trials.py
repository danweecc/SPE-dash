"""Paired CPU counter test without CAT. Uses the same motherboard path as the panel."""

from fw import images, group, sys, csv, dis
from lab import Rig
from types import SimpleNamespace
from concurrent.futures import ProcessPoolExecutor
from unicorn.mips_const import UC_MIPS_REG_GP


def run(job):
    n, a, b = job
    r = Rig((a, b))
    m = r.m
    if n.endswith("pk4"):
        m.ee[156] = 61
    r.advance(1900)
    r.press(13)
    r.advance(2320)
    r.setptt(1)
    r.advance(2480)
    m.adc[0] = m.adc[2] = 250
    p = m.rf_profile
    z = dis(a)
    loc = (
        m.u.reg_read(UC_MIPS_REG_GP)
        + int(z[p["read"] + 4 * p["mult"]].split(", ")[1].split("(")[0], 0)
    ) & 65535
    q = SimpleNamespace(khz=7148, forward=True, drive=True)
    q.update = lambda rig: rig.board.inject(q)
    r.plant = q
    board = r.board
    board.counter = True

    def clock(c):
        return " ".join(f"{pc:x}/{addr:x}={v:x}" for pc, addr, v in c.clock_writes)

    from unicorn import UC_HOOK_CODE

    samples = []
    read_pc = 0x9D000000 + p["read"]

    def latch(*args):
        samples.append(m.c.get(0x1F800C10))

    m.u.hook_add(UC_HOOK_CODE, latch, begin=read_pc, end=read_pc)
    out = []
    for mode, f in [
        ("effective", 7148),
        ("drawing", 7148),
        ("effective", 14200),
        ("direct", 7148),
        ("effective", 0),
    ]:
        from meter import Divider

        d = board.divider = Divider()
        board.gated = mode != "direct"
        if mode == "drawing":
            d.divide = 4
        q.forward = bool(f)
        q.khz = f
        samples.clear()
        r.advance(r.time + 100)
        if f:
            assert samples

        out.append(
            dict(
                file=n,
                cpu1_osc=clock(m),
                cpu2_osc=clock(r.p),
                pb1=72000000 >> (m.c.get(0x1F80F000) >> 19 & 3),
                pb2=72000000 >> (r.p.c.get(0x1F80F000) >> 19 & 3),
                mode=mode,
                kHz=f,
                T4CON=hex(m.c.get(0x1F800C00)),
                RD0_ms=d.windows[-1][1] if d.windows else "",
                last_closed=board.count,
                count=samples[-1] if f else 0,
                reads=len(samples),
                mult=p["mult"],
                result=m.c.get(loc),
                lcd=m.screen()[-1].strip(),
                U1BRG=m.c.get(0x1F806040),
                U1MODE=hex(m.c.get(0x1F806000)),
            )
        )
    return out


if __name__ == "__main__":
    jobs = [(n, group(p, 0), group(p, 1)) for i, n, p in images(sys.argv[1])]
    with ProcessPoolExecutor(6) as pool, open(
        "rf-trials.csv", "w", newline="", encoding="utf8"
    ) as f:
        for j, rows in enumerate(pool.map(run, jobs)):
            if not j:
                w = csv.DictWriter(f, rows[0])
                w.writeheader()
            w.writerows(rows)
            f.flush()
            print(j, [x["result"] for x in rows], flush=True)
