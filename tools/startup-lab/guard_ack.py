"""Isolate the alarm exit decision, recording calls to the return-to-screen helper."""
from guard_cal import *

def check(n,b):
    d=dis(b)
    def ram(k):return 0x8170+imm(d[k])
    cmp=next(k for k,v in d.items() if v=='addiu $a1, $a0, 0x16a8')
    start=next(k-4 for k in range(cmp,0,-4) if d[k].startswith('addiu $sp, $sp, -'))
    ack=imm(d[start+20])&0x7ffff
    timer=imm(d[cmp-4])&0x7ffff
    ticks=ram(timer)
    key=ram(start)
    stamp=ram(cmp-8 if cmp-start==72 else cmp-12)
    repeat=ram(cmp-20) if cmp-start==72 else None
    assert bool(repeat)==(b'SAME ALARM' in b)
    release=ram(cmp+8) if d[cmp+4].startswith('beqz ') else None
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536)
    u.mem_map(0x1d000000,0x80000)
    u.mem_write(0x1d000000,b)
    u.reg_write(UC_MIPS_REG_GP,0xa0008170)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    def observe(c,pc,*args):
        calls.append(c.reg_read(UC_MIPS_REG_RA)-BASE)
        c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    u.hook_add(UC_HOOK_CODE,observe,begin=BASE+ack,end=BASE+ack)
    trials=[]
    for k,elapsed,ptt,triple in [(0,5800,1,0),(0,5801,1,0),(12,1,1,0),(0,5,0,0),(0,6000,1,1),(12,5,1,1)]:
        calls=[]
        u.mem_write(0,bytes(0x6000))
        u.mem_write(key,bytes([k]))
        u.mem_write(ticks,(elapsed+10).to_bytes(4,'little'))
        u.mem_write(stamp,(10).to_bytes(4,'little'))
        if release:u.mem_write(release,bytes([ptt]))
        if repeat:u.mem_write(repeat,bytes([triple]))
        u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
        u.emu_start(BASE+start,BASE+0x60000,count=400)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+0x60000
        assert bool(calls)==bool(k or ((elapsed>5800 or (release and not ptt)) and not(repeat and triple))),(n,k,elapsed,calls)
        trials.append([k,elapsed,ptt,triple,len(calls)])
    return dict(file=n,entry=hex(start),return_fn=hex(ack),release=hex(release or 0),repeat=hex(repeat or 0),tests=trials)

if __name__=='__main__':
    with open('guard-ack.jsonl','w') as out:
        for i,n,p in images(sys.argv[1]):
            out.write(json.dumps(check(n,group(p,0)))+'\n')
