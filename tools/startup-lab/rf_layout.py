"""CPU1 RF state locations keyed by exact application digest."""
import json
from pathlib import Path

_layouts = json.loads(Path(__file__).with_name("rf-layouts.json").read_text())


def layout(sha):
    return _layouts[sha].copy()


# Minimal test doubles without a firmware image use the original V3 fixture.
reference = layout("8fea4595fe7f5b632ed0fab131da3df68a043f7c105ce341b2236abc99ced662")


def route(m, cfg):
    read = m.c.get
    inp = read(cfg["input"]) & 1
    group = inp if cfg["bank"] is None else read(cfg["bank"]) & 1
    band = read(cfg["band"] + cfg["stride"] * inp) & 255
    ant = 0
    if band < cfg["bands"]:
        word = read(cfg["table"] + 2 * (cfg["bands"] * group + band)) & 65535
        # The 2K assignment includes a third antenna nibble.
        slot = (word >> 12) & 3
        if slot < (3 if cfg["bank"] is None else 2):
            ant = (word >> (4 * slot)) & 7
    return inp, group, ant
