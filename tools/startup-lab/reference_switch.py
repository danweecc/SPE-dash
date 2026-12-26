"""Offline reference control. All time inputs are simulator milliseconds."""

from dataclasses import dataclass
from math import exp, isfinite

from relay_bank import Contacts, Timing


@dataclass(frozen=True)
class Target:
    filter: int
    antenna: int
    l: int
    c: int
    side: int = 0

    def __post_init__(self):
        for value, width in zip(self.words(), (8, 6, 7, 10, 1)):
            if not isinstance(value, int) or not 0 <= value < 1 << width:
                raise ValueError("invalid relay target")
        if self.filter.bit_count() != 1:
            raise ValueError("expected one filter")

    def words(self):
        return self.filter, self.antenna, self.l, self.c, self.side


class Controller:
    """Start in a known settled state. Contact feedback is a virtual test oracle."""

    def __init__(self, initial, timing=None, quiet_ms=10, timeout=500):
        if not 0 <= quiet_ms < timeout or not isfinite(timeout):
            raise ValueError("invalid guard")
        self.quiet_ms, self.timeout = quiet_ms, timeout
        self.rack = Contacts(timing or Timing())
        self.want = self.done = initial
        self.generation = self.ack = 0
        self.state = "ready"
        self.time = 0
        self.history = []
        self.rack.actual.update(self.bits(initial))
        self.rack.command.update(self.rack.actual)

    @staticmethod
    def bits(t):
        return {
            prefix + str(i): bool(v >> i & 1)
            for prefix, v, width in zip(
                ("F", "ANT", "L", "C", "S"), t.words(), (8, 6, 7, 10, 1)
            )
            for i in range(width)
        }

    @property
    def inhibited(self):
        return self.state != "ready"

    def change(self, state):
        self.state = state
        self.history.append((self.time, state, self.generation))

    def tick(self, now, target=None, quiet=True, fault=False):
        if not isfinite(now) or now < self.time:
            raise ValueError("nonmonotonic simulation time")
        self.time = now
        self.rack.advance(now)
        if self.state == "fault":
            return
        if fault:
            self.change("fault")
            return
        if target is not None and target != self.want:
            self.want = target
            self.generation += 1
            if self.state == "ready":
                self.start = now
                self.since = None
                self.change("guard")
        if self.state == "ready":
            if self.rack.actual != self.bits(self.done):
                self.change("fault")
            return
        if now - self.start >= self.timeout:
            self.change("fault")
            return
        if self.state == "guard":
            if not quiet:
                self.since = None
                return
            if self.since is None:
                self.since = now
            if now - self.since < self.quiet_ms:
                return
        elif not quiet:
            self.change("fault")
            return
        if self.rack.pending:
            return
        if self.rack.command != self.rack.actual:
            self.change("fault")
            return
        goal = self.bits(self.want)
        # Re-plan after each settled group. A newer request wins even on completion.
        for name, prefixes in [
            ("filter", ("F",)),
            ("antenna", ("ANT",)),
            ("network", ("L", "C", "S")),
        ]:
            delta = [
                k
                for k, v in goal.items()
                if k.startswith(prefixes) and self.rack.actual[k] != v
            ]
            if delta:
                self.change(name)
                for k in delta:
                    self.rack.set(now, k, goal[k])
                return
        self.done = self.want
        self.ack = self.generation
        self.change("ready")


def residual_power(elapsed_ms, tau_ms, floor=0):
    """Illustrative normalized power after inhibit. No measured RF constants."""
    if (
        not all(map(isfinite, (elapsed_ms, tau_ms, floor)))
        or elapsed_ms < 0
        or tau_ms <= 0
        or not 0 <= floor <= 1
    ):
        raise ValueError("invalid RF scenario")
    return floor + (1 - floor) * exp(-elapsed_ms / tau_ms)
