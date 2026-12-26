"""Virtual reboot controls with retained EEPROM for 2017 PK1."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lab import Rig
from service import spans


def run(job):
    path, name, sequence = job
    r = Rig(path)
    m = r.m
    m.ee[0x48:0x4C] = bytes(4)
    m.ee[0xAD] = 1 if name in ("clear", "log", "factory") else 255
    m.ee[0x8100:0x812C] = bytes([0x21, 3]) * 22
    m.ee[0x80DA] = 251
    m.ee[0x80DC] = 2
    r.advance(1950)

    def capture():
        return {
            "marker": m.ee[0xAD],
            "rx": m.i2c.decode()["ant_mask"],
            "lcd": "|".join(s.strip(" ~") for s in m.screen()),
            "writes": len(m.changes),
            "addresses": spans(int(x[1], 16) for x in m.changes),
        }

    result = [capture()]
    for key in sequence:
        m.changes.clear()
        if type(key) == tuple:
            r.press_contacts(key, 1900 if 10 in key else 1200)
            duration = 6650 if name == "factory" else 2800
        else:
            r.press(key)
            duration = 530
        r.advance(r.time + duration)
        result.append(capture())
    r = Rig(path, bytes(m.ee))
    m = r.m
    r.advance(1950)
    result.append(capture())
    print(name, [(x["marker"], x["rx"], x["writes"]) for x in result[-2:]], flush=True)
    return name, result


if __name__ == "__main__":
    log = [17] + [16] * 7 + [17]
    cases = {
        "log": log + [(10, 4)],
        "clear": log + [(9, 13)],
        "factory": [(10, 1)],
        "rx": [4],
        "volts": [13, 12, (12, 8)],
        "main": [13, (12, 8)],
    }
    with ProcessPoolExecutor(4) as pool:
        rows = dict(
            pool.map(run, [(Path(sys.argv[1]), k, v) for k, v in cases.items()])
        )
    Path("early2k-restarts.json").write_text(json.dumps(rows, indent=1))
