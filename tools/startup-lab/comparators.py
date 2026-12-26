"""2K sheet 15 hypothesis. All timings are user-selected model inputs."""

from dataclasses import dataclass, field
from math import isfinite

DRIVE = "Drive trip"
SWR = "SWR trip"


@dataclass
class Comparators:
    swr_limit: float = 2.5
    watts_limit: float = 85
    swr_delay_ms: float = 0
    drive_delay_ms: float = 0
    pin_hold_ms: float = 0
    bias_hold_ms: float = 0
    sense_passthrough: bool = False
    raw: set = field(default_factory=set, init=False)
    pins: set = field(default_factory=set, init=False)
    elapsed: dict = field(default_factory=dict, init=False)
    hold: dict = field(default_factory=dict, init=False)
    inhibit: bool = field(default=False, init=False)
    remaining: float = field(default=0, init=False)

    def reset(self):
        self.raw.clear()
        self.pins.clear()
        self.elapsed.clear()
        self.hold.clear()
        self.inhibit = False
        self.remaining = 0

    def step(self, dt_ms, active, operate, drive, ratio):
        limits = (
            dt_ms,
            self.swr_delay_ms,
            self.drive_delay_ms,
            self.pin_hold_ms,
            self.bias_hold_ms,
            self.swr_limit,
            self.watts_limit,
        )
        if not all(isfinite(v) and v >= 0 for v in limits) or self.swr_limit < 1:
            raise ValueError("Invalid comparator parameters")
        self.raw.clear()
        if active and (operate or self.sense_passthrough):
            if drive > self.watts_limit:
                self.raw.add(DRIVE)
            if ratio > self.swr_limit:
                self.raw.add(SWR)
        self.remaining = (
            self.bias_hold_ms if self.raw else max(0, self.remaining - dt_ms)
        )
        self.inhibit = bool(self.raw or self.remaining)
        for key, delay in ((DRIVE, self.drive_delay_ms), (SWR, self.swr_delay_ms)):
            if key in self.raw:
                self.elapsed[key] = self.elapsed.get(key, 0) + dt_ms
                if self.elapsed[key] >= delay:
                    self.pins.add(key)
                    self.hold[key] = self.pin_hold_ms
            else:
                self.elapsed[key] = 0
                self.hold[key] = max(0, self.hold.get(key, 0) - dt_ms)
                if not self.hold[key]:
                    self.pins.discard(key)
        return self.pins.copy()
