"""Replay CPU1 timer arithmetic up to the CP0 Compare update."""
from guard_cal import *
def measure(b,t):
    d=dis(b)
    j=int(t['refs']['Timer trim'][0],16)
    stop=imm(d[j+60])&0x7ffff
    assert d[stop].startswith('mfc0 ') and d[stop+12].startswith('mtc0 ')
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,0x10000)
    u.mem_map(0x1d000000,0x80000)
    u.mem_map(0x1f880000,0x10000)
    u.mem_write(0x1d000000,b)
    counts=[]
    for n in range(-20,21):
        u.reg_write(UC_MIPS_REG_GP,0xa0008170)
        u.reg_write(UC_MIPS_REG_SP,0xa000f000)
        u.mem_write(0x8170+imm(d[j]),bytes([n&255]))
        u.emu_start(BASE+j,BASE+stop,count=10000)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+stop
        counts.append(u.reg_read(UC_MIPS_REG_A0))
    key=max(k for k,v in d.items() if v.endswith('$zero, 0x80d9'))
    editor=next(k for k in range(key,key-200,-4) if d[k].startswith('addiu $sp, $sp, -'))
    call,=[k for k,v in d.items() if v.startswith('jal ') and imm(v)&0x7ffff==editor]
    assert d[call-16].startswith('lbu ') and '($gp)' in d[call-16]
    return dict(timer_gate=0x8170+imm(d[call-16]),editor=hex(editor),call=hex(call),file=t['file'],load=hex(j),compare=hex(stop),counts=counts)
if __name__=='__main__':
    with open('cal-trace.jsonl') as f:traces=list(map(json.loads,f))
    with open('cal-timer.jsonl','w') as f:
        for i,n,p in images(sys.argv[1]):
            x=measure(group(p,0),traces[i])
            print(json.dumps(x),file=f)
            print(i,x['counts'][::20])
