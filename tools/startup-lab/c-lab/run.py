"""Run our two C applications on virtual boards, with no SPE package."""

import sys
from collections import Counter, deque

from build import ROOT, build, readback

sys.path.insert(0, str(ROOT.parent))
from continuous import IO, Chip
from expander import Bus
from flash import PAGE, PF, Pair
from guest import Demo, Guest
from lab import picture
from peripherals import Board
from scope import Capture

SIM = IO + 0x70000
STATES = [
    "BOOT",
    "WAIT_POWER",
    "SYNC",
    "IDLE",
    "GUARD",
    "FILTER",
    "ANTENNA",
    "INDUCTOR",
    "CAPACITOR",
    "SETTLE",
    "READY",
    "TX",
    "FAULT",
]
FIELDS = [
    "ms",
    "state",
    "fault",
    "good",
    "sent",
    "received",
    "permit",
    "band",
    "antenna",
    "l",
    "c",
    "model",
]
MODELS = {"small": 0, "2k": 1, "1k-taurus": 2}


def install(pair, images, cut=None):
    for i, (chip, image) in enumerate(zip(pair.chips, images, strict=True)):
        for off in range(0, len(image), PAGE):
            chip.erase(PF + off)
            if cut == (i, off):
                pair.verify(images)
                raise RuntimeError("No interruption detected")
            chip.write(PF + off, image[off : off + PAGE])
    pair.verify(images)
    return [bytes(c.pf[: len(b)]) for c, b in zip(pair.chips, images)]


class Core(Guest):
    def __init__(self, buf, side, model):
        self.recent = deque(maxlen=10)
        self.bus = [[], []]
        self.ee = bytearray([255]) * 262144
        self.eeops = Counter()
        self.changes = []
        self.ee_absent = False
        self.i2c = Bus()
        self.model = model
        self.spec = {"sha": None}
        self.clock_writes = []
        self.samples = 0
        super().__init__(buf, side, startup_budget=15000)
        self.port.update({0: 0xC001, 5: 4096})
        self.adc[0] = self.adc[5] = 75

    def io(self, u, op, a, size, value, data):
        if a == SIM + 12:
            self.c.put(a, self.model)
        if a == IO + 0x5A20:
            return Board.io(self, u, op, a, size, value, data)
        return Chip.io(self, u, op, a, size, value, data)

    def report(self):
        import struct

        values = struct.unpack("<12I", self.u.mem_read(0x100, 48))
        return dict(zip(FIELDS, values))

    @property
    def link_state(self):
        return (
            "fault"
            if self.report()["fault"]
            else "ready"
            if self.report()["good"] == 3
            else "checking"
        )

    @property
    def state(self):
        return STATES[self.c.get(0x104)]


class Bench(Demo):
    def __init__(self, model="small", pair=None):
        self.model = model
        self.flash = pair or Pair()
        images = install(self.flash, [readback(i) for i in (1, 2)])
        self.boards = [Core(b, i, MODELS[model]) for i, b in enumerate(images)]
        self.m, self.p = self.boards
        for slot in (60, 61, 77, 80, 81):
            for ant in (0, 1):
                k = 0x10400 + slot * 3 + 1024 * ant
                self.m.ee[k : k + 3] = bytes(
                    [slot + ant * 10, slot + 100 + ant * 10, 0]
                )
        self.power(True)
        self.freq(7140)
        self.ptt = 0
        self.link = True
        self.n = 0
        self.trace = deque(maxlen=100)
        self.scope = Capture()
        from types import SimpleNamespace

        self.board = SimpleNamespace(vout=0, amps=0, live=True)
        from connectors import Connectors

        self.io = Connectors(self)
        self.time = 0

    def note(self, text):
        print(text, flush=True)

    def send(self, data):
        self.m.rx[1].extend(data)

    def freq(self, khz):
        self.m.c.put(SIM + 4, khz)

    def power(self, good):
        self.p.c.put(SIM, int(good))

    def key(self, k):
        self.m.c.put(SIM + 8, k)

    def enable(self, on):
        self.m.c.put(SIM + 16, int(on))

    def setptt(self, on):
        self.ptt = int(on)
        self.p.port[5] = 0 if on else 4096

    def run(self, ms):
        for _ in range(ms):
            self.advance(18000, self.link)
            self.time += 0.5
            self.n += 1
            self.trace.append(
                (
                    self.n,
                    self.time,
                    self.m.c.get(0x110),
                    self.p.c.get(0x110),
                    0,
                    0,
                    0,
                    0,
                    1,
                    1,
                )
            )
            if self.scope:
                self.scope.sample(self)
            self.advance(18000, self.link)
            self.time += 0.5
            if self.scope:
                self.scope.sample(self)
        return self.m.state, self.p.state


def demo(model):
    b = Bench(model)

    def step(label, ms):
        states = b.run(ms)
        print(
            f"{b.time:5.0f} ms  {label:16} {states[0]:12} {states[1]:12} {b.m.i2c.decode()}"
        )

    step("startup", 80)
    b.enable(True)
    b.setptt(True)
    step("PTT", 10)
    b.freq(7160)
    step("7160 kHz", 55)
    b.freq(14200)
    step("14200 kHz", 70)
    b.setptt(False)
    b.key(4)
    step("ANT2", 60)
    b.key(0)
    b.link = False
    step("SPI cut", 3)
    b.scope.export(ROOT / "build" / f"{model}-trace.csv")
    (ROOT / "build" / f"{model}-fault.ppm").write_bytes(picture(b.m))
    return b


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, default="small")
    parser.add_argument("--panel", action="store_true")
    parser.add_argument(
        "--serve", action="store_true", help="LAB bridge on 127.0.0.1:17332"
    )
    parser.add_argument(
        "--spi-loss",
        action="store_true",
        help="cut the simulated SPI link after boot in --serve mode",
    )
    opts = parser.parse_args()
    if opts.spi_loss and not opts.serve:
        parser.error("--spi-loss requires --serve")
    build()
    if opts.serve:
        from bridge import Bridge

        b = Bench(opts.model)
        b.run(80)
        if opts.spi_loss:
            b.link = False
        bridge = Bridge(17332)
        try:
            while True:
                bridge.poll(b)
                b.run(1)
        except KeyboardInterrupt:
            pass
        finally:
            bridge.close()
    elif opts.panel:
        from controls import launch

        launch(opts.model)
    else:
        demo(opts.model)
