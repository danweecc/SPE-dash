"""Collect paired synthetic fixtures for the offline conversion audit."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import sys, json
from rx28 import jobs, fixture
from paired_atu import job_for


def all_jobs():
    return list(jobs()) + [job_for(Path(sys.argv[5]))]


def capture(task):
    job, identity, out = task
    i, n = job[:2]
    r = fixture(job, True, True, identity=identity)
    m = r.m
    base = out / f"{i}-{m.ee[156]}"
    assert "Standby" in "".join(m.screen()), (n, m.screen())
    base.with_suffix(".boot").write_bytes(bytes(m.u.mem_read(0, 8192)))
    m.adc[:6] = [111, 22, 155, 43, 84, 75]
    r.press(9)
    r.advance(r.time + 500)
    r.setptt(1)
    r.advance(r.time + 620)
    base.with_suffix(".ram").write_bytes(bytes(m.u.mem_read(0, 8192)))
    print(base.name, flush=True)


if __name__ == "__main__":
    data = all_jobs()
    from hardware import SERIES

    directory = Path(sys.argv[6])
    directory.mkdir(exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        list(
            pool.map(
                capture,
                [
                    (j, v, directory)
                    for j in data
                    for v in SERIES.get(j[0], (61, 62) if j[0] == 6 else (None,))
                ],
            )
        )
