"""Run the production menu survey over a private LAB2 loopback."""

import argparse
import json
import os
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bridge import Bridge
from core_matrix import jobs
from rx28 import configured


def test(job, identity, server):
    r = configured(job, identity=identity)
    with r.cores():
        r.advance(2100)
        if "CAT NONE" in "".join(r.m.screen()):
            r.advance(10000)
    print(job[:2], identity, r.m.screen()[1], flush=True)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        bridge = Bridge(17332)
        proc = subprocess.Popen(
            [
                str(server.resolve()),
                "--config",
                str(Path(tmp) / "settings.json"),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--serial",
                "LAB",
            ],
            cwd=tmp,
        )
        try:
            deadline = time.monotonic() + 25
            while bridge.mode != "clock":
                if time.monotonic() > deadline or proc.poll() is not None:
                    raise RuntimeError("LAB2")
                bridge.poll(r)
                time.sleep(0.005)

            def request():
                try:
                    with urllib.request.urlopen(
                        urllib.request.Request(
                            f"http://127.0.0.1:{port}/api/settings",
                            b'{"action":"compat"}',
                            {"Content-Type": "application/json"},
                        ),
                        timeout=240,
                    ) as f:
                        return json.load(f)
                except urllib.error.HTTPError as ex:
                    return json.load(ex)

            with r.cores():
                for _ in range(4000):
                    bridge.poll(r)
                    r.step()
                before = bytes(r.m.ee)
                r.m.changes.clear()
                future = pool.submit(request)
                while not future.done():
                    bridge.poll(r)
                    r.step()
                result = future.result()
            print(str(result)[:190], flush=True)
            return {
                "build": job[1],
                "identity": identity,
                "result": result,
                "writes": len(r.m.changes),
                "changed": sum(a != b for a, b in zip(before, r.m.ee, strict=True)),
            }
        finally:
            bridge.close()
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    os.environ["SPE_FAST"] = "native"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("server", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--identities", nargs="+", type=int, default=[25, 15, 35])
    p.add_argument(
        "--other",
        action="store_true",
        help="Test the four other packages beyond index.json",
    )
    a = p.parse_args()
    if a.other:
        with a.out.open("x") as f:
            for job in jobs(a.folder):
                if job[0] in (25, 26, 27, 28):
                    f.write(json.dumps(test(job, None, a.server)) + "\n")
                    f.flush()
        raise SystemExit

    with a.out.open("x") as f:
        for ident in a.identities:
            for name in ("17_04_20_E.pk3", "09_04_21_B.pk3"):
                (job,) = jobs(a.folder / name)
                f.write(json.dumps(test(job, ident, a.server)) + "\n")
                f.flush()
