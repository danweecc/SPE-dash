"""Matched original firmware reference cases for the C guest comparison."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from detector import PROFILES, Detector
from multiband_atu import BANDS, select_band
from paired_atu import Checkpoint, Sweep, fixture, job_for, run
from rf_network import Network


def inputs(sweep):
    with Path(__file__).with_name("search-comparison.csv").open() as src:
        for row in csv.DictReader(src):
            if row["policy"] == "tested" and row["side0"] == "source":
                f = int(row["kHz"])
                z = sweep.impedance(f)
                for profile in ("quiet", "nominal"):
                    yield f, z, profile


class MatchedDetector(Detector):
    """Clock the same deterministic disturbance every half ms from first RF."""

    elapsed = 0
    pair = (0, 0)
    active = False

    def sample(self, watts, gamma, dt_ms):
        if not self.active and not watts:
            return self.pair
        self.active = True
        self.elapsed += dt_ms
        while self.elapsed >= 0.5:
            self.pair = super().sample(watts, gamma, 0.5)
            self.elapsed -= 0.5
        return self.pair


def configure(q, profile):
    q.detector = MatchedDetector(701, *PROFILES[profile])
    if profile == "nominal":
        q.network = Network()


def original(args):
    job, f, z, profile = args
    r = fixture(job, cat=True, tuner=True)
    select_band(r, next(i for i, (_, lo, hi) in enumerate(BANDS) if lo <= f <= hi), f)
    configure(r.plant, profile)
    return dict(profile=profile, **run(Checkpoint(r), f, z, 120000))


if __name__ == "__main__":
    job = job_for(Path(sys.argv[1]))
    assert job[0] == 7
    with ProcessPoolExecutor(7) as pool, open(sys.argv[3], "x", newline="") as out:
        writer = None
        for r in pool.map(original, [(job, *x) for x in inputs(Sweep(sys.argv[2]))]):
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=r, lineterminator="\n")
                writer.writeheader()
            writer.writerow(r)
            out.flush()
            print(r["kHz"], r["profile"], r["stop_ms"], flush=True)
