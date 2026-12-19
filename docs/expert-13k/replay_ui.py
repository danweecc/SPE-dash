"""Replay menu transitions and meter generation offline using the same image as replay.py."""
import sys, hashlib, re
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_HOOK_CODE
from unicorn.mips_const import (UC_MIPS_REG_GP,UC_MIPS_REG_V0,UC_MIPS_REG_SP,
    UC_MIPS_REG_RA,UC_MIPS_REG_A0,UC_MIPS_REG_A1,UC_MIPS_REG_PC)
from replay import load_image, check
from spe_decode import decode

def machine(image):
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0x1d000000,0x30000)
    u.mem_write(0x1d000000,image)
    u.mem_map(0,65536)
    u.mem_map(0x1f800000,0x100000)
    gp=0x8170
    u.reg_write(UC_MIPS_REG_GP,0xa0000000+gp)
    for offset,value in [(0x7dcc,2),(0x7fce,12),(0x7dce,1),(0x7fec,0xf8),
                         (0x7dcb,8),(0x7dca,110),(0x7d7e,255)]:
        u.mem_write(gp-offset,bytes([value]))
    # LCD bus, EEPROM write, delay, LED and PWM outputs return immediately.
    for addr in [0x4cf4,0x3d04,0x1f18,0x4ca4,0x4d88,0x4078,0x41d0]:
        u.mem_write(0x1d000000+addr,bytes.fromhex('0800e00321100000'))
    writes=[]
    def log(uc,addr,size,data):
        writes.append((uc.reg_read(UC_MIPS_REG_A0),uc.reg_read(UC_MIPS_REG_A1)&255))
    u.hook_add(UC_HOOK_CODE,log,begin=0x9d003d04,end=0x9d003d04)
    def call(start,*args,stop=0x9d02ff00):
        u.reg_write(UC_MIPS_REG_SP,0xa000f000)
        u.reg_write(UC_MIPS_REG_RA,stop)
        for i,j in enumerate(args):
            u.reg_write(UC_MIPS_REG_A0+i,j)
        u.emu_start(0x9d000000+start,stop,count=1000000)
        check(u.reg_read(UC_MIPS_REG_PC)==stop)
    def keys(*codes):
        for k in codes:
            u.reg_write(UC_MIPS_REG_V0,0x100+k)
            call(0x17fcc,stop=0x9d019bec)
        call(0x54d0)
        return decode(bytes(u.mem_read(0x924,371)))['rows']
    return u,call,keys,writes

def main(path):
    image=load_image(path)
    folder=Path(__file__).resolve().parent
    check((folder/'spe-font.bin').read_bytes()[1024:1848]==image[0x203a8:0x206e0])
    _,_,keys,writes=machine(image)
    check('CAT SETTING REPORT' in keys(14)[0])
    check(keys(14)[2][13:26]=='09_11_21_B_V3')
    check('Standby' in keys(14)[4])
    _,_,keys,writes=machine(image)
    check('SETUP OPTIONS' in keys(17)[0])
    check('On' in keys(*([16]*5),17)[2])
    check('Stby' in keys(16,17)[3])
    check('FAHRENHEIT' in keys(16,17)[2])
    check('CELSIUS' in keys(17)[2])
    check('NORMAL' in keys(16,17)[3])
    check('STORING DATA' in keys(16,17)[2])
    check((1,0x2e) in writes)
    print('Settings save requested',len(writes),'writes')
    _,_,keys,writes=machine(image)
    keys(17,17,16,17,15,15,17)
    check((0x2c,1) in writes)
    _,_,keys,writes=machine(image)
    keys(17,16,16,16,16,17,5,6,7,8,13)
    check(writes[-2:]==[(0x8001,110),(0x8002,8)])
    u,call,_,_=machine(image)
    digest=hashlib.sha256()
    for level in range(41):
        for peak in range(level,41):
            call(0x4e78,0,0)
            call(0x1a7ec,level,peak,1,0)
            digest.update(u.mem_read(0xbe0,21))
    check(digest.hexdigest() in (folder/'check.cjs').read_text(encoding='utf8'))
    print('Font, version, settings and 861 firmware meter cases passed')
if __name__=='__main__':
    main(sys.argv[1])
