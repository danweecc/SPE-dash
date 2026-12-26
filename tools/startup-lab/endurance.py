"""Paced offline RF soak. Connect only the loopback SPE-dash LAB2 client."""
import csv
import argparse
import time
from pathlib import Path

import psutil

from bridge import Bridge
from timeline import Pacer, apply, fresh


def run(path, minutes, stream, bridge):
    if minutes < 1:
        raise ValueError("Expected positive minutes")
    from flash import profile
    if (profile(path.read_bytes()) or {}).get("id") != 7:
        raise ValueError("Use 08_06_26_A_V3.pk2")
    r = fresh(path, {"tuner": True})
    r.advance(2100)
    apply(r, "load", [[7000, .22, .14], [7200, .39, .04]], 7140, 10)
    proc = psutil.Process()
    out = csv.writer(stream, lineterminator="\n")
    out.writerow("seconds wall_s max_lag_ms rss_mib uart_delta spi_delta rf_ms lc_states peak_C min_C".split())
    deadline = time.monotonic() + 60
    while bridge.mode != "clock":
        if time.monotonic() > deadline:
            raise TimeoutError("Waiting for LAB2")
        bridge.poll(r)
        time.sleep(.001)
    start = time.perf_counter()
    pace = Pacer(r.time)
    for cycle in range(minutes * 2):
        lag = rf = 0
        lc = set()
        temps = []
        uart, spi = len(r.m.tx[1]), r.n
        for i in range(60000):
            if i == 4000:
                r.press(9, hold=125)
            elif i == 5000:
                r.setptt(1)
            elif i == 11000:
                r.plant.drive.khz = 7150 if cycle % 2 == 0 else 7140
            elif i == 16000:
                r.setptt(0)
            elif i == 20000:
                r.plant.temp = 65
            elif i == 26000:
                r.plant.temp = 24
            elif i == 34000:
                r.link = False
            elif i == 34060:
                r.link = True
            elif i == 40000:
                r.board.faults.add("RD9 low")
            elif i == 40060:
                r.board.faults.discard("RD9 low")
            bridge.poll(r)
            if bridge.mode != "clock":
                raise ConnectionError("LAB2 disconnected")
            r.step()
            if r.plant.forward:
                rf += .5
                lc.add(r.plant.lc)
            if i % 10 == 9:
                temps.append(r.plant.temp)
                lag = max(lag, -pace.lead(r.time))
                pace.wait(r.time)
        out.writerow([(cycle+1)*30, round(time.perf_counter()-start,3),
                      round(lag*1000,2), round(proc.memory_info().rss/1048576,2),
                      len(r.m.tx[1])-uart, r.n-spi, rf, len(lc),
                      round(max(temps),2), round(min(temps),2)])
        stream.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("minutes", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bridge = Bridge(17332)
    try:
        with args.output.open("x", newline="") as stream:
            print("Waiting up to 60 seconds for local LAB2 on port 17332", flush=True)
            run(args.package, args.minutes, stream, bridge)
    finally:
        bridge.close()
