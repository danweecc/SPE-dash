"""June 2026 V3 CPU1 and I2C command changes sampled every half millisecond."""
import csv
import sys
from pathlib import Path
from paired_atu import job_for
from multiband_atu import trial
from search_builds import Z


class Trace:
    def __init__(self, stream):
        self.out = csv.writer(stream, lineterminator="\n")
        self.out.writerow("ms transition event state pass_index rounds_done ratio100 bucket endpoint100 L C C_IN C_OUT ram_L ram_C side".split())
        self.last = self.bus = None
        self.n = 0

    def __call__(self, r, ms, state, bus):
        if not r.plant.forward:
            return
        read = r.m.c.u.mem_read
        block = read(0x3d8,10)
        ratio = int.from_bytes(read(0x316,2),"little")
        flags = (state, block[7], block[8], ratio, ratio//3, int.from_bytes(block[:2],"little"))
        move = self.bus is not None and self.bus != bus
        if move or flags != self.last:
            self.n += int(move)
            self.out.writerow((ms,self.n,"move" if move else "status",*flags,*bus,*r.plant.lc))
            self.last, self.bus = flags,bus


if __name__ == "__main__":
    job = job_for(Path(sys.argv[1]))
    if job[0] != 7:
        raise ValueError("Expected 08_06_26_A_V3.pk2")
    with open(sys.argv[2],"x",newline="") as f:
        trace = Trace(f)
        row, = trial((job,4,14050,Z,120000), ("source",), trace)
        print(row)
        assert trace.n == row["transitions"] == 625 and row["exit_state"] == 9
