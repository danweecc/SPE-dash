"""Collect paired synthetic fixtures for the offline conversion audit."""

from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import sys
from rx28 import jobs, fixture
from paired_atu import job_for


def all_jobs():
    # Alternate local library for the 29-build studies, retaining legacy arguments.
    if sys.argv[2:6] == ["-"] * 4:
        from flash import catalog, load

        root = Path(sys.argv[1])
        names = {p.name: p for p in root.rglob("*.pk?") if p.is_file()}
        result = []
        for item in catalog():
            path = names[item["name"]]
            import hashlib

            if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError(f"Unexpected package for {path.name}")
            result.append((item["id"], path.name, *load(path)))
        return result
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
