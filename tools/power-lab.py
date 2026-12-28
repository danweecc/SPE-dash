"""Run SPE core's ignored farewell_lab test against private stock images, loopback only."""
import csv
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

lab = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(lab / sub) for sub in ("simulator", "c-lab", "experiments")]
from bridge import Bridge
from core_matrix import jobs
from rx28 import configured


def trial(args):
    job, delay = args
    r = configured(job, cat=True, tuner=True)
    r.board.schematic = True
    with r.cores(False):
        r.advance(4500)
    original = r.m
    bridge = Bridge(0)
    env = dict(os.environ, SPE_TEST_PORT=str(bridge.server.getsockname()[1]),
               SPE_TEST_DELAY=str(int(delay)))
    legacy = job[1] == "17_05_11_A.pk1"
    env.pop("SPE_TEST_NO_STATUS", None)
    if legacy:
        env["SPE_TEST_NO_STATUS"] = "1"
    with subprocess.Popen([sys.argv[3], "farewell_lab", "--ignored", "--nocapture"],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True) as proc:
        try:
            until = time.monotonic()+95
            while bridge.mode is None and proc.poll() is None and time.monotonic()<until:
                bridge.poll(r)
                time.sleep(.001)
            start = r.time
            while proc.poll() is None and r.time-start < 25000 and time.monotonic()<until:
                # Rebind the native cores after a cold power-up.
                if not r.board.live:
                    r.step()
                    bridge.poll(r)
                    continue
                with r.cores(False):
                    while r.board.live and proc.poll() is None and r.time-start < 25000 and time.monotonic()<until:
                        r.advance(r.time+5)
                        bridge.poll(r)
            output = proc.communicate(timeout=3)[0]
            assert proc.returncode == 0, (job[1],output[-900:])
        finally:
            if proc.poll() is None:
                proc.kill()
            bridge.close()
    state = output.split("FINISHED ")[1].split()[0]
    assert state == ("unconfirmed" if legacy else "running")
    queued = start+int(output.split("QUEUED ")[1].split()[0])/1000
    events = r.board.events
    def moment(label):
        return next(t for t,s in events if s == label and t>=start)
    off, wake = moment("ON_ALIM released"), moment("Remote bus 1")
    tones = [(a,b) for a,b,_,_ in r.buzzer.history if start<a<off and b-a>=35]
    assert tones[0][0] <= queued <= tones[-1][1], (job[1],queued,tones)
    assert off < wake and r.m is not original and r.board.live and r.board.hold, (job[1],events)
    assert sum(s=="Remote bus 1" for t,s in events)==1
    # Verify a real post-boot LCD reply even on firmware without STATUS.
    cpu = r.m
    with r.cores(False):
        r.advance(r.time+800)
        cpu.tx[1].clear()
        for _ in range(3):
            r.command(0x80)
            r.advance(r.time+450)
            if bytes.fromhex("aaaaaa6a0195fe01") in bytes(cpu.tx[1]):
                break
    assert bytes.fromhex("aaaaaa6a0195fe01") in bytes(cpu.tx[1]), (job[1], bytes(cpu.tx[1][:16]))
    return [job[1],delay,queued-start,off-start,wake-start,wake-off,
            "yes",state]


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool, open(sys.argv[4],"w",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow("build delay_ms queued_ms off_ms wake_ms off_gap_ms new_cpu_and_lcd status".split())
        cases = [(j,delay) for j in jobs(Path(sys.argv[2])) for delay in (600,1350)]
        for row in pool.map(trial,cases[:int(sys.argv[5])] if len(sys.argv)>5 else cases):
            writer.writerow(row)
            f.flush()
