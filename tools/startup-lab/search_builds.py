"""Replay a measured load with both processors and fingerprint each ordered command path."""
import csv
import hashlib
import sys
from concurrent.futures import ProcessPoolExecutor
from multiband_atu import trial
from rx28 import jobs

Z = 82.81447774522718+27.41153343677735j


def replay(job):
    path = []
    levels = set()

    def capture(r, ms, state, bus):
        if not r.plant.forward:
            return
        if not path or bus != path[-1]:
            path.append(bus)
        elif r.plant.lc[:2] == bus[:2] and state in range(1,9):
            levels.add((r.plant.lc[2], *bus[2:]))

    row, = trial((job,4,14050,Z,120000), ("source",), capture)
    assert len(path) == row["transitions"]+1 and row["exit_state"] == 9
    row["levels_side_in_out"] = " ".join("".join(map(str,v)) for v in sorted(levels))
    row["ordered_path"] = hashlib.sha256(str(path).encode()).hexdigest()
    return row


if __name__ == "__main__":
    cases=list(jobs())
    if len(sys.argv)==7:
        from paired_atu import job_for
        from pathlib import Path
        cases.append(job_for(Path(sys.argv[6])))
    with ProcessPoolExecutor(7) as pool, open(sys.argv[5],"x",newline="") as out:
        writer = None
        for row in pool.map(replay,cases):
            if writer is None:
                writer = csv.DictWriter(out,fieldnames=row,lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            print(row["package"],row["stop_ms"],flush=True)
            out.flush()
