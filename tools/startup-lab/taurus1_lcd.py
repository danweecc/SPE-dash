"""Additional paired PK5 trials and LCD framebuffer captures."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path

from PIL import Image

from lab import KEYS, picture
from service import spans
from taurus1_keys import menu, rig


def run(job):
    data, name, keys = job
    r = rig(data, 100)
    m = r.m
    m.ee[0x48:0x4C] = bytes(4)
    if name == "editor":
        m.ee[177] = 1
    steps = []
    for idx, k in enumerate([0, *keys]):
        m.changes.clear()
        if not k:
            t = 1950
            label = "boot"
        elif k == "restart":
            ee = bytes(m.ee)
            r = rig(data, 100)
            m = r.m
            m.ee[:] = ee
            t = 1950
            label = k
        elif type(k) == tuple:
            r.press_contacts(k, 255 if 11 in k else 1220)
            t = 440 if 11 in k else 1490
            label = " + ".join(KEYS[j - 1] for j in k)
        else:
            r.press(k)
            t = 1550 if k == 12 else 620
            label = KEYS[k - 1]
        r.advance(r.time + t)
        tag = f"{name}-{idx}"
        if tag in (
            "accept-0",
            "accept-2",
            "accept-7",
            "editor-2",
            "editor-5",
            "log-13",
            "log-15",
            "log-17",
            "manual-7",
        ):
            with Image.open(BytesIO(picture(m))) as image:
                image.save("taurus1-" + tag + ".png")
        steps.append(
            {
                "key": label,
                "lcd": "|".join(t.strip(" ~") for t in m.screen()),
                "marker": m.ee[177],
                "writes": spans(int(x[1], 16) for x in m.changes),
            }
        )
    return name, steps


if __name__ == "__main__":
    data = Path(sys.argv[1]).read_bytes()
    cases = {
        "accept": [13, (12, 8), 16, 17, 16, 17, "restart"],
        "editor": [13, (12, 8), 6, 16, 12, 6, 16],
        "log": [(11, 7)] + menu(8) + [(12, 6), 12, 12, 14, 14, 13],
        "manual": menu(3) + [(12, 8), 16],
    }
    with ProcessPoolExecutor(3) as pool:
        results = dict(pool.map(run, [(data, n, k) for n, k in cases.items()]))
    Path("taurus1-lcd.json").write_text(json.dumps(results, indent=1))
