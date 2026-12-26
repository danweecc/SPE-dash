"""Check latent actions after releasing a chord before the first dispatch."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import Path, group, images
from lab import Rig, picture


def trial(job):
    i, n, a, b, out = job
    r = Rig((a, b))
    m = r.m
    r.press_contacts([8, 12], 1150)
    r.advance(1200)
    m.changes.clear()
    r.advance(1950)
    first = m.screen()
    if i == 5:
        r.press(13)
    else:
        r.setptt(1)
    r.advance(2400)
    (out / f"{i:02}-gate.ppm").write_bytes(picture(m))
    assert "Standby" in first[4] and not m.changes
    assert ("XCTR_MUL" in m.screen()[4]) == (i == 7)
    assert ("POWER_IN SETUP" in m.screen()[4]) == (i == 5)
    print(i, n, first[4], m.screen(), m.changes, flush=True)
    (out / f"{i:02}-gate.json").write_text(
        json.dumps(
            {"file": n, "first": first, "screen": m.screen(), "writes": m.changes}
        )
    )


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(2) as pool:
        list(
            pool.map(
                trial,
                [
                    (i, n, group(p, 0), group(p, 1), out)
                    for i, n, p in images(sys.argv[1])
                    if i in (7, 5, 24)
                ],
            )
        )
