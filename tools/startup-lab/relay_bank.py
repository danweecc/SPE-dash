"""Illustrative electromechanical timing. All times are simulator milliseconds."""

from collections import deque
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Timing:
    operate: float = 5
    release: float = 3
    bounce: float = 0

    def __post_init__(self):
        for value in (self.operate, self.release, self.bounce):
            if not isfinite(value) or not 0 <= value <= 1000:
                raise ValueError("Relay times must be 0 to 1000 ms")


class Contacts:
    """Independent inertial delays and one deterministic bounce per contact."""

    def __init__(self, timing=Timing()):
        self.timing = timing
        self.overrides = {}
        self.stuck = set()
        self.command = {}
        self.actual = {}
        self.pending = {}
        self.history = deque(maxlen=4096)
        self.routes = {0: 1, 3: 2, 5: 3, 9: 4, 17: 5, 33: 6}
        self.last = None

    def advance(self, t):
        for name, queue in list(self.pending.items()):
            if name in self.stuck:
                del self.pending[name]
                continue
            while queue and queue[0][0] <= t:
                at, value = queue.popleft()
                self.actual[name] = value
                self.history.append((at, name, value))
            if not queue:
                del self.pending[name]

    def set(self, t, name, value):
        value = bool(value)
        old = self.command.get(name, False)
        self.command[name] = value
        if old == value and name in self.pending:
            return
        self.pending.pop(name, None)
        if name in self.stuck or self.actual.get(name, False) == value:
            return
        spec = self.overrides.get(name, self.timing)
        at = t + (spec.operate if value else spec.release)
        q = deque([(at, value)])
        if spec.bounce:
            q.extend([(at + spec.bounce / 2, not value), (at + spec.bounce, value)])
        self.pending[name] = q

    def power_off(self, t):
        self.advance(t)
        self.last = None
        for key in list(self.command):
            self.set(t, key, False)

    def update(self, t, bus, filters):
        self.advance(t)
        # Re-evaluate on a command or a fault change, never extend a timer
        # merely because firmware repeats the same output.
        state = (
            bus.word(32),
            bus.word(33),
            bus.word(34),
            34 in bus.chips,
            filters.coil,
            frozenset(self.stuck),
        )
        if self.last != state:
            self.last = state
            a, b, f, raw, coil, _ = state
            for prefix, word, size in [
                ("L", b, 7),
                ("C", a, 10),
                ("ANT", a >> 10, 6),
                ("F", f if raw else (1 << (coil - 1) if coil else 0), 8),
            ]:
                for i in range(size):
                    self.set(t, prefix + str(i), word >> i & 1)
            for name, bit in [("K_OUT", 7), ("C_IN", 8), ("C_OUT", 9)]:
                self.set(t, name, b >> bit & 1)
            self.advance(t)

    def bits(self, prefix, n):
        return sum(1 << i for i in range(n) if self.actual.get(prefix + str(i)))

    @property
    def network(self):
        side = int(self.actual.get("C_IN", False))
        other = int(self.actual.get("C_OUT", False))
        return self.bits("L", 7), self.bits("C", 10), side if side != other else None

    @property
    def antenna(self):
        return self.routes.get(self.bits("ANT", 6))

    @property
    def k_out(self):
        return self.actual.get("K_OUT", False)
