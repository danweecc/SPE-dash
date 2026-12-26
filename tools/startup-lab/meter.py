"""External counter models. Time is CP0 Count units, frequency in kHz."""


def profile(buf, z):
    """Read the actual RD0 pattern and the instruction following the TMR4 read."""
    (gate,) = [k for k, v in z.items() if v.startswith("sw ") and "0x60d0(" in v]
    (read,) = [k for k, v in z.items() if v.startswith("lw ") and "0xc10(" in v]

    def imm(k):
        return int(z[k].split()[-1], 0)

    table = (imm(gate - 44) << 16) + imm(gate - 40) - 0x9D000000
    pattern = buf[table : table + imm(gate - 4) + 1]
    mult = 2 if z[read + 4].startswith("sll ") else 1
    if (
        pattern not in (bytes(8) + b"\1", bytes(16) + b"\1\1")
        or pattern.count(0) * mult != 16
    ):
        raise ValueError("Unknown RF gate pattern")
    return dict(
        gate=gate,
        read=read,
        table=table,
        low=pattern.count(0),
        high=pattern.count(1),
        mult=mult,
    )


def direct_count(khz, mult):
    return int(khz / mult + 0.5)


class Divider:
    def __init__(self):
        # Effective ratio for functional tests. Pin 7 on the drawing is /4.
        self.divide = 8
        self.phase = self.q = self.last = self.edges = self.pending = 0
        self.open_counts = 0
        self.windows = []
        self.reset = True
        self.chip = None

    def step(self, r, khz):
        m = r.m
        if self.chip is not m:
            self.__init_for_chip(m)
        high = bool(m.lines.get(3, 0) & 1)
        # Within a CPU slice, place RD0 transitions at Compare. Carry the
        # remainder into the next period so small signed trims are visible.
        until = (m.cp[11, 0] - m.cp[9, 0]) & 0xFFFFFFFF
        now = until if 0 < until <= r.delta else r.delta
        ticks = self.pending + now
        self.pending = r.delta - now
        m.ic1_after = False
        self.phase += khz * ticks
        n = int(self.phase // 36000)
        self.phase -= 36000 * n
        if high:
            if not self.reset:
                self.last = self.edges
                self.windows.append((r.time, self.open_counts / 36000, self.last))
                if len(self.windows) > 1024:
                    del self.windows[:512]
            self.open_counts = self.edges = self.q = 0
        else:
            self.open_counts += ticks
            d = self.divide
            pulses = (self.q + n + d // 2) // d - (self.q + d // 2) // d
            self.q = (self.q + n) & 4095
            if pulses:
                m.ic1_after = pulses > 1
                m.flag(0x81030, 32)
                if m.c.get(0x1F800C00) & 0x807A == 0x800A:
                    self.edges += pulses
                    addr = 0x1F800C10
                    m.c.put(addr, (m.c.get(addr) + pulses) & 0xFFFFFFFF)
        self.reset = high

    def __init_for_chip(self, m):
        self.chip = m
        self.reset = True
        self.pending = self.edges = self.q = self.open_counts = self.last = 0
        self.windows.clear()
