"""Optional synthetic detector and radio feedback. No physical IO."""

from math import sqrt, exp


class RadioALC:
    def __init__(self, mode):
        assert mode in ("Connected", "Open cable", "Slow radio")
        self.mode = mode
        self.actual = self.volts = self.elapsed = 0.0
        self.target = None

    def step(self, dt_ms, requested, port, g, code):
        # 2K drawing-inspired divider. All response constants are test fixtures.
        self.target = (
            5 * (3320 + 10000 * code / 256) / 16800 * 3.32 / 5.10
            if code is not None
            else None
        )
        if not requested:
            self.actual = self.elapsed = self.volts = 0.0
            return 0.0
        self.elapsed += dt_ms
        connected = (
            self.target is not None
            and self.mode != "Open cable"
            and not g & (1 << (port - 1))
        )
        detector = 1.5 * sqrt(self.actual / 50)
        error = detector - self.target if connected else 0.0
        # Negative ALC. Radio reduces power by 10 dB per volt.
        if connected:
            self.volts = max(-4.0, min(0.0, self.volts - error * dt_ms / 12))
        else:
            self.volts = 0.0
        response = self.volts if self.mode != "Slow radio" or self.elapsed > 15 else 0.0
        self.actual = requested * 10**response
        return self.actual

    def sample(self):
        return min(1023, round(1023 * 1.5 * sqrt(self.actual / 50) / 3.3))
