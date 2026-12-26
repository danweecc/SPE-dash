from continuous import *
from concurrent.futures import ProcessPoolExecutor


def check(case):
    path, name, delta = case
    m, p = run(path, 3000, name, delta=delta)
    r = result(m, p)
    r.update(scenario=name, delta=delta)
    Path(f"{name}-{delta}.json").write_text(json.dumps(r, indent=2))
    assert m.visits[0x188C8] > 1 and p.visits[0x4E14] > 1
    assert min(m.irqs[0], p.irqs[0]) > 5000
    if name == "isolated":
        assert not m.words and not p.words
    else:
        assert all(any(c.words) and c.irqs[31] > 100 for c in [m, p])
        assert len(m.sent) == 3 and all(
            v["valid"] and v.get("match", True) for v in m.sent
        )
        assert ("SETUP OPTIONS" in "".join(m.sent[-1]["screen"])) == (name == "menu")
    return (name, delta, m.changes, m.control, m.screen()[0], m.visits[0x188C8])


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for x in pool.map(
            check,
            [
                (sys.argv[1], name, d)
                for name, d in [
                    ("menu", 18000),
                    ("menu", 9000),
                    ("low", 18000),
                    ("isolated", 18000),
                ]
            ],
        ):
            print(x)
