"""Analyze CPU1 OC4 PWM and optionally render quiet local diagnostic beeps."""

import io, math, queue, threading, wave


class Buzzer:
    def __init__(self):
        self.pb = 72_000_000
        self.history = []
        self.start = None
        self.pitch = 0
        self.duty = 0
        self.listen = False
        self.player = None
        self.error = ""

    def sample(self, r):
        m = r.m
        self.pb = 72_000_000 >> ((m.c.get(0x1F80F000) >> 19) & 3)
        enabled = (
            r.board.live
            and bool(m.c.get(0x1F800800) & 32768)
            and m.c.get(0x1F803600) & 0x8007 == 0x8006
        )
        freq = 0
        duty = 0
        if enabled:
            period = (m.c.get(0x1F800820) & 65535) + 1
            duty = min(1, (m.c.get(0x1F803620) & 65535) / period)
            freq = (
                self.pb
                / period
                / [1, 2, 4, 8, 16, 32, 64, 256][(m.c.get(0x1F800800) >> 4) & 7]
                if 0 < duty < 1
                else 0
            )
        if (freq, duty) == (self.pitch, self.duty):
            return
        if self.pitch:
            e = (self.start, r.time, self.pitch, self.duty)
            self.history.append(e)
            if self.listen and 20 <= self.pitch < 18000:
                self.play(e)
        self.start = r.time if freq else None
        self.pitch = freq
        self.duty = duty
        r.note(f"OC4 {freq:.0f} Hz {duty:.0%}")

    def play(self, e):
        if not self.player:
            self.player = queue.Queue(8)
            threading.Thread(target=self.worker, daemon=True).start()
        if not self.player.full():
            self.player.put(e)

    def stop(self):
        self.listen = False
        if self.player:
            while not self.player.empty():
                try:
                    self.player.get_nowait()
                except queue.Empty:
                    break
            self.player.put_nowait(None)

    def worker(self):
        while True:
            e = self.player.get()
            if e is None:
                return
            if self.listen:
                try:
                    import winsound

                    f = io.BytesIO()
                    render(f, [e], e[0], min(e[1], e[0] + 2000))
                    winsound.PlaySound(
                        f.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT
                    )
                except Exception as ex:
                    self.error = str(ex)
                    self.listen = False

    def export(self, path, t):
        seq = self.history + (
            [(self.start, t, self.pitch, self.duty)] if self.pitch else []
        )
        if not seq:
            raise ValueError("No OC4 pulses recorded")
        render(str(path), seq, max(0, t - 60000), t)


def render(dest, seq, start, stop):
    rate = 48000
    with wave.open(dest, "wb") as w:
        w.setparams((1, 1, rate, 0, "NONE", "NONE"))
        pos = 0
        for a, b, hz, duty in seq:
            x = round((max(start, a) - start) * 48)
            y = round((min(stop, b) - start) * 48)
            if y <= x or not 20 <= hz < 18000:
                continue
            w.writeframesraw(bytes([128]) * (x - pos))
            w.writeframesraw(
                bytes(
                    128
                    + round(
                        10
                        * math.sin(math.pi * duty)
                        * min(1, j / 96, (y - x - j) / 96)
                        * math.sin(2 * math.pi * hz * j / rate)
                    )
                    for j in range(y - x)
                )
            )
            pos = y
        w.writeframes(bytes([128]) * max(0, round((stop - start) * 48) - pos))
