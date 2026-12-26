import sys, json
from pathlib import Path
from lab import Rig
from flash import parse, halves


def test(path):
    r = Rig(path)
    r.board.mode(True)
    r.board.grace = 0
    r.board.off()
    r.io.kterm()
    r.advance(1400)
    print(r.board.events, flush=True)
    assert not r.board.live
    Path("strict.json").write_text(json.dumps(r.board.events, indent=1))
    sys.path.insert(0, str(Path(sys.argv[2]).resolve()))
    from emulator import firmware, builds

    r = Rig(halves(parse(firmware(builds[24]))))
    r.advance(1900)
    q = r.board.filters
    assert q.valid and q.contacts == q.command == 5
    q.failure = 5
    r.advance(1910)
    assert q.coil == q.contacts == 0 and q.command == 5
    q.stuck = True
    q.failure = 0
    r.advance(1920)
    assert q.coil == 5 and not q.contacts
    q.stuck = False
    r.step()
    assert q.contacts == 5
    print("PASS strict cutoff and 2011 filter 5 open / stuck / recovery")


if __name__ == "__main__":
    test(sys.argv[1])
