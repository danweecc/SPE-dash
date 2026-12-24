"""Offline comparison of the two November builds and the September transition."""
import json
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import (UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_S0,
                                UC_MIPS_REG_S2, UC_MIPS_REG_V0)
from emulator import EEPROM, builds, new, base

B = 0x9d000000

def frames(i):
    pages=json.loads((base/f'graph{i}.json').read_text())
    return {path:bytes.fromhex(raw)[9:369] for page in pages.values() for path,raw,_ in page['frames']}

def check():
    for left,right in ((12,13),(13,14),(0,15),(15,16),(18,19),(22,23)):
        a,b=frames(left),frames(right)
        assert {k for k in a.keys() & b.keys() if a[k]!=b[k]}=={'cc'}
        assert len(a.keys() ^ b.keys())==(5 if right==16 else 0)
        print(left,right,len(a.keys() & b.keys())-1,'matching LCD paths')
    for i in (0,15):
        c,_,_=new(i)
        c.emu_start(B+0x2fac,B+0x2fb8,count=4)
        assert int.from_bytes(c.mem_read(0x23c,2),'little')==(1000 if i==0 else 600)

    # Revision C adds a periodic check in the main loop. Count calls,
    # leaving the physical output routine out of the test.
    for flag in (0,1):
        for temp in (43,44):
            c,_,_=new(15)
            c.mem_write(0x395,bytes([flag]))
            c.mem_write(0x30c,bytes([temp]))
            calls=[]
            def stub(cpu,pc,*args):
                calls.append(pc)
                cpu.reg_write(UC_MIPS_REG_V0,0)
                cpu.reg_write(UC_MIPS_REG_PC,cpu.reg_read(UC_MIPS_REG_RA))
            for off in (0x1eec,0x1ee0,0x40d4):
                c.hook_add(UC_HOOK_CODE,stub,begin=B+off,end=B+off)
            c.emu_start(B+0x19cac,B+0x17f18,count=80)
            assert c.reg_read(UC_MIPS_REG_PC)==B+0x17f18
            assert calls.count(B+0x40d4)==(2 if flag and temp==44 else 0)
    for i in (0,15,16):
        after=i==16
        for side in (0,1):
            for address in (0x94,0xff):
                nv=EEPROM(i,builds[i])
                nv.cells[0x80e4+side]=address
                c,_,_=new(i,eeprom=nv)
                record={0:0x1610,15:0x1614,16:0x1618}[i]
                assert c.mem_read(record+20*side+10,1)[0]==address
                c.mem_write({0:0x4a8,15:0x4ac,16:0x4b0}[i],bytes([side]))
                c.reg_write(UC_MIPS_REG_S2,0xa0000000+record)
                c.reg_write(UC_MIPS_REG_S0,7)
                offset={0:0x378,15:0x37c,16:0x380+side}[i]
                c.mem_write(offset,b'\x55')
                c.emu_start(B+(0x18208 if after else 0x17f40),B+(0x1826c if after else 0x17f98),count=40)
                assert c.mem_read(offset,1)[0]==int(address!=255),(i,side,address)
    print('Counter, conditional calls, CI-V loading and enable flags passed')

if __name__=='__main__':
    check()
