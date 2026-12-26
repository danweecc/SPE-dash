"""Offline regression with process death, partial pages and both restoration paths."""

from durable_loader import create, act, session, read
from hardware_cycles import FAMILIES, write, seed, NEW, Path, sys
from flash import catalog, digest
import tempfile, subprocess, shutil


def crash(path):
    source = """import os,sys
from pathlib import Path
import durable_loader as d
real=d.save
def fail(*args):
 real(*args)
 os._exit(37)
d.save=fail
d.act(Path(sys.argv[1]),'retry')
"""
    assert (
        subprocess.run(
            [sys.executable, "-c", source, str(path)], cwd=Path(__file__).parent
        ).returncode
        == 37
    )


def suite(base, out):
    files = {x.name: x.read_bytes() for x in base.rglob("*.pk?")}
    names = [x["name"] for x in catalog()]
    rows = []
    for g, (ids, f) in FAMILIES.items():
        for u, v in list(zip(ids, ids[1:])) or [(ids[0], ids[0])]:
            for a, b in [(u, v), (v, u)] if u != v else [(u, v)]:
                with tempfile.TemporaryDirectory() as t:
                    p = Path(t) / "state.sqlite"
                    q = Path(t) / "copy.sqlite"
                    old, new = files[names[a]], files[names[b]]
                    ee = seed(g, f[int(a in NEW)][0])
                    create(p, old, new, ee)
                    for cpu in (2, 1):
                        assert act(p, "retry", (cpu, 0, "half")) == "pending"
                        try:
                            act(p, "boot")
                        except ValueError as e:
                            assert "incomplete" in str(e)
                        else:
                            raise AssertionError("unexpected launch")
                    with session(p) as db:
                        partial = tuple(digest(c.pf) for c in read(db)[0].pair.chips)
                    crash(p)
                    with session(p) as db:
                        assert partial == tuple(
                            digest(c.pf) for c in read(db)[0].pair.chips
                        )
                    shutil.copyfile(p, q)
                    assert act(q, "restore") == "restored"
                    assert act(p, "retry") == "complete"
                    for file, x in [(p, new), (q, old)]:
                        with session(file) as db:
                            l = read(db)[0]
                            assert l.current == x and l.ee == ee
                    with session(q) as db:
                        db.execute("DELETE FROM flash WHERE side=1 AND page=0")
                    try:
                        act(q, "status")
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("missing page accepted")
                    rows.append(
                        dict(
                            source=names[a],
                            target=names[b],
                            blocked=2,
                            crash_rollback=True,
                            restored=True,
                            retried=True,
                            missing_page_rejected=True,
                        )
                    )
    write(out / "durable-results.csv", rows)


if __name__ == "__main__":
    suite(Path(sys.argv[1]), Path(sys.argv[2]))
