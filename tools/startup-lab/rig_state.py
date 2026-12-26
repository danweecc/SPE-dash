"""Named, versioned offline snapshots. No executable serialization or native contexts."""
import base64
from collections import Counter, deque
import gzip
from hashlib import sha256
import json
from pathlib import Path

from unicorn.mips_const import UC_MIPS_REG_HI, UC_MIPS_REG_LO, UC_MIPS_REG_0
from continuous import BASE, IO, PC
from lab import Rig, SpiRestart
from timeline import result

REGS = (PC, UC_MIPS_REG_HI, UC_MIPS_REG_LO, *range(UC_MIPS_REG_0, UC_MIPS_REG_0 + 32))
LOCAL = set("c u tracker recent io_words pin_snapshot irq_context visit_hooks spec backend rf rf_profile peer fan_source".split())
BOARD = {"images", "flash", "m", "p"}
MAGIC = b"SPE-RIG-1\n"
MAX = 128 * 1024 * 1024


def classes():
    from buzzer import Buzzer
    from detector import Detector
    from rf_network import Network
    from connectors import Connectors
    from expander import Bus, MCP
    from feedback import Fans, Loads
    from meter import Divider
    from motherboard import FilterBoard, Motherboard
    from pa_supply import Settings, Supply
    from plant import Drive, Plant
    from radio_alc import RadioALC
    from relay_bank import Contacts, Timing
    from scope import Capture
    from sweep import Sweep
    from feedback import Dummy
    return {t.__name__: t for t in (
        Network, Detector, Buzzer, Connectors, Bus, MCP, Fans, Loads, Divider, FilterBoard,
        Motherboard, Settings, Supply, Drive, Plant, RadioALC, Contacts,
        Timing, Capture, Sweep, Dummy, SpiRestart,
    )}


class Codec:
    """Only known lab data classes and simple containers are supported."""
    def __init__(self, r):
        self.types = classes()
        self.roots = (r, r.m, r.p)
        self.refs = {}

    def pack(self, x):
        kind = type(x)
        if x is None or kind in (bool, str, int, float):
            return x
        for i, obj in enumerate(self.roots):
            if x is obj:
                return ["root", i]
        if kind in (bytes, bytearray):
            return [kind.__name__, base64.b64encode(x).decode()]
        if kind is complex:
            return ["complex", x.real, x.imag]
        if kind is tuple:
            return ["tuple", [self.pack(v) for v in x]]
        if id(x) in self.refs:
            return ["ref", self.refs[id(x)]]
        index = self.refs[id(x)] = len(self.refs)
        tag = kind.__name__
        if kind in (dict, Counter):
            return [tag, index, [[self.pack(k), self.pack(v)] for k,v in x.items()]]
        if kind in (set, list, deque):
            return [tag, index, [self.pack(v) for v in x], getattr(x, "maxlen", None)]
        if self.types.get(tag) is not kind:
            raise ValueError(f"Unsupported snapshot component {tag}")
        return [tag, index, self.pack(vars(x))]

    def unpack(self, x):
        if not isinstance(x, list):
            return x
        tag, i, *rest = x
        if tag == "root":
            return self.roots[i]
        if tag == "ref":
            return self.refs[i]
        if tag in ("bytes", "bytearray"):
            data = base64.b64decode(i, validate=True)
            return data if tag == "bytes" else bytearray(data)
        if tag == "complex":
            return complex(i, rest[0])
        if tag == "tuple":
            return tuple(self.unpack(v) for v in i)
        if tag in ("dict", "Counter"):
            obj = self.refs[i] = {} if tag == "dict" else Counter()
            for key, value in rest[0]:
                k = self.unpack(key)
                obj[k] = self.unpack(value)
        elif tag in ("list", "deque", "set"):
            obj = self.refs[i] = deque(maxlen=rest[1]) if tag == "deque" else set() if tag == "set" else []
            for value in rest[0]:
                (obj.add if tag == "set" else obj.append)(self.unpack(value))
        else:
            cls = self.types[tag]
            obj = self.refs[i] = object.__new__(cls)
            fields = self.unpack(rest[0])
            if any(k.startswith("__") for k in fields):
                raise ValueError("Invalid field")
            vars(obj).update(fields)
        return obj


def identity(images):
    return [sha256(b).hexdigest() for b in images]


def capture(r, controls=None):
    if r.observer or r.heat or "send" in vars(r) or "set" in vars(r.io) or r.buzzer.player:
        raise ValueError("Detach observer, heat override, recording and audio before saving")
    if not all(hasattr(c, "budget") for c in (r.m, r.p)):
        raise ValueError("Run the processors for at least one step before saving")
    expected = result(r)
    chips = []
    for c in (r.m, r.p):
        if c.active or c.partner or getattr(c.tracker, "used", 0):
            raise ValueError("Pause the paired board between steps")
        chips.append((
            {k:v for k,v in vars(c).items() if k not in LOCAL},
            [c.u.reg_read(reg) for reg in REGS],
            c.u.mem_read(0, 65536), c.u.mem_read(IO, 0x100000), list(c.recent),
        ))
    state = ({k:v for k,v in vars(r).items() if k not in BOARD}, chips, controls)
    payload = dict(images=identity(r.images), backend=r.m.backend,
                   expected=expected, state=Codec(r).pack(state))
    raw = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX:
        raise ValueError("Snapshot exceeds 128 MiB uncompressed")
    return MAGIC + sha256(raw).digest() + gzip.compress(raw, compresslevel=2)


def save(r, path, controls=None):
    data = capture(r, controls)
    with Path(path).open("xb") as f:
        f.write(data)


def load(images, path):
    with Path(path).open("rb") as f:
        if f.read(len(MAGIC)) != MAGIC:
            raise ValueError("Unknown snapshot format")
        check = f.read(32)
        with gzip.GzipFile(fileobj=f) as stream:
            raw = stream.read(MAX+1)
    if len(raw) > MAX or sha256(raw).digest() != check:
        raise ValueError("Damaged or oversized snapshot")
    doc = json.loads(raw)
    if doc["images"] != identity(images):
        raise ValueError("Select the matching firmware pair first")
    r = Rig(images)
    if doc["backend"] != r.m.backend:
        raise ValueError("Restart with SPE_FAST=" + doc["backend"])
    board, chips, controls = Codec(r).unpack(doc["state"])
    if BOARD.intersection(board) or len(chips) != 2:
        raise ValueError("Invalid rig state")
    vars(r).update(board)
    for c, (fields, registers, ram, io, recent) in zip((r.m,r.p),chips):
        if (LOCAL.intersection(fields) or len(registers) != len(REGS)
                or len(ram) != 65536 or len(io) != 0x100000
                or len(fields["ee"]) != 262144 or len(recent) > 10
                or not BASE <= registers[0] < BASE + 0x40000 or registers[0] % 4):
            raise ValueError("Invalid processor state")
        vars(c).update(fields)
        c.u.mem_write(0, bytes(ram))
        c.u.mem_write(IO, bytes(io))
        for reg, val in zip(REGS, registers):
            c.u.reg_write(reg, val)
        for pair in recent:
            c.recent.append(pair)
        if c.tracker is not None:
            for pc in c.seen:
                if not BASE <= pc < BASE + 0x40000 or pc % 4:
                    raise ValueError("Invalid block address")
                c.tracker.visited[(pc-BASE)//4] = 1
        for key, hook in c.visit_hooks.items():
            hook.count = c._visits[key]
    if result(r) != doc["expected"]:
        raise ValueError("Restored state failed verification")
    return r, controls
