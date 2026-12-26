"""Deterministic offline radio tests without any firmware."""

from radio_alc import RadioALC


def run(mode, port, g, code, power=60):
    radio = RadioALC(mode)
    data = [radio.step(0.5, power, port, g, code) for _ in range(400)]
    assert 0 <= radio.sample() <= 1023
    assert radio.step(0.5, 0, port, g, code) == radio.sample() == 0
    return data


if __name__ == "__main__":
    a = run("Connected", 1, 2, 49)
    assert a == run("Connected", 2, 1, 49)
    assert 22.8 < a[-1] < 22.9
    assert run("Connected", 1, 2, 85)[-1] > a[-1]
    for args in [
        ("Open cable", 1, 2, 49),
        ("Connected", 2, 2, 49),
        ("Connected", 1, 2, None),
    ]:
        assert min(run(*args)) == 60
    slow = run("Slow radio", 1, 2, 49, 100)
    fast = run("Connected", 1, 2, 49, 100)
    assert slow[:30] == [100] * 30 and fast[15] < 85
    assert abs(slow[-1] - fast[-1]) < 0.01
    print(
        "100 W synthetic step, samples at 8 and 200 ms",
        fast[15],
        slow[15],
        fast[-1],
        slow[-1],
    )
