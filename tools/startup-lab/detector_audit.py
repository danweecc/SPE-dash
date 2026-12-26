"""Read-only CPU1 ADC checks plus small-signal pole estimates for the 2K drawing."""
import csv
import sys
import numpy as np
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32
from rx28 import jobs


def poles(forward, trim, driven):
    # Meter, wiper and CPU loading. Clamp the diode node on ideal peak recharge.
    top = (30100 if forward else 14700) + trim
    bottom = 12500 - trim
    c = np.diag([220e-12, 10e-9, (21 if forward else 11)*1e-9])
    g = np.array([[1/1870, -1/1870, 0],
                  [-1/1870, 1/1870+1/top, -1/top],
                  [0, -1/top, 1/top+1/bottom+1/100000]])
    i = int(driven)
    return sorted(1e6/np.linalg.eigvals(np.linalg.solve(c[i:,i:],g[i:,i:])))


def audit(job):
    _, name, b, _ = job
    k, = [k for k in range(12,len(b)-72,4) if b[k+3]==15 and
          b[k:k+4]==b[k+20:k+24] and b[k+4:k+8]==bytes.fromhex("21200000")
          and b[k-12]==33 and b[k+12:k+16]==bytes.fromhex("01000424")]
    cs = Cs(CS_ARCH_MIPS,CS_MODE_MIPS32)
    code = list(cs.disasm(b[k-252:k+40],0x9d000000+k-252))
    def constants(op):
        return [int(x.op_str.split(", ")[-1],0) for x in code if x.mnemonic==op]
    assert constants("srl").count(5)==2 and 33 in constants("sltiu")
    window, = {v for v in constants("addiu") if v in (42,47)}
    threshold, = {v for v in constants("sltiu") if v in (21,26)}
    adc = (int.from_bytes(b[k:k+4],"little") & 0xffff)*4
    return name,hex(k),hex(adc),window,32,threshold


if __name__=="__main__":
    for channel in (True,False):
        for driven in (True,False):
            print("PD1" if channel else "PR1", "driven" if driven else "decay",
                  [round(poles(channel,x,driven)[-1],2) for x in (0,2500,5000)])
    rows = list(map(audit,jobs()))
    assert len(rows)==28
    with open(sys.argv[5],"x",newline="") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow("package first_call adc_entry period_calls pairs minimum_scaled_forward".split())
        w.writerows(rows)
