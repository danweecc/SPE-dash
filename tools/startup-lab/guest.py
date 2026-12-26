"""In-memory MIPS32 guest pair. No package, host transport or device boot code."""

import struct
from collections import Counter
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_SP

from continuous import BASE, PC, Chip
from flash import PAGE, PF, Pair, require
from fw import dis
from lab import picture
from matrix import CPU
from peripherals import Board

START, IDLE, TICK, RECEIVE, DONE = 0x1000, 0x1100, 0x1200, 0x1300, 0x1600


HALF = 18000
VECTOR = 0x200
HANDLER = 0x1140


def image(side):
    buf = bytearray([255]) * (2 * PAGE)

    def emit(at, *ops):
        struct.pack_into(f"<{len(ops)}I", buf, at, *ops)

    def jump(target):
        return 0x08000000 | (0x1D000000 + target) >> 2

    def lcd(byte, command=False):
        # t0 points at the peripheral window. PMP address 4=data, 5=command.
        return [0x240A0004 + int(command), 0xAD0A7020, 0x240A0000 + byte, 0xAD0A7040]

    def seek(at):
        return lcd(at & 255) + lcd(at >> 8) + lcd(0x24, True)

    def put(byte):
        return lcd(byte) + lcd(0xC0, True)

    # Initialize stack, tick counter, last received word and SPI2.
    emit(
        START,
        0x3C1DA000,
        0x37BD7000,
        0xAC000100,
        0xAC000104,
        0xAC000108,
        0xAC000110,  # successive valid samples, saturated at three
        0xAC000114,  # link state
        0xAC00010C,  # zero phase
        0x3C08BF80,
        0x34098000,
        0xAD095A00,
        0x3C099D00,
        0x40897801,  # EBase
        0x3C08BF88,
        0x2409000C,
        0xAD091090,  # IPC0 priority 3
        0x24090001,
        0xAD091060,  # IEC0
        0x40804800,
        0x24090000 + HALF,
        0x40895800,  # Count and Compare
        0x24090001,
        0x40896000,  # Status.IE
        jump(IDLE),
        0,
    )
    emit(IDLE, jump(IDLE), 0)
    emit(VECTOR, jump(HANDLER), 0)
    # Vector 0 acknowledges IFS0, rearms Compare, toggles phase and
    # dispatches the transfer. Using current Count permits late service.
    emit(
        HANDLER,
        0x3C08BF88,
        0x24090001,
        0xAD091034,
        0x40094800,
        0x25290000 + HALF,
        0x40895800,
        0x8C09010C,
        0x392A0001,
        0xAC0A010C,
        0x15200003,
        0,
        jump(TICK),
        0,
        jump(RECEIVE),
        0,
    )
    emit(DONE, 0x42000018, 0)
    # Increment tick, send a role-tagged heartbeat.
    emit(
        TICK,
        0x3C08BF80,
        0x8C090100,
        0x25290001,
        0xAC090100,
        0x3129FFFF,  # low half is sequence, high half is role
        0x3C0A0000 + side + 1,
        0x012A5825,
        0xAD0B5A20,
        jump(DONE),
        0,
    )
    # Check the other role and current sequence number. Show +/- on CPU1.
    ops = [
        0x3C08BF80,
        0x8D095A20,
        0xAC090104,
        0x8C0B0100,
        0x316BFFFF,
        0x3C0A0000 + 2 - side,
        0x016A5825,
        0x012B6026,
        0x2D8C0001,
        0xAC0C0108,
        # Healthy sample increments a saturating streak. Any bad word
        # clears the streak immediately. State 0 boot, 1 checking, 2 ready, 3 lost.
        0x8C0D0110,  # lw t5,0x110(zero)
        0x2DAE0003,  # sltiu t6,t5,3
        0x01AE6821,  # addu t5,t5,t6
        0x000C680A,  # movz t5,zero,t4
        0xAC0D0110,
        0x2DAE0003,  # still qualifying?
        0x240F0002,
        0x01EE7823,  # subu t7,t7,t6
        0x240E0003,
        0x01CC780A,  # movz t7,t6,t4
        0xAC0F0114,
    ]
    if side == 0:
        ops += seek(3200)
        for c in b"PIC32 LINK ":
            ops += put(c - 32)
        # '-' minus two when the peer matches.
        ops += [0x000C6040, 0x240D000D, 0x01AC6823, 0x240A0004, 0xAD0A7020, 0xAD0D7040]
        ops += lcd(0xC0, True)
    require(RECEIVE + 4 * (len(ops) + 2) <= DONE, "guest overflow")
    emit(RECEIVE, *ops, jump(DONE), 0)
    return bytes(buf)


def upload(pair, interrupt=False):
    target = tuple(map(image, (0, 1)))
    for side, c in enumerate(pair.chips):
        for off in (0, PAGE):
            c.erase(PF + off)
            if interrupt and side == 1 and off == PAGE:
                pair.verify(target)
                raise AssertionError("incomplete update accepted")
            c.write(PF + off, target[side][off : off + PAGE])
    pair.verify(target)
    return tuple(bytes(c.pf[: 2 * PAGE]) for c in pair.chips)


class Guest(Chip):
    """Fixed guest images only. Share Chip.step, CP0 semantics and IRQ dispatch."""

    def __init__(self, buf, side, *, startup_budget=500):
        Board.__init__(self, CPU(buf, None))
        self.u = self.c.u
        self.backend = "python"
        self.io_words = self.irq_context = None
        self.peer = side
        self.now = 0
        self.cp = Counter()
        self.irqs = Counter()
        self.active = False
        self.u.reg_write(UC_MIPS_REG_SP, 0)
        self.u.reg_write(PC, BASE + START)
        for off, ins in dis(buf).items():
            op = ins.split()[0]
            if op in ("mfc0", "mtc0", "eret"):
                word = int.from_bytes(buf[off : off + 4], "little")
                self.u.mem_write(PF + off, bytes(4))
                self.u.hook_add(
                    UC_HOOK_CODE, self.special, (op, word), BASE + off, BASE + off
                )
        self.c.put(0x100, 0xDEADBEEF)
        self.execute(startup_budget)
        require(
            self.c.get(0x100) == 0 and self.u.reg_read(PC) == BASE + IDLE,
            "startup failed",
        )

    @property
    def link_state(self):
        return ("boot", "checking", "ready", "lost")[self.c.get(0x114)]

    def io(self, u, op, a, size, value, data):
        # Direct paired SPI transport. Shared Board handles PMP and IFS0CLR.
        Board.io(self, u, op, a, size, value, data)

    def execute(self, budget):
        pc = self.u.reg_read(PC)
        if pc != BASE + IDLE:
            self.u.emu_start(pc, BASE + IDLE, count=budget)
            if not self.active:
                require(
                    self.u.reg_read(PC) == BASE + IDLE, "unexpected foreground stall"
                )


class Demo:
    def __init__(self, pair):
        self.boards = [Guest(b, i) for i, b in enumerate(upload(pair))]

    def advance(self, counts, linked=True):
        require(
            isinstance(counts, int) and counts >= 0, "expected positive Count units"
        )
        for i, board in enumerate(self.boards):
            board.partner = self.boards[1 - i] if linked else None
        while counts:
            # Advance to the nearest Compare match on either board.
            delta = min(
                [counts, HALF]
                + [(b.cp[11, 0] - b.cp[9, 0]) % 2**32 or 2**32 for b in self.boards]
            )
            for board in self.boards:
                board.step(delta)
            counts -= delta

    def tick(self, linked=True):
        self.advance(36000, linked)
        return [b.c.get(0x108) for b in self.boards]


if __name__ == "__main__":
    demo = Demo(Pair())
    for k in range(1, 101):
        result = demo.tick(not 40 <= k < 60)
        if k in (1, 3, 40, 60, 62, 100):
            print(
                k, result, demo.boards[0].screen()[0].strip(), demo.boards[0].link_state
            )
            Path(f"heartbeat-{k}.ppm").write_bytes(picture(demo.boards[0]))
