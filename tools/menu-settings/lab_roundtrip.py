"""Full Menu Lab round trips. Operate only on throwaway virtual boards."""

import json, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from lab import LabDevice, E
from engine import Engine


def trial(i):
    row = dict(id=i)
    with tempfile.TemporaryDirectory() as d:
        try:
            lib = json.loads(Path(f"lib/{i}.json").read_text(encoding="utf8"))
            dev = LabDevice(i, Path(d) / "nv.json")
            e = Engine(dev, lib, log=lambda *args: None)
            writes = []
            restart = dev.after_store

            def collect():
                writes.extend(v for h in dev.nv.history for v in h["writes"])
                dev.nv.mark()

            def after():
                collect()
                return restart()

            dev.after_store = after

            def record(tag):
                collect()
                row[tag] = [len(writes), sum(x["old"] != x["new"] for x in writes)]
                writes.clear()

            snap = e.read_all()
            record("read")
            main = snap["scopes"][snap["active"]]["MAIN"]
            key = next(k for k in main if "BEEP" in k.upper())
            orig = main[key]
            e.apply({("MAIN", key): "On" if orig == "Off" else "Off"})
            record("change")
            assert e.read()["pages"]["MAIN"][key] != orig
            record("verify_change")
            e.restore_all(snap)
            record("restore")
            end = e.read_all()
            record("verify")
            row["match"] = all(snap[k] == end[k] for k in ("scopes", "cat", "active"))
        except Exception as ex:
            row["error"] = repr(ex)[:140]
    print(row, flush=True)
    return row


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(trial, range(len(E.builds))))
    Path("lab-roundtrip.json").write_text(json.dumps(rows, indent=1) + "\n", newline="\n")
    assert all(row.get("match") for row in rows)
