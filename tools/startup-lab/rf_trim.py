"""Exercise the extreme signed timer trims, including two interrupts in a slice."""

from rf_trials import *


def test(job):
    n, a, b, trim = job
    r = Rig((a, b))
    m = r.m
    m.ee[0x80DF] = 0
    m.ee[0x80D9] = trim & 255
    q = SimpleNamespace(khz=7148, forward=True, drive=True)
    q.update = lambda rig: rig.board.inject(q)
    r.plant = q
    r.board.counter = True
    r.advance(1900)
    irq = m.irqs[0]
    r.advance(3000)
    count = m.irqs[0] - irq
    d = r.board.divider
    windows = d.windows[-100:]
    expected = (18000 + trim) * m.rf_profile["low"] / 36000
    assert abs(count - 1100 * 36000 / (18000 + trim)) < 1, (n, trim, count)
    assert len(windows) == 100 and all(abs(w[1] - expected) < 1e-8 for w in windows), (
        n,
        trim,
        windows[-3:],
    )
    return [
        n,
        trim,
        count,
        expected,
        min(w[2] for w in windows),
        max(w[2] for w in windows),
    ]


if __name__ == "__main__":
    jobs = [
        (n, group(p, 0), group(p, 1), t)
        for i, n, p in images(sys.argv[1])
        if i in (0, 7)
        for t in (-20, 0, 20)
    ]
    with ProcessPoolExecutor(4) as pool, open("rf-trim.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow("file trim interrupts_1100ms gate_ms min_counts max_counts".split())
        for row in pool.map(test, jobs):
            w.writerow(row)
            print(row, flush=True)
