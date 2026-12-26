"""Original June firmware, with optional stateful noise applied to AN0 and AN1."""
import csv
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ProcessPoolExecutor

from multiband_atu import select_band, BANDS
from paired_atu import Checkpoint, fixture, job_for, run, Sweep
from timed_search import PROFILES
from detector import Detector
import rig_state


def check(args):
    job, f, z, name, seed = args
    r = fixture(job,cat=True,tuner=True)
    select_band(r,next(i for i,(_,lo,hi) in enumerate(BANDS) if lo<=f<=hi),f)
    r.plant.detector = Detector(seed,*PROFILES[name])
    if f==7148:
        with TemporaryDirectory() as td:
            path=Path(td)/"detector.sperig"
            rig_state.save(r,path)
            other,_=rig_state.load(r.images,path)
            for x in (r,other):
                x.advance(x.time+10)
            assert vars(r.plant.detector)==vars(other.plant.detector)
            r = fixture(job,cat=True,tuner=True)
            select_band(r,2,f)
            r.plant.detector = Detector(seed,*PROFILES[name])
    return dict(profile=name,seed=seed,**run(Checkpoint(r),f,z,120000))


if __name__=="__main__":
    job=job_for(Path(sys.argv[1]))
    assert job[0]==7
    sweep=Sweep(sys.argv[2])
    with ProcessPoolExecutor(6) as pool,open(sys.argv[3],"x",newline="") as stream:
        w=None
        tasks = [(job,f,sweep.impedance(f),name,701)
                 for f in (14050,7148,24896) for name in PROFILES]
        tasks.extend((job,14050,sweep.impedance(14050),"nominal",k) for k in range(702,713))
        for row in pool.map(check,tasks):
            if not w:
                w=csv.DictWriter(stream,fieldnames=row,lineterminator="\n")
                w.writeheader()
            print(row["kHz"],row["profile"],row["stop_ms"],row["exit_state"],flush=True)
            w.writerow(row)
            stream.flush()
