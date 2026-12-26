"""Aggregate the matched workloads without shipping individual sweep logs."""
from collections import defaultdict
import csv
import statistics
import sys


def summary(data):
    groups = defaultdict(list)
    for row in data:
        groups[row["group"],row["profile"],row["window"]].append(row)
    assert len(groups)==36
    for (kind,profile,window),rows in groups.items():
        expected = 512 if kind=="synthetic" else 36 if profile=="quiet" else 288
        assert len(rows)==expected
        def mean(field):
            return round(statistics.mean(float(r[field]) for r in rows),6)
        delta = [float(r["final_swr"])-float(r["base_swr"]) for r in rows]
        yield dict(group=kind,profile=profile,window=window,n=len(rows),
                   base_mean=mean("base_swr"),final_mean=mean("final_swr"),
                   better=sum(x<0 for x in delta),worse=sum(x>0 for x in delta),
                   worst_increase=round(max(0,max(delta)),6),
                   mean_extra_ms=round(mean("extra_ms"),1),
                   max_extra_ms=max(int(r["extra_ms"]) for r in rows),
                   mean_extra_changes=round(mean("moves"),2),
                   mean_bit_changes=round(mean("bits"),2))


if __name__=="__main__":
    with open(sys.argv[1]) as stream:
        rows = list(summary(csv.DictReader(stream)))
    with open(sys.argv[2],"x",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
