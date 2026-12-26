"""Retune previously measured TR0003 loads from controlled virtual EEPROM seeds."""
import csv
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiband_atu import BANDS, select_band
from paired_atu import Checkpoint, fixture, job_for, run, Sweep


def check(args):
    job, f, z, address, label, seed, power = args
    r = fixture(job, cat=True, tuner=True)
    l,c,s = seed
    r.m.ee[address:address+3] = bytes([l,c&255,(c>>8)|(s<<6)])
    select_band(r,next(i for i,(_,a,b) in enumerate(BANDS) if a<=f<=b),f)
    assert r.plant.lc == seed, (f,seed,r.plant.lc)
    first = []
    def record(r, ms, state, bus):
        if state in range(1,8) and not first:
            first.append((ms,*bus))
    row = run(Checkpoint(r),f,z,120000,power=power,trace=record)
    return dict(seed=label,start_L=l,start_C=c,start_side=s,first_active=str(first),**row)


if __name__ == "__main__":
    job = job_for(Path(sys.argv[1]))
    assert job[0]==7
    sweep = Sweep(sys.argv[2])
    tasks = []
    for filename in ("tr0003-14050.csv","tr0003-bands.csv"):
        with open(filename) as stream:
            for row in csv.DictReader(stream):
                if row["side0"]!="source" or row["exit_state"]!="9":
                    continue
                f = int(row["kHz"])
                base = (job,f,sweep.impedance(f),int(row["changed_offsets"].split()[0],16))
                tasks.append((*base,"SPE",tuple(int(row[k]) for k in ("L","C","side")),10))
                if f==14050:
                    tasks.extend([(*base,"C",(10,60,1),10),(*base,"other side",(0,8,1),10)])
                    tasks.extend((*base,"drive",(0,8,0),w) for w in (5,15,20))
    with open(sys.argv[3],"x",newline="") as stream, ProcessPoolExecutor(7) as pool:
        writer = None
        for row in pool.map(check,tasks):
            if writer is None:
                writer = csv.DictWriter(stream,fieldnames=row.keys(),lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            stream.flush()
            print(row["kHz"],row["seed"],row["stop_ms"],flush=True)
