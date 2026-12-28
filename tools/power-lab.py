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
    job, delay, case = args
    r = configured(job, cat=True, tuner=True)
    r.board.schematic = True
    with r.cores(False):
        r.advance(4500)
    if case in ("direct","refusal"):
        r.board.off()
    original = r.m
    bridge = Bridge(0)
    env = dict(os.environ, SPE_TEST_CASE=case, SPE_TEST_PORT=str(bridge.server.getsockname()[1]),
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
            release = {"early":3500,"overlap":5550,"late":7200}.get(case)
            edges = []
            dropped = False
            def pump():
                nonlocal dropped
                elapsed = r.time-start
                if case=="refusal" and elapsed>=14500 and not r.io.effective(4):
                    r.io.set(4,True)
                if release and r.io.effective(4) != (1200 <= elapsed < release):
                    r.io.set(4, 1200 <= elapsed < release)
                if case == "usb" and not dropped and elapsed >= 1300:
                    r.io.set(0,False)
                    bridge.poll(r)
                    r.io.set(0,True)
                    # Model a driver that raises both lines on reopen.
                    r.io.set(2,True)
                    r.io.set(3,True)
                    line_set = r.io.set
                    def record_line(i, value, ticks=0):
                        line_set(i,value,ticks)
                        if i in (2,3):
                            assert not (r.io.effective(3) and not r.io.effective(2)), "wake transient"
                    r.io.set = record_line
                    dropped = True
                    while bridge.mode is None and proc.poll() is None and time.monotonic()<until:
                        bridge.poll(r)
                        time.sleep(.001)
                bridge.poll(r)
                active = r.io.effective(3) and not r.io.effective(2)
                if active != bool(len(edges)%2):
                    edges.append(elapsed)

            while proc.poll() is None and r.time-start < 25000 and time.monotonic()<until:
                # Rebind the native cores after a cold power-up.
                if not r.board.live:
                    r.step()
                    pump()
                    continue
                with r.cores(False):
                    while r.board.live and proc.poll() is None and r.time-start < 25000 and time.monotonic()<until:
                        r.advance(r.time+5)
                        pump()
            if dropped:
                assert not r.io.level[2] and not r.io.level[3]
            output = proc.communicate(timeout=3)[0]
            assert proc.returncode == 0, (job[1],output[-900:])
        finally:
            if proc.poll() is None:
                proc.kill()
            bridge.close()
    state = output.split("FINISHED ")[1].split()[0]
    blocked = case in ("late","overlap","usb")
    expected = "disconnected" if case=="usb" else "unconfirmed" if blocked else "lcd_only" if legacy else "running"
    if case=="refusal":
        assert state=="refused" and len(edges)==2 and r.board.hold
        return [job[1],case,"","","","","","held",state]
    assert state == expected, (job[1],case,state,expected)
    if case=="direct":
        assert r.m is not original and r.board.live and r.board.hold and len(edges)==2
        return [job[1],case,"","",*edges,"","reboot",state]
    queued = start+int(output.split("QUEUED ")[1].split()[0])/1000
    events = r.board.events
    def moment(label):
        return next(t for t,s in events if s == label and t>=start)
    off = moment("ON_ALIM released")
    wake = start+edges[0] if edges else None
    tones = [(a,b) for a,b,_,_ in r.buzzer.history if start<a<off and b-a>=35]
    assert tones[0][0] <= queued <= tones[-1][1], (job[1],queued,tones)
    if release and delay==1350:
        assert 1200 < queued-start < release
    if blocked:
        assert not r.board.live and r.m is original and len(edges)==(0 if dropped else 2), (job[1],case,edges,events)
        if release:
            assert edges[0] < release and (release < edges[1]) == (case=="overlap")
        return [job[1],case,queued-start,release,*((edges or ["",""])[:2]),off-start,"off",state]
    assert off < wake and r.m is not original and r.board.live and r.board.hold, (job[1],events)
    assert len(edges)==2, edges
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
    if case:
        return [job[1],case,queued-start,release,*edges,off-start,"reboot",state]
    return [job[1],delay,queued-start,off-start,wake-start,wake-off,
            "yes",state]


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool, open(sys.argv[4],"w",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        if "--remote" in sys.argv:
            writer.writerow("build case queued_ms release_ms usb_on_ms usb_off_ms logic_off_ms outcome state".split())
        else:
            writer.writerow("build delay_ms queued_ms off_ms wake_ms off_gap_ms new_cpu_and_lcd status".split())
        cases = [(j,delay,"") for j in jobs(Path(sys.argv[2])) for delay in (600,1350)]
        if "--remote" in sys.argv:
            cases = [(j,600,c) for j in jobs(Path(sys.argv[2])) for c in ("early","overlap","late","usb")]
            cases += [(j,0,c) for j in jobs(Path(sys.argv[2])) if j[1]=="17_05_11_A.pk1" for c in ("direct","refusal")]
            if "--held" in sys.argv:
                cases = [(j,1350,c) for j in jobs(Path(sys.argv[2])) for c in ("early","overlap","late")]
        if "--2011" in sys.argv:
            cases = [c for c in cases if c[0][1]=="17_05_11_A.pk1"]
        for row in pool.map(trial,cases[:int(sys.argv[5])] if len(sys.argv)>5 and sys.argv[5].isdigit() else cases):
            writer.writerow(row)
            f.flush()
