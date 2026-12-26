"""Simulator-only comparison of 47 ms coarse search and timed fine passes."""
import cmath
import copy
import csv
import ctypes as ct
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from compare_search import Point, Probe
from detector import Detector, PROFILES
from plant import gamma, network, swr
from sweep import Sweep


class Sums(ct.Structure):
    _fields_ = [(name,ct.c_int) for name in ("f1","r1","f2","r2")]


Observe = ct.CFUNCTYPE(ct.c_int,ct.c_int,ct.c_int,ct.c_int,ct.c_int,ct.POINTER(Sums))
WINDOWS = (47,75,100,150,250,0)


def library(path):
    lib = ct.CDLL(str(Path(path).resolve()))
    lib.tune.argtypes = [ct.c_int,Probe,ct.POINTER(Point)]
    lib.refine.argtypes = [ct.POINTER(Point),Observe,ct.c_int,ct.c_int,ct.POINTER(Point)]
    return lib


class Bench:
    def __init__(self,f,z,flip,profile,seed):
        self.f,self.z,self.flip = f,z,flip
        self.det = Detector(seed,*PROFILES[profile])
        self.last = (0,0,1)
        self.rho = gamma(z)
        self.bits = self.moves = 0

    def load(self,p):
        l,c,s = p
        return network(self.f,self.z,l,c,bool(s)^self.flip)

    def window(self,p,ms):
        target = gamma(self.load(p))
        moving = self.last!=p
        if moving:
            self.bits += sum((a^b).bit_count() for a,b in zip(self.last,p)) + (p[2]!=self.last[2])
            self.moves += 1
        # Hold the old settled load for 5 ms of the 15 ms blanking interval.
        for i in range(15):
            self.det.sample(10,self.rho if moving and i<5 else target,1)
        self.last,self.rho = p,target
        sums = []
        n = ms-15
        for count in (n//2,n-n//2):
            f=r=0
            for _ in range(count):
                a,b = self.det.sample(10,target,1)
                f+=a
                r+=b
            sums.extend((f,r))
        return sums

    def coarse(self,l,c,s):
        a,b,d,e = self.window((l,c,s),47)
        return round((b+e)/32) if a+d>=26*32 else -1

    def observe(self,l,c,s,ms,ptr):
        ptr[0] = Sums(*self.window((l,c,s),ms))
        return 0


def trial(task):
    path,kind,seed,f,z,flip,profile = task
    lib = library(path)
    b = Bench(f,z,flip,profile,seed)
    start = Point()
    probes = lib.tune(f,Probe(b.coarse),ct.byref(start))
    base = start.l,start.c,start.side
    assert probes>0
    if b.last!=base:
        b.window(base,47)
        probes+=1
    original = swr(b.load(base))
    rows = []
    for ms in WINDOWS:
        x = copy.deepcopy(b)
        out = Point()
        n = lib.refine(ct.byref(start),Observe(x.observe),ms,5000,ct.byref(out))
        elapsed = n*(ms or 75)
        assert n>0 and elapsed<=5000 and x.last==(out.l,out.c,out.side)
        final = swr(x.load(x.last))
        rows.append(dict(group=kind,seed=seed,kHz=f,flip=int(flip),profile=profile,
                         window=ms or 'adaptive',base_ms=47*probes,extra_ms=elapsed,moves=x.moves-b.moves,
                         bits=x.bits-b.bits,base_swr=round(original,6),final_swr=round(final,6),
                         l=out.l,c=out.c,side=out.side))
    return rows


def cases(path,sweep):
    rng = random.Random(20260608)
    freqs = (1850,3700,7100,10120,14150,18120,21200,24940,28500)
    synthetic = []
    for i in range(512):
        # Uniform area in a reflection disk with bare SWR below 3.5.
        g = cmath.rect(.55*rng.random()**.5,6.283185307179586*rng.random())
        synthetic.append((i,freqs[i%len(freqs)],50*(1+g)/(1-g),bool(i%2)))
    with open("search-comparison.csv") as stream:
        measured = [(int(r["kHz"]),r["side0"]=="load") for r in csv.DictReader(stream)
                    if r["policy"]=="tested"]
    for profile in PROFILES:
        for i,f,z,flip in synthetic:
            yield path,"synthetic",i,f,z,flip,profile
        for repeat in range(1 if profile=="quiet" else 8):
            for i,(f,flip) in enumerate(measured):
                yield path,"TR0003",512+36*repeat+i,f,sweep.impedance(f),flip,profile


if __name__=="__main__":
    with ProcessPoolExecutor(7) as pool, open(sys.argv[3],"x",newline="") as stream:
        writer = None
        for group in pool.map(trial,cases(sys.argv[1],Sweep(sys.argv[2])),chunksize=8):
            if writer is None:
                writer = csv.DictWriter(stream,fieldnames=group[0],lineterminator="\n")
                writer.writeheader()
            writer.writerows(group)
