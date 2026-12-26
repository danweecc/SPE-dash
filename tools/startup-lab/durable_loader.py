"""Durable offline update simulator. Local, private SQLite workspaces only."""

from pathlib import Path
from contextlib import closing, contextmanager
import argparse, sqlite3, hashlib
from virtual_loader import Loader, known
from flash import require, PAGE


def seal(*values):
    h = hashlib.sha256()
    for value in values:
        if isinstance(value, str):
            value = value.encode()
        h.update(len(value).to_bytes(8, "little"))
        h.update(value)
    return h.digest()


@contextmanager
def session(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()


def create(path, old, new, ee):
    # Refuse existing files. A workspace models exactly one transition.
    l = Loader(old, ee)
    l.begin(new)
    path.touch(exist_ok=False)
    with session(path) as db:
        db.execute(
            "CREATE TABLE state (id INTEGER PRIMARY KEY,source BLOB,target BLOB,ee BLOB,phase TEXT,checksum BLOB)"
        )
        db.execute(
            "CREATE TABLE flash (side INTEGER, page INTEGER, data BLOB, checksum BLOB, PRIMARY KEY(side,page))"
        )
        phase = "pending"
        db.execute(
            "INSERT INTO state VALUES(1,?,?,?,?,?)",
            (old, new, ee, phase, seal(old, new, ee, phase)),
        )
        for side, c in enumerate(l.pair.chips):
            for page in range(len(c.pf) // PAGE):
                save(db, side, page, c)


def save(db, side, page, c):
    data = bytes(c.pf[page * PAGE : (page + 1) * PAGE])
    db.execute(
        "INSERT OR REPLACE INTO flash VALUES(?,?,?,?)",
        (side, page, data, seal(bytes([side, page]), data)),
    )


def read(db):
    old, new, e, phase, digest = db.execute(
        "SELECT source,target,ee,phase,checksum FROM state WHERE id=1"
    ).fetchone()
    require(
        phase in ("pending", "complete", "restored")
        and digest == seal(old, new, e, phase),
        "state mismatch",
    )
    l = Loader(old, e)
    l.begin(new)
    pages = db.execute("SELECT * FROM flash ORDER BY side,page").fetchall()
    require(len(pages) == 256, "incomplete flash")
    for ix, (side, page, data, h) in enumerate(pages):
        require(
            (side, page) == divmod(ix, 128)
            and len(data) == PAGE
            and h == seal(bytes([side, page]), data),
            "page mismatch",
        )
        l.pair.chips[side].pf[page * PAGE : (page + 1) * PAGE] = data
    if phase != "pending":
        l.pending = None
        l.current = new if phase == "complete" else old
        l.readback()
        for chip, original, image in zip(
            l.pair.chips, l.backup.flash, known(l.current)
        ):
            require(chip.pf[len(image) :] == original[len(image) :], "tail mismatch")
    return l, phase, old, new


def act(path, action, cut=None):
    with session(path) as db:
        l, phase, old, new = read(db)
        if action == "status":
            return phase
        if action == "boot":
            from lab import Rig

            r = Rig(l.readback(), l.ee)
            r.advance(2500)
            return " / ".join(x.strip(" ~") for x in r.m.screen())
        require(phase == "pending", "transaction already closed")
        if action == "restore":
            l.restore()
            for side, c in enumerate(l.pair.chips):
                for p in range(128):
                    save(db, side, p, c)
            phase = "restored"
        else:
            require(action == "retry", "unknown operation")
            for side, page, step in l.steps():
                save(db, side, page, l.pair.chips[side])
                if cut == (side + 1, page, step):
                    return "pending"
            require(cut is None, "cut not reached")
            l.readback()
            phase = "complete"
        db.execute(
            "UPDATE state SET phase=?,checksum=? WHERE id=1",
            (phase, seal(old, new, l.ee, phase)),
        )
        return phase


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace", type=Path)
    sub = p.add_subparsers(dest="action", required=True)
    c = sub.add_parser("create")
    for name in ("source", "target", "snapshot"):
        c.add_argument(name, type=Path)
    for name in ("restore", "status", "boot"):
        sub.add_parser(name)
    sub.add_parser("retry").add_argument(
        "--cut", nargs=3, metavar=("CPU", "PAGE", "PHASE")
    )
    a = p.parse_args()
    if a.action == "create":
        create(
            a.workspace,
            a.source.read_bytes(),
            a.target.read_bytes(),
            a.snapshot.read_bytes(),
        )
        print("pending")
    else:
        x = getattr(a, "cut", None)
        print(act(a.workspace, a.action, (int(x[0]), int(x[1]), x[2]) if x else None))
