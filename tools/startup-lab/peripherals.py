"""Isolated selected-routine peripheral lab, June 2026 V3. No host device access."""

from matrix import *
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from collections import deque
import json


class Board:
    def __init__(self, c):
        self.c = c
        self.rx = [deque(), deque()]
        self.tx = [bytearray(), bytearray()]
        self.adc = [0] * 16
        self.port = {}
        self.overrides = {}
        self.lines = {}
        self.mirror_gate = False
        self.lcd = bytearray(65536)
        self.cmd = {}
        self.args = []
        self.pointer = 0
        self.writes = 0
        self.led = 0
        self.spi = deque()
        self.partner = None
        if getattr(c, "native_mmio", False):
            from fast_blocks import attach_io
            self.recent = attach_io(c.u, self.io)
            return
        c.u.hook_add(
            UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,
            self.io,
            begin=0x1F800000,
            end=0x1F8FFFFF,
        )

    def pins(self, port):
        mask, value = self.overrides.get(port, (0, 0))
        return (self.port.get(port, 0) & ~mask) | value

    def io(self, u, op, a, size, value, data):
        k = a - 0x1F800000
        read = op == UC_MEM_READ

        def reply(x):
            self.c.put(a, x & 0xFFFFFFFF)

        if k in [0x6010, 0x6210, 0x6030, 0x6230] and read:
            q = self.rx[(k >> 9) & 1]
            reply(int(bool(q)) if k & 0xFF == 16 else (q.popleft() if q else 0))
        if k in [0x6020, 0x6220] and not read:
            self.tx[(k >> 9) & 1].append(value & 255)
        if k == 0x5A10 and read:
            reply(8 | int(bool(self.spi)))
        if k == 0x5A20:
            if read:
                reply(self.spi.popleft() if self.spi else 0)
            elif self.partner:
                self.partner.spi.append(value)
        if k == 0x9008 and value & 2 and not read:
            channel = (self.c.get(0x1F809040) >> 16) & 15
            self.c.put(0x1F809070, self.adc[channel])
            self.c.put(0x1F809000, 0x8001)
        if k == 0x9004 and not read:
            self.c.put(0x1F809000, 0)
        if k in [0x81034, 0x81044] and not read:
            self.c.put(a - 4, self.c.get(a - 4) & ~value)
        if 0x86000 <= k < 0x861C0:
            port = (k - 0x86000) // 64
            reg = k % 64
            if read and reg == 16:
                reply(self.pins(port))
            if not read and 16 <= reg < 48:
                v = self.lines.get(port, 0)
                self.lines[port] = {
                    0: value,
                    4: v & ~value,
                    8: v | value,
                    12: v ^ value,
                }[reg % 16] & 65535
                if self.mirror_gate and port == 3 and reg == 16:
                    self.c.put(0x1F8860E0, self.lines[3])
        if read and k == 0x7010:
            reply(0)
        if k == 0x7020 and not read:
            self.pm = value & 7
            self.led = value & 248
        if k == 0x7040:
            if read:
                reply(3)
            elif self.pm == 4:
                self.args.append(value & 255)
            elif self.pm == 5:
                self.cmd[value] = self.cmd.get(value, 0) + 1
                if value == 0x24 and len(self.args) >= 2:
                    self.pointer = self.args[-2] + 256 * self.args[-1]
                if value in (0xC0, 0xC4) and self.args:
                    self.lcd[self.pointer] = self.args[-1]
                    self.writes += 1
                    self.pointer = (self.pointer + int(value == 0xC0)) & 65535
                self.args.clear()

    def call(self, fn, a0=0, a1=0):
        for reg, val in [
            (UC_MIPS_REG_A0, a0),
            (UC_MIPS_REG_A1, a1),
            (UC_MIPS_REG_RA, BASE + 0x3F000),
        ]:
            self.c.u.reg_write(reg, val)
        self.c.run(fn, 0x3F000)
        return self.c.u.reg_read(UC_MIPS_REG_V0)

    def receive(self, packet):
        self.rx[1].extend(packet)
        self.c.put(0x1F881040, 512)
        self.c.run(0x2688, 0x282C)
        assert not self.rx[1]
        return self.call(0x1884)

    def drain(self, idx):
        for _ in range(400):
            if not self.c.u.mem_read([0x214, 0x20E][idx], 1)[0]:
                break
            if idx:
                self.c.put(0x1F881040, 1024)
                self.c.u.reg_write(UC_MIPS_REG_S1, 0xBF880000)
                self.c.run(0x282C, 0x2878)
            else:
                self.c.put(0x1F881030, 1 << 28)
                self.c.u.reg_write(UC_MIPS_REG_S1, 0xBF880000)
                self.c.run(0x2518, 0x2564)
        r = bytes(self.tx[idx])
        self.tx[idx].clear()
        return r

    def usb_lcd(self):
        event = self.receive(bytes.fromhex("5555555555018080"))
        assert event == 0x280
        self.c.u.reg_write(UC_MIPS_REG_V0, event)
        self.c.run(0x188D0, 0x1A4E0)
        packet = self.drain(1)

        assert (
            len(packet) == 371
            and packet[:8] == bytes.fromhex("aaaaaa6a0195fe01")
            and sum(packet[7:-2]) & 65535 == int.from_bytes(packet[-2:], "little")
        )
        return packet


if __name__ == "__main__":
    _, _, p = next(v for v in images(sys.argv[1]) if v[0] == 7)
    A, B = group(p, False), group(p, True)
    main, peer = [Board(CPU(buf, dis(buf))) for buf in [A, B]]
    main.partner = peer
    peer.partner = main
    for b, fn in [(main, 0x47C8), (peer, 0x3B00)]:
        for j in range(16):
            b.adc[j] = j * 67
            assert b.call(fn, j) == j * 67
    print("32 ADC conversions")
    for src, dst, fn in [(main, peer, 0x1C1FC), (peer, main, 0x5EFC)]:
        src.call(fn, 2, 0x12345678)
        assert dst.spi.popleft() == 0x12345678
    print("bidirectional SPI2")
    main.c.u.mem_write(0x5000, b"UART1")
    main.call(0x2910, 0xA0005000, 5)
    assert main.drain(0) == b"UART1"
    main.rx[0].extend(b"\x00\x01")
    main.c.put(0x1F881030, 1 << 27)
    main.c.run(0x2410, 0x2518)
    assert not main.rx[0]
    print("UART1 TX and RX FIFO")
    main.c.put(0x314, 1, 1)
    assert main.receive(bytes.fromhex("555555018081")) == 0
    assert main.receive(bytes.fromhex("55555501")) == 0
    assert main.receive(bytes.fromhex("8080")) == 0x280
    print("UART2 split RX and incorrect check byte")
    main.c.u.reg_write(UC_MIPS_REG_S1, 0xBF880000)
    main.c.run(0x2A04, 0x2A38)
    assert 3 in main.lines
    main.c.put(0x21E, 8, 1)
    main.c.run(0x2A04, 0x2A38)
    assert main.lines[3] & 1
    print("GPIO D phase 0 to 8")
    import emulator

    v = emulator.builds[7]
    for loc, val in v["ram"].items():
        main.c.put(int(loc), val, 1)
    for loc in v["stubs"]:
        if loc not in [0x4E78, 0x4E28, 0x4F0C]:
            main.c.stub(loc)
    main.c.put(0x314, 1, 1)
    main.c.put(0x2CE, 255, 1)
    main.call(0x50E0, 0)
    event = main.receive(bytes.fromhex("555555011111"))
    assert event == 0x111
    main.c.u.reg_write(UC_MIPS_REG_V0, event)
    try:
        main.c.run(0x188D0, 0x1A4E0)
    except Exception:
        print(main.writes, main.pm, main.pointer, main.cmd)
        raise
    print("LCD writes", main.writes)
    assert main.drain(1) == bytes.fromhex("aaaaaa011111")
    captures = []
    for mask in [248, 240, 232, 216, 184, 120, 248]:
        main.call(0x4F0C, mask)
        packet = main.usb_lcd()
        assert packet[8] == mask == main.led
        assert bytes(main.lcd[0xC80 : 0xC80 + 320]) == packet[9:329]
        text = [
            "".join(chr(c + 32) if c < 95 else "·" for c in packet[9 + j : 49 + j])
            for j in range(0, 320, 40)
        ]
        captures.append(
            dict(
                screen=text,
                flag=hex(mask),
                tune=not bool(mask & 64),
                checksum=packet[-2:].hex(),
            )
        )
        print("UART2 LCD", len(packet), hex(mask), "matched all 320 cells")
    assert main.writes
    Path("lcd.json").write_text(json.dumps(captures, indent=2))
    for key in [0x64, 0x65]:
        event = main.receive(b"\x55" * 5 + bytes([1, key, key]))
        assert event == 0x100 + key
        main.c.u.reg_write(UC_MIPS_REG_V0, event)
        main.c.run(0x188D0, 0x1A4E0)
        assert main.drain(1) == b"\xaa" * 3 + bytes([1, key, key])
        assert main.c.get(0x4C9) & 255 == (27 if key == 0x64 else 0)
        print("screen event", hex(key), "state", main.c.get(0x4C9) & 255)
    print("pass")
