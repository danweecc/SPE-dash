"""Offline regression checks for measurement limits, cancellation and fallback."""
import ctypes as ct
import sys
from detector import Detector
from timed_search import Point, Observe, Sums, library

def check(lib):
    start = Point(10,60,1,0)

    def exercise(ms,limit,source):
        calls = []
        def observe(l,c,s,w,ptr):
            calls.append((l,c,s,w))
            block = source(len(calls),w)
            if block is None:
                return 1
            f,r1,r2 = block
            half = (w-15)//2
            ptr[0] = Sums(f*half,r1*half,f*(w-15-half),r2*(w-15-half))
            return 0
        winner = Point(-1,-1,-1,-1)
        n=lib.refine(ct.byref(start),Observe(observe),ms,limit,ct.byref(winner))
        assert sum(x[3] for x in calls)<=limit
        if n>0:
            assert n==len(calls) and (winner.l,winner.c,winner.side)==calls[-1][:3]
        else:
            assert winner.l==-1
        return n, calls

    for ms in [0,47,75,100,150,250]:
        w = ms or 75
        for cap in (2,3,4,6,9,17,35,66):
            assert exercise(ms,w*cap,lambda *_:(158,4,7))[0]>=2
        assert exercise(ms,w*2,lambda *_:(0,0,0))[0]==-1
        assert exercise(ms,w*5,lambda i,_:None if i==2 else (158,9,9))[0]==-1
        assert exercise(ms,w*3,lambda *_:(158,158,158))[0]==-1
        assert exercise(ms,w*3,lambda *_:(158,1,1))[0]==2
        n,calls=exercise(ms,w*4,lambda i,_:(158,2,2) if i==2 else (158,10,10))
        assert n==4 and calls[-1]==calls[0] and calls[1]==calls[2]
    d=Detector(5,sigma=0,ripple=0)
    assert d.sample(10,.25,15)==(158,40)
    assert d.sample(0,0,15)==(0,0)
    print("PASS window limits, RF loss, abort, confirmation, fallback and settled counts")

if __name__=="__main__":
    check(library(sys.argv[1]))
