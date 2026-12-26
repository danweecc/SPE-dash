"""Independent MIPS guest validation, separate from TR0003 development cases."""

import cmath
import csv
import random
import sys
from concurrent.futures import ProcessPoolExecutor

from scalar_bench import build, replay

from plant import swr


def synthetic():
    rng = random.Random(703021)
    for i in range(512):
        f = (1850, 3700, 7100, 10120, 14150, 18120, 21200, 24940, 28500)[i % 9]
        g = cmath.rect(0.55 * rng.random() ** 0.5, 2 * cmath.pi * rng.random())
        yield f, 50 * (1 + g) / (1 - g), "nominal"


if __name__ == "__main__":
    build()
    tasks = list(synthetic())
    with ProcessPoolExecutor(7) as pool, open(sys.argv[1], "x", newline="") as out:
        writer = None
        for (f, z, _), row in zip(tasks, pool.map(replay, tasks), strict=True):
            row.update(
                R=round(z.real, 5), X=round(z.imag, 5), bare_swr=round(swr(z), 4)
            )
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            out.flush()
