"""Emulator helpers: press keys on the firmware UI with EEPROM writes intercepted (no hardware)."""
import sys
import os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
from replay import load_image
from replay_ui import machine
from spe_decode import decode
# Path to your own copy of 09_11_21_B_V3.pk2 (not distributed): set SPE_PK2.
img=load_image(os.environ['SPE_PK2'])
def run(codes):
    u,call,_,writes=machine(img)
    for k in codes:
        from unicorn.mips_const import UC_MIPS_REG_V0
        u.reg_write(UC_MIPS_REG_V0,0x100+k); call(0x17fcc,stop=0x9d019bec)
    call(0x54d0)
    d=decode(bytes(u.mem_read(0x924,371)))
    return d,list(writes)
def hl(d):
    out=[]
    for r in range(8):
        a=d['attributes'][r]; c=0
        while c<40:
            if a[c]=='#':
                s=c
                while c<40 and a[c]=='#': c+=1
                out.append((r,s,d['rows'][r][s:c].strip()))
            else: c+=1
    return out
def show(d,prefix='  '):
    for r in d['rows']: print(prefix+'|'+r+'|')
    print(prefix+'flags',d['flags_hex'],'hl',hl(d))
