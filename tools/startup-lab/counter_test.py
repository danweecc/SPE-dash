"""Direct signal applied to the main T4CK fixture, without CAT."""

from lab import Rig
from fw import dis
from flash import halves, parse
from pathlib import Path
import sys, csv
from concurrent.futures import ProcessPoolExecutor
from unicorn.mips_const import UC_MIPS_REG_GP


def trial(args):
    name, images = args
    r = Rig(images)
    m, p = r.m, r.p
    z = dis(images[0])
    read = next(k for k, x in z.items() if x.startswith("lw ") and "0xc10(" in x)
    shift = z[read + 4].startswith("sll ")
    off = int(z[read + (8 if shift else 4)].split(", ")[1].split("(")[0], 0)
    m.ee[0x80D9] = 0  # nominal gate for historical comparison
    r.advance(1900)
    r.press(13)
    r.advance(2320)
    r.setptt(1)
    r.advance(2480)
    loc = (m.u.reg_read(UC_MIPS_REG_GP) + off) & 65535
    m.mirror_gate = True
    m.adc[0] = m.adc[2] = 250
    d = r.board.divider
    row = dict(file=name, read=hex(read), ram=hex(loc), mult=2 if shift else 1)
    for v in (4, 8):
        d.divide = v
        for _ in range(390):
            d.step(r, 7148)
            r.step()
        row["gate" + str(v)] = d.windows[-1][1] if d.windows else None
        row["count" + str(v)] = d.last
        row["result" + str(v)] = m.c.get(loc)
        row["lcd" + str(v)] = m.screen()[-1]
    row.update(
        ic1=m.irqs[5],
        adc_main=str(sorted(m.adcounts)),
        adc_peer=str(sorted(p.adcounts)),
        buzzer=len(r.buzzer.history),
    )
    return row


def safe(a):
    try:
        return trial(a)
    except Exception as e:
        raise RuntimeError(str(a[0]) + str(e)) from None


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import firmware, builds

    order = [7, 24, 5, 0, 2] + [i for i in range(25) if i not in (7, 24, 5, 0, 2)]
    with ProcessPoolExecutor(5) as pool, open("counter.csv", "w", newline="") as f:
        for j, x in enumerate(
            pool.map(
                safe,
                [
                    (builds[i]["file"], halves(parse(firmware(builds[i]))))
                    for i in order
                ],
            )
        ):
            if not j:
                w = csv.DictWriter(f, x.keys())
                w.writeheader()
            w.writerow(x)
            f.flush()
