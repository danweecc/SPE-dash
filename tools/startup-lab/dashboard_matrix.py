"""Full dashboard and Rust spe-server on LAB2 loopback only. Use a fresh config."""

import argparse
import os
import socket
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from bridge import Bridge
from core_matrix import jobs
from rx28 import configured


def main():
    from playwright.sync_api import sync_playwright

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("server", type=Path)
    p.add_argument("--browser", type=Path)
    p.add_argument("--screenshot", type=Path)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    (job,) = jobs(a.package)
    r = configured(job)
    with r.cores():
        r.advance(2100)
    if "Standby" not in "".join(r.m.screen()):
        raise RuntimeError("expected Standby")
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        browser = pw.chromium.launch(
            headless=True, executable_path=str(a.browser) if a.browser else None
        )
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        # Keep the graphical test isolated from physical port discovery.
        page.route(
            "**/api/ports*",
            lambda route: route.fulfill(
                json={
                    "current": "LAB",
                    "ports": [{"path": "LAB", "label": "LAB", "present": True}],
                    "note": "",
                }
            ),
        )
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        bridge = Bridge(17332)
        proc = subprocess.Popen(
            [
                str(a.server.resolve()),
                "--config",
                str(Path(td) / "test.json"),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--serial",
                "LAB",
            ],
            cwd=td,
        )
        try:
            until = time.monotonic() + 20
            while bridge.mode != "clock":
                if proc.poll() is not None or time.monotonic() > until:
                    raise RuntimeError("LAB2 unavailable")
                bridge.poll(r)
                time.sleep(0.002)
            page.goto(f"http://127.0.0.1:{port}/")

            def advance(ms):
                end = r.time + ms
                while r.time < end:
                    bridge.poll(r)
                    if bridge.mode != "clock":
                        raise RuntimeError("lost LAB2")
                    r.step()

            with r.cores():
                advance(2500)

            def check():
                page.get_by_text("ONLINE", exact=True).first.wait_for(timeout=3500)
                if errors:
                    raise RuntimeError(errors)

            check()
            if a.screenshot:
                page.screenshot(path=str(a.screenshot))
            results = {False: [], True: []}
            for parallel in (False, True, True, False, False, True):
                with r.cores(parallel):
                    n = r.n
                    pos = len(r.m.tx[1])
                    start = time.perf_counter()
                    advance(6000)
                    elapsed = time.perf_counter() - start
                check()
                uart = len(r.m.tx[1]) - pos
                if not uart or r.n == n:
                    raise RuntimeError("inactive UART or SPI")
                results[parallel].append(elapsed)
                print(
                    "LIVE", int(parallel), round(elapsed, 5), uart, r.n - n, flush=True
                )
            for mode, times in results.items():
                print(
                    "DASH",
                    int(mode),
                    round(6 / statistics.median(times), 4),
                    flush=True,
                )
        finally:
            bridge.close()
            proc.terminate()
            proc.wait(timeout=10)
            browser.close()


if __name__ == "__main__":
    main()
