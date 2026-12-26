"""In-memory MIPS32 guest pair. No package, host transport or device boot code."""

import struct
from pathlib import Path

from flash import PAGE, PF, Pair, require
from lab import picture
from matrix import CPU
from peripherals import Board

START, IDLE, TICK, RECEIVE, DONE = 0x1000, 0x1100, 0x1200, 0x1300, 0x1600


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
        0x3C08BF80,
        0x34098000,
        0xAD095A00,
        jump(IDLE),
        0,
    )
    emit(IDLE, jump(IDLE), 0)
    # Increment tick, send a role-tagged heartbeat.
    emit(
        TICK,
        0x3C08BF80,
        0x8C090100,
        0x25290001,
        0xAC090100,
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
        0x3C0A0000 + 2 - side,
        0x016A5825,
        0x012B6026,
        0x2D8C0001,
        0xAC0C0108,
    ]
    if side == 0:
        ops += seek(3200)
        for c in b"PIC32 LINK ":
            ops += put(c)
        # '-' minus two when the peer matches.
        ops += [0x000C6040, 0x240D002D, 0x01AC6823, 0x240A0004, 0xAD0A7020, 0xAD0D7040]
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


class Demo:
    def __init__(self, pair):
        self.boards = [Board(CPU(b, None)) for b in upload(pair)]
        for board in self.boards:
            board.c.put(0x100, 0xDEADBEEF)
            board.c.run(START, IDLE)
            require(board.c.get(0x100) == 0, "reset failed")

    def tick(self, linked=True):
        # Host schedules a 1 ms interrupt in two phases, preserving idle context.
        for phase in (TICK, RECEIVE):
            for i, board in enumerate(self.boards):
                board.partner = self.boards[1 - i] if linked else None
                state = board.c.u.context_save()
                board.c.run(phase, DONE)
                board.c.u.context_restore(state)
        return [b.c.get(0x108) for b in self.boards]


if __name__ == "__main__":
    demo = Demo(Pair())
    for k in range(1, 101):
        result = demo.tick(not 40 <= k < 60)
        if k in (1, 40, 60, 100):
            print(k, result, bytes(demo.boards[0].lcd[3200:3212]))
            Path(f"heartbeat-{k}.ppm").write_bytes(picture(demo.boards[0]))
