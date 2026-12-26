"""Recall C winners through the original application's virtual tuning memory."""
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from multiband_atu import select_band, BANDS
from paired_atu import job_for, Sweep, fixture, swr


def check(args):
    job, sweep, row, address = args
    f = int(row['kHz'])
    band = next(i for i, (_,low,high) in enumerate(BANDS) if low<=f<=high)
    l,c,s = (int(row[k]) for k in ('L','C','side'))
    r = fixture(job, cat=True, tuner=True)
    r.m.ee[address:address+3] = bytes([l,c&255,(c>>8)|(s<<6)])
    select_band(r,band,f)
    q = r.plant
    q.flip = row["side0"]=="load"
    q.loads.profiles[1] = sweep
    q.loads.last = None
    r.setptt(1)
    r.advance(r.time+450)
    d = r.m.i2c.decode()
    actual = (d["L"],d["C"],d["C_IN"],d["C_OUT"])
    assert q.forward and q.lc==(l,c,s) and actual==(l,c,s,1-s), (f,q.lc,actual,l,c,s)
    assert round(swr(q.z),4)==float(row["model_swr"]), (f,q.z)
    return f


if __name__ == "__main__":
    job = job_for(Path(sys.argv[1]))
    assert job[0]==7
    sweep = Sweep(sys.argv[2])
    addresses = {}
    for name in ("tr0003-bands.csv","tr0003-14050.csv"):
        with open(name) as stream:
            for x in csv.DictReader(stream):
                if x["exit_state"]=="9":
                    addresses[x["kHz"]] = int(x["changed_offsets"].split()[0],16)
    with open(sys.argv[3]) as stream:
        tasks = [(job,sweep,x,addresses[x["kHz"]]) for x in csv.DictReader(stream) if x["policy"]=="tested"]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(check,tasks))
    assert len(results)==36
    print("Verified 36 virtual recalls")
