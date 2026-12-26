"""Sweep excursion duration in one uninterrupted virtual transmission."""

import csv
import sys

from switch_capture import group, images, trace
from switch_times import analyse

i, name, p = next(x for x in images(sys.argv[1]) if x[0] == 7)
d = trace((i, name, group(p, 0), group(p, 1)), pulses=True)
rows = list(analyse(d))
with open("switch-pulses.csv", "w", newline="", encoding="utf8") as f:
    w = csv.DictWriter(f, fieldnames=rows[0])
    w.writeheader()
    w.writerows(rows)
