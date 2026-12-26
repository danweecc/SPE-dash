"""Offline upper bound on extra fine search. No hardware or firmware writes."""
import csv
import ctypes as ct
import sys
from pathlib import Path
import numpy as np
from compare_search import Point, Probe
from plant import network, counts, swr
from sweep import Sweep


def evaluate(tune, sweep, row):
    f = int(row["kHz"])
    flip = row["side0"]=="load"
    z = sweep.impedance(f)
    path = {}
    def model(p):
        l,c,s = p
        return network(f,z,l,c,bool(s)^flip)
    def probe(l,c,s):
        p = l,c,s
        path[p] = counts(model(p),10)[1]
        return path[p]
    result = Point()
    n = tune(f,Probe(probe),ct.byref(result))
    base = result.l,result.c,result.side
    assert n == len(path) == int(row["probes"])
    assert base == tuple(int(row[k]) for k in ("L","C","side"))
    assert round(swr(model(base)),4)==float(row["model_swr"])
    # Exploratory confirmation pass on less satisfactory results only.
    # Unlike the square scan, include unequal L and C steps.
    candidate = base
    extra_diag = 0
    if result.score > 4:
        for dl in (1,-1):
            for dc in (8,-8,6,-6):
                p = base[0]+dl,base[1]+dc,base[2]
                if not (0<=p[0]<128 and 0<=p[1]<1024) or p in path:
                    continue
                extra_diag += 1
                if counts(model(p),10)[1] < counts(model(candidate),10)[1]:
                    candidate = p
    best = base
    extra = 0
    report = dict(kHz=f,side0=row["side0"],original_swr=row["model_swr"],probes=n,score=result.score)
    # Fixed neighborhood around original winner, no repeats. Strict detector improvement.
    for radius in (1,2,3,4):
        for dl in range(-radius,radius+1):
            for dc in range(-radius,radius+1):
                p = base[0]+dl,base[1]+dc,base[2]
                if not (0<=p[0]<128 and 0<=p[1]<1024) or p in path:
                    continue
                extra += 1
                if probe(*p) < path[best]:
                    best = p
        report[f"extra_{radius}"] = extra
        report[f"swr_{radius}"] = round(swr(model(best)),5)
    report.update(final_score=path[best],fine_swr=round(swr(model(best)),4))
    report.update(diag_probes=extra_diag,diag_swr=round(swr(model(candidate)),5),
                  diag_L=candidate[0],diag_C=candidate[1])
    # Offline oracle only. Compute all nominal networks independently of ADC.
    w = 2*np.pi*1000*f
    xl = 1j*w*np.arange(128)[:,None]*0.05e-6
    yc = 1j*w*1e-12*sum(x*((np.arange(1024)>>i)&1) for i,x in
                       enumerate([2.5,5,10,20,40,80,164,328,660,1320]))
    def optimum(a):
        g = np.abs((a-50)/(a+50))
        l,c = np.unravel_index(g.argmin(),g.shape)
        return (1+g[l,c])/(1-g[l,c]),int(l),int(c)
    oracle,l,c,s = min((*optimum(a),i^int(flip)) for i,a in
                       enumerate((1/(1/(z+xl)+yc),xl+1/(1/z+yc))))
    assert abs(oracle-swr(model((l,c,s))))<1e-9 and oracle<=swr(model(best))+1e-9
    return dict(report,ideal_swr=round(float(oracle),5),ideal_L=l,ideal_C=c,ideal_side=s,
                ideal_score=counts(model((l,c,s)),10)[1])


if __name__=="__main__":
    tune = ct.CDLL(str(Path(sys.argv[1]).resolve())).tune
    tune.argtypes = [ct.c_int,Probe,ct.POINTER(Point)]
    tune.restype = ct.c_int
    sweep = Sweep(sys.argv[2])
    with open("search-comparison.csv") as stream:
        rows = [evaluate(tune,sweep,r) for r in csv.DictReader(stream) if r["policy"]=="tested"]
    assert len(rows)==36
    with open(sys.argv[3],"x",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
