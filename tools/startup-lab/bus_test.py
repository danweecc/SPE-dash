from lab import Rig
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from flash import halves, parse
import sys, csv, json


def test(args):
    name, images = args
    r = Rig(images)
    m, p = r.m, r.p
    rows = []
    for key in (0, 4, 3, 5, 7, 1, 13):
        if key:
            r.press(key)
        try:
            r.advance(r.time + (370 if key else 1900))
            fault = ""
        except Exception as ex:
            fault = f"{ex} {m.last:x} {p.last:x}"
        rows.append(
            dict(
                file=name,
                error=fault,
                key=key,
                clock=r.time,
                main=" ".join(hex(a) for a in m.i2c.chips),
                peer=" ".join(hex(a) for a in p.i2c.chips),
                **m.i2c.decode(),
                aux=hex(p.i2c.word(33)),
                main_frames=m.i2c.count,
                peer_frames=p.i2c.count,
                lcd=m.screen()[-1],
                working=list(m.u.mem_read(0x7B0, 9)),
            )
        )
        if fault:
            break
    return rows, {n: list(c.i2c.frames) for n, c in [("M", m), ("P", p)]}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import firmware, builds

    order = [7, 24, 5, 2, 6] + [i for i in range(25) if i not in (2, 5, 6, 7, 24)]
    with ProcessPoolExecutor(5) as pool, open(
        "expander-check.csv", "w", newline=""
    ) as f:
        for j, (rows, frames) in enumerate(
            pool.map(
                test,
                [
                    (builds[i]["file"], halves(parse(firmware(builds[i]))))
                    for i in order
                ],
            )
        ):
            if not j:
                w = csv.DictWriter(f, rows[0].keys())
                w.writeheader()
            w.writerows(rows)
            f.flush()
            if j < 5:
                Path(f"frames-{order[j]}.json").write_text(
                    json.dumps(
                        {
                            n: ls[:24] + ls[-8:] if len(ls) > 32 else ls
                            for n, ls in frames.items()
                        },
                        indent=1,
                    )
                )
            print(rows[0], flush=True)
