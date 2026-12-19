"""Replay selected reply handlers from this specific firmware using Unicorn 2.
Usage: python replay.py path/to/09_11_21_B_V3.pk2
No USB, UART, or persistent device access. All state is synthetic.
"""
import hashlib
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32
from unicorn.mips_const import (UC_MIPS_REG_PC, UC_MIPS_REG_GP, UC_MIPS_REG_SP,
    UC_MIPS_REG_V0, UC_MIPS_REG_A0, UC_MIPS_REG_A1)
from spe_decode import decode

def check(cond):
    if not cond:
        raise RuntimeError("Firmware replay check failed")

def load_image(path):
    b=Path(path).read_bytes()
    check(hashlib.sha256(b).hexdigest()=='d346c94d86a638c0a2a7ed7906d24931a2d2ed5593f7e4e9f8464b3ba630719c')
    pages={}
    for i in range(4,4+41*4101,4101):
        p=int.from_bytes(b[i:i+2],'big')
        block=b[i+2:i+4098]
        check(sum(block)==int.from_bytes(b[i+4098:i+4101],'little'))
        pages[p]=block
    return b''.join(pages[p] for p in range(34))

def run(image,cmd,sn=1234,celsius=True,mode=None):
    check(cmd in (0x80,0x81,0x90,0x94,0x99))
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0x1d000000,0x30000)
    u.mem_write(0x1d000000,image)
    u.mem_map(0,65536)
    gp=0x8170
    u.reg_write(UC_MIPS_REG_GP,0xa0000000+gp)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    u.reg_write(UC_MIPS_REG_V0,0x200|cmd)
    for offset,value in [(0x7fce,12),(0x7fec,0xf8),(0x7e68,25),(0x7dce,1),
                         (0x7d78,1),(0x7e6c,1),(0x7cdc,8 if celsius else 0)]:
        u.mem_write(gp-offset,bytes([value]))
    if mode:
        u.mem_write(gp-mode,b'\x01')
    u.mem_write(gp-0x7cb2,sn.to_bytes(2,'little'))
    u.mem_write(0xbe0,bytes(range(40))*9)
    if cmd==0x81:
        # Replace the peripheral read with jr ra / nop in emulator memory only.
        u.mem_write(0x1d003b54,bytes.fromhex('0800e00300000000'))
        u.mem_write(0x169a,b'\xa0')
    # Start with a dequeued event and stop precisely at UART send entry.
    u.emu_start(0x9d017fcc,0x9d0029d0,count=5000000)
    check(u.reg_read(UC_MIPS_REG_PC)==0x9d0029d0)
    p=u.reg_read(UC_MIPS_REG_A0)&0x1fffffff
    n=u.reg_read(UC_MIPS_REG_A1)
    return bytes(u.mem_read(p,n))

def main(path):
    image=load_image(path)
    print("All 41 page sums verified")
    for cmd in (0x80,0x81,0x90,0x94,0x99):
        b=run(image,cmd)
        obj=decode(b,cmd)
        print(f'{cmd:02X}  {len(b)} bytes  {obj["kind"]}',b[:90])
        if cmd==0x80:
            check(obj['flags_hex']=='F8' and len(obj['rows'])==8)
            for mode,tag,n in [(0x7de8,b'SO=',378),(0x7dec,b'RS=',376),(0x7df0,b'CB=',376)]:
                ext=run(image,cmd,mode=mode)
                check(len(ext)==n and ext[371:374]==tag)
                decode(ext,cmd)
        if cmd==0x81:
            check(obj['value']==5)
        if cmd==0x90:
            check(obj['fields']['warning']=='2' and obj['upper_temp_raw']==' 25')
            check(decode(run(image,cmd,celsius=False))['upper_temp_raw']=='077')
        if cmd==0x94:
            check(obj['number']==1234 and decode(run(image,cmd,5119))['number']==5119)
            check(len(run(image,cmd,255))==4 and len(run(image,cmd,511))==6)
        if cmd==0x99:
            check(len(obj['rows'])==12 and obj['rows'][2]['PWOUT-L'] is None)
    print("All checks passed")

if __name__=='__main__':
    main(sys.argv[1])
