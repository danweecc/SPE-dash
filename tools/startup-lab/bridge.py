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

    def poll(self, r):
        if not self.client:
            try:
                self.client, _ = self.server.accept()
            except BlockingIOError:
                return
            self.client.setblocking(False)
            self.pos = len(r.m.tx[1])
        if not r.io.online or not r.board.live:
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
                    r.send(data)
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
        self.client = None
        self.pending.clear()

    def close(self):
        self.drop()
        self.server.close()
