"""Exercise CPU2 PWM and automatic cooling selection with a simulated AN5 step."""
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from feedback import demands
from rx28 import jobs, fixture


def check_fans(job):
    i, name, *_ = job
    r = fixture(job)
    p = r.p
    source = p.fan_source
    label = source if isinstance(source, str) else " ".join(map(hex,source))
    samples = []
    for temp in (72, 210, 72):
        r.m.adc[5] = temp
        for _ in range(80):
            for vector in (5, 9, 13, 17):
                p.flag(0x81030, 1 << vector)
            r.advance(r.time+10)
        samples.append([i, name, label, temp, *[
            p.c.get(k) & 65535 for k in (0x1f800a20,0x1f803020,0x1f803220)
        ], *[round(x,4) for x in demands(p)]])
    assert sum(samples[1][-2:]) > sum(samples[0][-2:]), samples
    print(i, label, samples[1][-2:], flush=True)
    return samples


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as pool:
        data = list(pool.map(check_fans, jobs()))
    assert len(data) == 28
    with Path(__file__).with_name("fan-response.csv").open(newline="") as f:
        expected = list(csv.reader(f))[1:]
    actual = [list(map(str,row)) for group in data for row in group]
    if actual != expected:
        raise ValueError("Fan response differs from fan-response.csv")
    print("PASS 28 fan responses")
