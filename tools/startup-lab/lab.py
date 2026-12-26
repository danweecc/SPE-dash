"""Local dual PIC32 front panel and instrumented SPI2 bus."""

from connectors import Connectors
from continuous import Chip, IO, PC, BASE, UC_MEM_READ, package
from unicorn import UC_HOOK_CODE, UC_MEM_WRITE
from unicorn.mips_const import UC_MIPS_REG_T6, UC_MIPS_REG_A1
from pathlib import Path
from collections import deque, Counter
import csv

KEYS = "INPUT BAND− BAND+ ANT L− L+ C− C+ TUNE OFF POWER DISPLAY OPERATE CAT ◀ ▶ SET".split()
font = Path(__file__).with_name("spe-font.bin").read_bytes()
pixels = [
    b"".join(
        bytes.fromhex("112e29" if n >> i & 1 else "cbe6c3") for i in range(5, -1, -1)
    )
    for n in range(64)
]


def picture(m):
    return b"P6\n240 64\n255\n" + b"".join(
        pixels[(font[m.lcd[3200 + j] * 8 + y] ^ (63 if m.lcd[j] == 5 else 0)) & 63]
        for row in range(8)
        for y in range(8)
        for j in range(row * 40, row * 40 + 40)
    )


def decode(w):
    t = w >> 26
    v = w & 0x3FFFFFF
    if not w:
        return "idle"
    if t in (1, 2, 3):
        return f"pair {t}   {v&1023} / {v>>16&1023}"
    if t in (5, 6):
        return f"CAT {t-4}   {v&0xffffff} kHz"
    if t == 7:
        return f"IC {v&15:04b}   /G15 {v>>4&1}"
    if t == 16:
        return ["release", "PTT 1", "PTT 2", "reserved"][v & 3]
    if t in (33, 34):
        return f"input {t-32}    {v&255:02X}  {v>>8&127:02X}  {v>>16&255:02X}  b15={v>>15&1}"
    if t == 35:
        return f"IN{1+(v&1)}  P{v>>4&3} OP{v>>6&1}  B{v>>8&15}/{v>>12&15}  {v>>16&255}C"
    if t == 50:
        return f"table    {v&255} / {v>>8&255}"
    return {4: "scalar", 48: "GPIO request", 53: "service"}.get(
        t, "unknown"
    ) + f" {v:X}"


def remote_slot(buf):
    """Locate CPU1's type 07 bit 4 mirror in the catalogued images."""
    import struct
    for off in (0x20c0, 0x1f14):
        if len(buf) < off + 32:
            continue
        words = struct.unpack_from("<8I", buf, off)
        # EXT reg, source, 4, 1 followed by SB reg, offset(gp).
        if words[0] & 0xfc00ffff != 0x7c000100:
            continue
        reg = (words[0] >> 16) & 31
        for word in words[5:]:
            if word >> 16 == (0xa380 | reg):
                return (0x8170 + word) & 0xffff
    return None


def display_policy(buf):
    """Locate the keypad scanner's DISPLAY hold flag and encoded key in CPU1."""
    # Within the catalogued scanner, an LBU from GP immediately precedes
    # XORI ...,12. Four instructions later ADDIU selects 4C or 8C.
    import struct
    words = struct.unpack_from("<6144I", buf)
    hits = []
    for j in range(1, len(words) - 4):
        if (words[j] & 0xFC00FFFF) != 0x3800000C:
            continue
        load, key = words[j-1], words[j+4]
        if load >> 21 != 0x49C or key >> 21 != 0x120:  # LBU from gp, ADDIU from zero
            continue
        code = key & 0xFFFF
        if code in (0x4C, 0x8C):
            offset = struct.unpack_from("<h", buf, 4*(j-1))[0]
            hits.append((offset, 650 if code == 0x4C else 1150))
    if len(hits) != 1:
        raise ValueError("Ambiguous DISPLAY scanner profile")
    return hits[0]


class Device(Chip):
    def __init__(self, b, i):
        self.key = None
        self.origin = 0
        self.count = 0
        self.adcounts = Counter()
        self.pots = [None, None]
        self.spi1 = deque(maxlen=256)
        super().__init__(b, i)
        if not i:
            from unicorn.mips_const import UC_MIPS_REG_T2

            self.remote_slot = remote_slot(b)
            self.last_remote = self.read_remote = None
            self.display_policy = display_policy(b)
            slot = self.spec["lat"][0]
            assert int.from_bytes(b[slot - 4 : slot], "little") == 0x03E00008
            w = int.from_bytes(b[slot : slot + 4], "little")
            assert w & 0xFFE0FFFF == 0xACA061A0
            self.latreg = {10: UC_MIPS_REG_T2, 14: UC_MIPS_REG_T6}[(w >> 16) & 31]
            # Apply LATG store immediately before JR to avoid Unicorn MMIO delay-slot bug.
            self.u.mem_write(0x1D000000 + slot, bytes(4))
            self.u.hook_add(
                UC_HOOK_CODE, self.latg, begin=BASE + slot - 4, end=BASE + slot - 4
            )

    def step(self, delta):
        if self.backend != "native":
            return super().step(delta)
        self.prepare_io()
        try:
            super().step(delta)
        finally:
            self.finish_io()

    def prepare_io(self):
        # The paired scheduler delivers SPI words and sets ADC inputs only
        # between steps. Preserve Python hooks for custom ADC providers, linked
        # boards and multiword queues. Sync diagnostics even on a failed step.
        s = self.recent
        if type(self.adc) is list and len(self.adc) == 16:
            s.adc[:] = self.adc
            s.adc_enabled = 1
        if self.partner is None and len(self.spi) <= 1:
            s.spi_mode = 1 + bool(self.spi)
            if self.spi:
                s.spi_word = self.spi[0]
        s.control = self.pm | self.led
        s.panel = 1

    def drain_lcd(self):
        s = self.recent
        self.args[:] = s.args[:s.nargs]
        self.pointer = s.cursor
        self.writes += s.writes
        for key in s.keys[:s.touched]:
            self.cmd[key] = self.cmd.get(key, 0) + s.commands[key]
            s.commands[key] = 0
        s.touched = s.writes = s.dirty_lcd = 0

    def drain_bus(self):
        s = self.recent
        for v in s.stream[:s.used]:
            if v == 256:
                self.bus[0] = []
            else:
                self.bus[0].append(v)
                self.i2c.write(self.now, self.bus[0])
        s.used = 0

    def drain_lines(self):
        s = self.recent
        if s.dirty & 1:
            self.lines[1] = s.line_b
        if s.dirty & 2:
            self.lines[3] = s.line_d
        s.dirty = 0

    def finish_io(self):
        s = self.recent
        if s.fast:
            s.fast = 0
            if s.dirty_lcd:
                self.drain_lcd()
            if s.dirty:
                self.drain_lines()
            if s.used:
                self.drain_bus()
            if s.tx_count:
                self.origin = s.tx_pc - BASE
                self.count += s.tx_count
                self.latch = s.tx_word
                if self.peer:
                    self.pending = s.tx_word
                s.tx_count = 0
        self.pm, self.led = s.control & 7, s.control & 248
        s.panel = s.spi_mode = s.adc_enabled = 0
        if s.consumed:
            word = self.spi.popleft()
            if not self.peer and word >> 26 == 7:
                self.read_remote = self.last_remote
            s.consumed = 0
        mask = s.changed
        if mask:
            counts = s.samples
            while mask:
                ch = mask.bit_length() - 1
                self.adcounts[ch] += counts[ch]
                self.samples += counts[ch]
                counts[ch] = 0
                mask ^= 1 << ch
            s.changed = 0

    def latg(self, u, *args):
        a = (u.reg_read(UC_MIPS_REG_A1) + 0x61A0) & 0x1FFFFFFF
        assert a == IO + 0x861A0
        v = u.reg_read(self.latreg)
        self.io(u, UC_MEM_WRITE, a, 4, v, None)
        self.c.put(a, v)

    def io(self, u, op, a, size, value, data):
        k = a - IO
        if data is True and self.recent.fast:
            if 0x5000 <= k < 0x5100 and self.recent.used:
                self.drain_bus()
            if 0x86000 <= k < 0x861c0 and self.recent.dirty:
                self.drain_lines()
        # Mapped SFR hot paths. These are the same single-access effects as
        # Chip.io + Board.io. Keep diagnostic ordering and never batch polls.
        words = self.io_words
        if words is not None:
            if op == UC_MEM_READ:
                if k == 0x5000:
                    self.recent.append(("0x5000", "R"))
                    words[0x5000 >> 2] &= 0xffffffe0
                    return
                if k == 0x5010:
                    self.recent.append(("0x5010", "R"))
                    return
                if k in (0x9000, 0x9070, 0x81040, 0x81030, 0x860e0):
                    self.recent.append((hex(k), "R"))
                    return
            elif k in (0x81034, 0x81044, 0x81074, 0x81104, 0x5a04):
                self.recent.append((hex(k), hex(value)))
                words[(k-4) >> 2] &= ~value
                return
            elif k == 0x9004:
                self.recent.append(("0x9004", hex(value)))
                words[0x9000 >> 2] = 0
                return
            elif k == 0x9008:
                if data is not True:
                    self.recent.append(("0x9008", hex(value)))
                if value & 2:
                    channel = (words[0x9040 >> 2] >> 16) & 15
                    self.adcounts[channel] += 1
                    self.samples += 1
                    words[0x9070 >> 2] = self.adc[channel] & 0xffffffff
                    words[0x9000 >> 2] = 0x8001
                else:
                    words[0x9000 >> 2] |= value & 0xffffffff
                return
        if data is True and op == UC_MEM_WRITE:
            if k == 0x7040 and self.recent.panel:
                if self.recent.fast and self.recent.lcd:
                    # Oversize command or argument list. Stay delegated this run.
                    self.drain_lcd()
                    self.recent.lcd = None
                self.pm = self.recent.control & 7
                if self.pm == 4:
                    self.args.append(value & 255)
                    return
            if k == 0x5050:
                self.bus[0].append(value)
                self.i2c.write(self.now, self.bus[0])
                return
            if k == 0x5008:
                words[0x5000 >> 2] |= value & 0xffffffff
                if value & 7:
                    self.bus[0] = []
                return
            if k in (0x860e0, 0x86050, 0x860d0):
                self.lines[(k - 0x86000) >> 6] = value & 65535
                if k == 0x860d0 and self.mirror_gate:
                    words[0x860e0 >> 2] = value & 65535
                return
        # Inspect SPI2BUF before the peripheral consumes the queued word.
        if (k == 0x5A20 and op == UC_MEM_READ and not self.peer
                and self.spi and self.spi[0] >> 26 == 7):
            self.read_remote = self.last_remote
        if k == 0x86050 and op == UC_MEM_READ and self.key:
            rows = self.key if isinstance(self.key, list) else [self.key]
            self.port[1] = 0x7C00
            for row, mask in rows:
                if self.c.get(IO + 0x860E0) & 0x3C00 == 0x3C00 ^ (0x400 << row):
                    self.port[1] &= mask << 10
        if op != UC_MEM_READ:
            if k == 0x5820 and not self.peer:
                self.spi1.append(
                    (self.now / 36000, u.reg_read(PC) - BASE, value & 65535)
                )
                if value >> 12 == 1:
                    for j in range(2):
                        if value & (256 << j):
                            self.pots[j] = value & 255
            if k == 0x5A20:
                self.origin = u.reg_read(PC) - BASE
                self.count += 1
            if k == 0x9008 and value & 2:
                self.adcounts[self.c.get(IO + 0x9040) >> 16 & 15] += 1
        super().io(u, op, a, size, value, data)


class SpiRestart:
    """Passive timing for the most recent application reset, in model ticks."""

    def __init__(self, cpu, start):
        self.cpu, self.start = cpu, start
        self.clock = self.report = self.read = self.match = None

    def mark(self, rig, field):
        elapsed = rig.time - self.start
        setattr(self, field, elapsed)
        rig.note(f"Reset {self.cpu} SPI2 {field} +{elapsed:g}")

    def summary(self):
        def delay(value):
            return "waiting" if value is None else f"+{value:g}"

        return (f"Reset {self.cpu} at {self.start:g}   clock {delay(self.clock)}"
                f"   RX 07 {delay(self.report)}   read {delay(self.read)}   RAM agrees {delay(self.match)}")


class Rig:
    def __init__(self, path, ee=None, delta=18000):
        a, b = path if isinstance(path, tuple) else package(path)
        keybase = a.index(bytes.fromhex("00380034002c001c")) + 104
        self.m, self.p = Device(a, 0), Device(b, 1)
        self.keys = {
            a[keybase - 32 * j + i] & 31: (j, i)
            for j in range(4)
            for i in range(32)
            if a[keybase - 32 * j + i]
        }
        self.full_matrix = set(self.keys) == set(range(1, 18))
        self.delta = delta
        if ee is not None:
            if len(ee) not in (65536, 262144):
                raise ValueError("Expected 64 or 256 KiB EEPROM")
            self.m.ee[:len(ee)] = ee
        self.release = 0
        self.observer = self.heat = None
        self.plant = None
        self.link = True
        self.trace = deque(maxlen=120000)
        self.notes = []
        self.stats = Counter()
        self.lost = 0
        self.ptt = 0
        self.io = Connectors(self)
        from motherboard import Motherboard

        self.board = Motherboard(self)
        self.images = (a, b)
        self.flash = None
        self.elapsed = 0
        from buzzer import Buzzer

        self.buzzer = Buzzer()
        self.n = 0
        self.spi_restart = None

    def reset_cpu(self, i):
        if self.observer:self.observer.reset()
        old = (self.m, self.p)[i]
        chip = Device(self.images[i], i)
        if self.flash:
            from flash import PF

            chip.u.mem_map(PF + 0x40000, 0x40000)
            n = len(self.images[i])
            chip.u.mem_write(PF + n, bytes(self.flash.chips[i].pf[n:]))
            chip.u.mem_protect(PF, 0x80000, 5)
        chip.adc[:] = old.adc
        if i:
            self.p = chip
            self.setptt(self.ptt)
        else:
            chip.ee[:] = old.ee
            self.m = chip
        self.io.refresh()
        # Keep the previous CPU1 observation on a peer reset, but never
        # count it as evidence that the restarted peer has reported.
        self.spi_restart = SpiRestart("MP"[i], self.time)
        self.board.record(("Main", "Peer")[i] + " app reset")

    @property
    def time(self):
        return self.elapsed / 36000

    def note(self, text):
        self.notes.append((self.time, text))

    def key_duration(self, k):
        if k == 12:
            from unicorn.mips_const import UC_MIPS_REG_GP
            offset, extended = self.m.display_policy
            flag = (self.m.u.reg_read(UC_MIPS_REG_GP) + offset) & 65535
            if self.m.u.mem_read(flag, 1)[0] & 1:
                return extended
        return 1150 if k == 10 else 125

    def press(self, k, *, hold=None):
        """Let the scanner decode real contact closures. Override ticks for timing tests."""
        self.press_contacts((k,), self.key_duration(k) if hold is None else hold)

    def press_contacts(self, keys, hold):
        if not self.board.live:
            return
        if self.m.key:
            raise ValueError("Key still pressed")
        if not keys or not isinstance(hold, int) or hold <= 0:
            raise ValueError("Select contacts and a positive integer hold in ticks")
        contacts = [self.keys[k] for k in keys]
        self.m.key = contacts[0] if len(contacts) == 1 else contacts
        self.release = self.time + hold
        self.note("matrix " + " + ".join(KEYS[k-1] for k in keys))

    def send(self, packet, ch=1, peer=False):
        if not self.board.live:
            return
        if not peer and ch == 1 and not self.io.online:
            self.note("USB blocked")
            return
        c = self.p if peer else self.m
        c.rx[ch].extend(packet)
        c.flag(0x81040 if ch else 0x81030, 512 if ch else 1 << 27)
        self.note(("peer" if peer else "main") + f" UART{ch+1} " + packet.hex())

    def command(self, k):
        self.send(b"\x55" * 5 + bytes([1, k, k]))

    def setptt(self, v):
        self.ptt = v
        for port, bit, mask in [(5, 4096, 1), (3, 16384, 2)]:
            old = self.p.port.get(port, 0)
            self.p.port[port] = old & ~bit if v & mask else old | bit
        self.note(f"PTT {v}")

    def step(self):
        # A negative calibration can put two Compare events in a 18000-count
        # slice. Split only at the possible collision, before gate integration.
        delta = self.delta
        if delta == 18000 and any(
            0 < ((c.cp[11, 0] - c.cp[9, 0]) & 0xffffffff) <= 20
            for c in (self.m, self.p)
        ):
            self.delta = 9000
            try:
                self._slice()
                self._slice()
            finally:
                self.delta = delta
        else:
            self._slice()

    def _slice(self):
        self._execute_slice()
        if getattr(self, "scope", None):
            self.scope.sample(self)

    _parallel = None

    def cores(self, parallel=False):
        """C timer, arbitration, ISR and foreground execution, offline only."""
        from core_loop import cores
        return cores(self, parallel)

    def parallel(self):
        """Opt in for the lifetime of a with block on the owning thread."""
        from parallel_pair import parallel
        return parallel(self)

    def _execute_slice(self):
        if self.io.timers or self.io.sequence:
            self.io.tick()
        if not self.board.step():
            if self.board.contacts:
                self.board.contacts.advance(self.time)
            self.buzzer.sample(self)
            self.elapsed += self.delta
            return
        m, p = self.m, self.p
        if m.key and self.time >= self.release:
            m.key = None
            m.port[1] = 0x7C00
        if self.plant:
            self.plant.update(self)
        else:
            m.mirror_gate = m.ic1_after = False
            if self.board.pa_model:
                self.board.pa_model.inject(self.board)
        if self.heat:self.heat.inject(self)
        if self._parallel is None:
            m.step(self.delta)
            p.step(self.delta)
        else:
            self._parallel(self.delta)
        self.elapsed += self.delta
        self.buzzer.sample(self)
        if self.observer:self.observer.sample(self)
        restart = self.spi_restart
        if p.pending is not None:
            if restart and restart.clock is None:
                restart.mark(self, "clock")
            self.n += 1
            a, b = m.latch, p.pending
            if a >> 26 == 35 and self.link:
                self.board.power_index = (a >> 4) & 3
            enabled = [self.link and bool(c.c.get(IO + 0x5A00) & 32768) for c in (m, p)]
            self.trace.append(
                (
                    self.n,
                    self.time,
                    a,
                    b,
                    m.origin,
                    p.origin,
                    m.count,
                    p.count,
                    *enabled,
                )
            )
            if enabled[0] and b >> 26 == 7:
                m.last_remote = (self.time, (b >> 4) & 1)
                if restart and restart.report is None:
                    restart.mark(self, "report")
            for c, v, on in zip((m, p), (b, a), enabled):
                if on:
                    self.stats[c.peer, v >> 26] += 1
                    if c.spi:
                        self.lost += 1
                    c.spi.clear()
                    c.spi.append(v)
                    c.flag(0x81040, 128)
            m.count = p.count = 0
            p.pending = None

        if (restart and restart.read is None and m.read_remote is not None
                and m.read_remote[0] > restart.start):
            restart.mark(self, "read")
        if (restart and restart.report is not None and restart.match is None
                and m.remote_slot is not None
                and m.u.mem_read(m.remote_slot, 1)[0] == m.last_remote[1]):
            restart.mark(self, "match")

    def remote_status(self):
        """Inverted pin, last received report, age and CPU1 RAM."""
        pin = int(not (self.p.pins(6) & 0x8000))
        slot = self.m.remote_slot
        ram = None if slot is None else self.m.u.mem_read(slot, 1)[0]
        if self.m.last_remote is None:
            return pin, None, None, ram
        t, bit = self.m.last_remote
        return pin, bit, self.time - t, ram

    def advance(self, until):
        while self.time < until:
            self.step()

    def export(self, path):
        with open(path, "w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(
                "seq time main_tx peer_tx main_pc peer_pc main_loads peer_loads main_RX peer_RX main_type peer_type main_meaning peer_meaning".split()
            )
            for i, t, a, b, x, y, l, q, r, s in self.trace:
                w.writerow(
                    [
                        i,
                        t,
                        f"{a:08X}",
                        f"{b:08X}",
                        hex(x),
                        hex(y),
                        l,
                        q,
                        int(r),
                        int(s),
                        a >> 26,
                        b >> 26,
                        decode(a),
                        decode(b),
                    ]
                )
        with open(str(path) + ".events.csv", "w", newline="", encoding="utf8") as f:
            csv.writer(f).writerows([["time", "input"], *self.notes])
