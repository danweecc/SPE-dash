"""MCP23017 register subset for I2C1. Addresses are seven bit."""

from collections import deque


class MCP:
    def __init__(self):
        self.ptr = 0
        self.reg = [255, 255] + [0] * 20

    def addr(self):
        if self.reg[10] & 128:
            return (self.ptr & 15) * 2 + int(self.ptr >= 16)
        return self.ptr

    def step(self):
        if self.reg[10] & 32:
            return
        self.ptr = (self.ptr + 1) % (27 if self.reg[10] & 128 else 22)

    def write(self, v):
        k = self.addr()
        if k in [10, 11]:
            self.reg[10] = self.reg[11] = v
        elif k < 22:
            self.reg[k + 2 if k in (18, 19) else k] = v
        self.step()

    def read(self):
        k = self.addr()
        self.step()
        return self.output(k - 18) if k in (18, 19) else self.reg[k] if k < 22 else 0

    def output(self, j):
        return self.reg[20 + j] & ~self.reg[j]

    @property
    def word(self):
        return self.output(0) | (self.output(1) << 8)


class Bus:
    def __init__(self):
        self.frames = deque(maxlen=4096)
        self.chips = {}
        self.count = 0
        self.strap = 0

    def write(self, t, x):
        addr = x[0] >> 1
        if len(x) == 1:
            self.frames.append((t / 36000, x))
            self.count += 1
        if 32 <= addr <= 39:
            if addr not in self.chips:
                self.chips[addr] = MCP()
            dev = self.chips[addr]
            if len(x) == 2:
                dev.ptr = x[1]
            elif len(x) > 2:
                dev.write(x[-1])

    def read(self, x):
        if not x or x[0] >> 1 not in self.chips:
            return 0
        m = self.chips[x[0] >> 1]
        k = m.addr()
        v = m.read()
        if x[0] >> 1 == 33 and k == 19:
            v |= self.strap & m.reg[1]
        return v

    def word(self, a):
        return self.chips[a].word if a in self.chips else 0

    def decode(self):
        a, b = self.word(32), self.word(33)
        return dict(
            L=b & 127,
            C=a & 1023,
            ant_mask=a >> 10,
            C_IN=b >> 8 & 1,
            C_OUT=b >> 9 & 1,
            filter_index=b >> 10 & 7,
        )
