"""One local virtual UART client. No outgoing connections or serial devices."""

import socket


class Bridge:
    def __init__(self, port):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", port))
        self.server.listen(1)
        self.server.setblocking(False)
        self.client = None
        self.pending = bytearray()
        self.incoming = bytearray()
        self.mode = None
        self.rig = None

    def consume(self, r, data):
        self.incoming.extend(data)
        b = self.incoming
        if self.mode is None:
            magic = b"SPELAB1\n"
            if len(b) < len(magic) and magic.startswith(b):
                return
            if b.startswith(magic):
                del b[: len(magic)]
                self.mode = "lab"
                self.pending.extend(b"LAB1")
            else:
                self.mode = "raw"
        if self.mode == "raw":
            if b:
                r.send(bytes(b))
            b.clear()
            return
        while len(b) >= 2:
            tag, n = b[:2]
            if len(b) < n + 2:
                return
            body = bytes(b[2 : n + 2])
            del b[: n + 2]
            if tag == 1:
                if r.board.live:
                    r.send(body)
            elif tag in (2, 3) and body in (b"\0", b"\1"):
                r.io.set(tag, bool(body[0]))
            else:
                raise ConnectionError("bad LAB frame")

    def poll(self, r):
        if not self.client:
            try:
                self.client, _ = self.server.accept()
            except BlockingIOError:
                return
            self.client.setblocking(False)
            self.rig = r
            self.cpu = r.m
            self.pos = len(r.m.tx[1])
        if r.m is not self.cpu:
            self.cpu = r.m
            self.pos = 0
            self.pending.clear()
        if not r.io.online or (self.mode == "raw" and not r.board.live):
            self.drop()
            return
        try:
            if len(r.m.rx[1]) < 8:
                try:
                    data = self.client.recv(16)
                except BlockingIOError:
                    data = None
                if data == b"":
                    self.drop()
                    return
                if data:
                    self.consume(r, data)
            self.pending.extend(r.m.tx[1][self.pos :])
            self.pos = len(r.m.tx[1])
            if self.pending:
                n = self.client.send(self.pending)
                del self.pending[:n]
        except BlockingIOError:
            pass
        except OSError:
            self.drop()

    def drop(self):
        if self.client:
            self.client.close()
        if self.rig and self.mode == "lab":
            for line in (2, 3):
                self.rig.io.set(line, False)
        self.rig = None
        self.mode = None
        self.incoming.clear()
        self.client = None
        self.pending.clear()

    def close(self):
        self.drop()
        self.server.close()
