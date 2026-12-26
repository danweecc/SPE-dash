"""Compare search policies on stationary measured loads, using SPE admission decisions."""
import csv
import ctypes as ct
import sys
from pathlib import Path

from plant import network, counts, swr
from sweep import Sweep


class Point(ct.Structure):
    _fields_ = [(name, ct.c_int) for name in ("l","c","side","score")]


Probe = ct.CFUNCTYPE(ct.c_int, ct.c_int, ct.c_int, ct.c_int)


def compare(tune, sweep):
    def rows(name):
        with Path(__file__).with_name(name).open() as stream:
            return list(csv.DictReader(stream))

    extended = {x["side0"]: x for x in rows("tr0003-14050.csv")}
    for row in rows("tr0003-bands.csv"):
        f, side = int(row["kHz"]), row["side0"]
        if row["outcome"] == "limit":
            assert f == 14050
            row = extended[side]
        z = sweep.impedance(f)
        assert (round(z.real,4),round(z.imag,4)) == (float(row["R"]),float(row["X"]))
        data = {k:row[k] for k in ("band_m","kHz","side0","bare_SWR","exit_state")}
        if row["exit_state"] == "12":
            yield dict(data,policy="excluded")
            continue
        assert row["exit_state"] == "9"
        path = []

        def model(l,c,s):
            return network(f,z,l,c,bool(s) ^ (side=="load"))

        def probe(l,c,s):
            path.append((l,c,s))
            return counts(model(l,c,s),10)[1]

        result = Point()
        n = tune(f,Probe(probe),ct.byref(result))
        winner = result.l,result.c,result.side
        assert 0 < n == len(path) == len(set(path)) <= 112
        assert winner in path and result.score == min(counts(model(*p),10)[1] for p in path)
        if path[-1] != winner:
            path.append(winner)
        bits = sum((a[0]^b[0]).bit_count() + (a[1]^b[1]).bit_count() +
                   2*(a[2]!=b[2]) for a,b in zip(path,path[1:]))
        yield dict(data,policy="tested",spe_ms=row["stop_ms"],spe_moves=row["transitions"],
                   spe_bits=row["relay_bits"],spe_swr=row["final_SWR"],probes=n,
                   moves=len(path)-1,bits=bits,window_ms=47*len(path),L=result.l,C=result.c,
                   side=result.side,model_swr=round(swr(model(*winner)),4))


if __name__ == "__main__":
    tune = ct.CDLL(str(Path(sys.argv[1]).resolve())).tune
    tune.argtypes = [ct.c_int,Probe,ct.POINTER(Point)]
    tune.restype = ct.c_int
    assert tune(14050,Probe(lambda *_: -1),ct.byref(Point())) == -1
    data = list(compare(tune,Sweep(sys.argv[2])))
    assert len(data)==130
    with open(sys.argv[3],"x",newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=max(data,key=len).keys(),lineterminator="\n")
        w.writeheader()
        w.writerows(data)
