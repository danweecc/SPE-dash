"""Independent checks of all 17 scan codes. No emulated radio connected."""

from lab import Rig, KEYS
from concurrent.futures import ProcessPoolExecutor
import json, sys


def test(args):
    path, seq = args
    r = Rig(path)
    r.advance(1900)
    result = []
    for k in seq:
        before = r.m.events.copy()
        try:
            r.press(k)
            r.advance(r.time + (1450 if k == 10 else 310))
            events = r.m.events - before
            result.append(
                (k, KEYS[k - 1], str(events), any(a == hex(256 + k) for a, b in events))
            )
        except Exception as ex:
            result.append((k, KEYS[k - 1], str(ex) + hex(r.m.last), False))
            break
    return result


if __name__ == "__main__":
    groups = [[1, 2, 3, 4, 11, 13], [5, 6, 7, 8, 9], [14, 12, 17, 15, 16], [10]]
    with ProcessPoolExecutor(4) as pool:
        rows = sum(pool.map(test, [(sys.argv[1], g) for g in groups]), [])
    print(ascii(rows))
    open("matrix-results.json", "w").write(json.dumps(rows, indent=2))
    assert len(rows) == 17 and all(x[-1] for x in rows)
