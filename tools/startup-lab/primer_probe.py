"""Observe only the startup of the identified single-CPU service package."""

from pathlib import Path
import sys
from unittest.mock import patch
from flash import digest, catalog, require
from lab import Rig
from hardware_cycles import write

SHA = "6fd2bb0f1780d503bc46132a04974784053c9eea8b5c3827601f394aaef162fb"


def observe(data, peer, ee, linked=True):
    require(digest(data) == SHA, "different service package")
    pages = [data[k : k + 4101] for k in range(5, len(data) - 5, 4101)]
    require([x[0] for x in pages] == list(range(28)), "unexpected service records")
    main = b"".join(x[1:4097] for x in pages)
    require(
        all(sum(x[1:4097]) == int.from_bytes(x[-4:], "little") for x in pages)
        and sum(main) == int.from_bytes(data[-4:], "little"),
        "checksum",
    )
    spec = dict(sha=digest(main), irq=0x1648C, lat=[0x6700], entry=0x13280, end=0x16660)
    # No RF plant and no inferred RAM layout. Keep the production catalog unchanged.
    with (
        patch(
            "continuous.catalog",
            return_value=catalog() + [dict(images=[spec, {}], name="primer")],
        ),
        patch("rf_layout.layout", return_value={}),
    ):
        r = Rig((main, peer), ee)
    r.link = linked
    screens = []
    for t in (1000, 2500, 6000, 10500):
        r.advance(t)
        screens.append(" / ".join(x.strip(" ~") for x in r.m.screen() if x.strip(" ~")))
    return r, screens


def trial(task):
    data, j, ee, label, linked, out = task
    r, s = observe(data, j[3], ee, linked)
    if j[0] == 20 and label == "initialized" and linked:
        from lab import picture
        from PIL import Image
        from io import BytesIO

        Image.open(BytesIO(picture(r.m))).resize(
            (720, 192), Image.Resampling.NEAREST
        ).save(out / "primer-lcd.png")
    return dict(
        peer=j[1],
        fixture=label,
        link=linked,
        spi=r.n,
        at2500=s[1],
        at6000=s[2],
        at10500=s[3],
        writes=len(r.m.changes),
        changes=" ".join(f"{k}:{a:02x}>{b:02x}" for _, k, a, b in r.m.changes),
        net=sum(a != b for a, b in zip(r.m.ee, ee)),
    )


if __name__ == "__main__":
    from migration29 import populate, all_jobs, ProcessPoolExecutor

    J = all_jobs()
    data = Path(sys.argv[7]).read_bytes()
    out = Path(sys.argv[6])
    init = populate("1.5K", J[20], 15)
    tasks = [(data, j, init, "initialized", True, out) for j in J]
    tasks.extend(
        (data, J[20], e, label, linked, out)
        for e, label in [(bytes([255]) * 262144, "erased"), (init, "initialized")]
        for linked in [True, False]
        if not linked or label == "erased"
    )
    with ProcessPoolExecutor(6) as pool:
        write(out / "primer.csv", list(pool.map(trial, tasks)))
