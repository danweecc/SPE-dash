"""Exercise timer decisions offline, stopping external effects at their callees."""
from emulator import builds, new
from atu import PROFILES
from unicorn.mips_const import *
from unicorn import UC_HOOK_CODE

# entry, state, measured value, clock, screen, level, output callees bypassed
V3=(0x828c,0x441,0x358,0x218,21,0x1640,[0x7138,0x4554])
timers=[
 (0x81fc,0x420,0x348,0x218,20,0x161e,[0x1818,0x6f2c,0x43d0]), V3,
 (0x84d8,0x439,0x354,0x218,20,0x1632,[0x7154,0x4584]),
 (0x7c20,0x3ee,0x32c,0x214,18,0x15d6,[0x1818,0x6988,0x3e8c]),
 (0xe1c8,0x3ec,0x2f6,0x200,18,0x14fe,[]),
 (0xf148,0x3f9,0x2f6,0x200,18,0x150e,[0x3b70]),
 (0x17404,0x4a6,0x364,0x21c,21,0x1648,[0x1708c,0x7474,0x46d4]),V3,V3,
 (0x9cf8,0x3bc,0x304,0x1f8,18,0x154a,[0x1818,0x676c,0x3dbc,0x3dcc]),
 (0xe1c8,0x3ec,0x2f6,0x200,18,0x14fe,[])]
timers=dict(enumerate(timers))
timers[15]=(0x81fc,0x424,0x34c,0x218,20,0x1622,[0x1818,0x6f2c,0x43d0])
timers[16]=(0x8320,0x42c,0x34c,0x218,20,0x1626,[0x7048,0x4478])
variants={15:(0x3a5,[0,1]),0:(0x3a1,[0,1]),3:(0x1a3,[15,25,26]),5:(0x342,[2,3])}
def observe(i,variant,level,measurement,times=None):
    entry,state,meter,clock,screen,power,skip=timers[i]
    if i in (15,16):
        inp,tx={15:(0x7cc4,931),16:(0x7cc0,936)}[i]
    else:
        _,_,inp,_,_,tx,_=PROFILES[i]
    c,_,_=new(i)
    def put(k,v,size=1):
        c.mem_write(k,v.to_bytes(size,'little'))
    def bypass(cpu,*args):
        cpu.reg_write(UC_MIPS_REG_V0,0)
        cpu.reg_write(UC_MIPS_REG_PC,cpu.reg_read(UC_MIPS_REG_RA))
    for k in skip:
        c.hook_add(UC_HOOK_CODE,bypass,begin=0x9d000000+k,end=0x9d000000+k)
    if i in variants:put(variants[i][0],variant)
    put(0x8170-inp+1,screen)
    put(tx,1)
    put(power,level)
    put(meter,measurement,2)
    def tick(t):
        put(clock,100+t,4)
        c.reg_write(UC_MIPS_REG_SP,0xa000f000)
        c.reg_write(UC_MIPS_REG_RA,0x9d02ff00)
        c.emu_start(0x9d000000+entry,0x9d02ff00,count=4000)
        assert c.reg_read(UC_MIPS_REG_PC)==0x9d02ff00
        return (c.mem_read(state,1)[0],c.mem_read(power,1)[0])
    return [tick(t) for t in times or TIMES]

TIMES=(0,3000,3001,7001,15001,59001,60001,90001,480001)
# Exact threshold and timer boundary checks. The earlier families also
# have an intermediate indication. The interval here is the level change.
def audit():
    for i in timers:
        b=builds[i]
        ref={15:0,16:2}.get(i,i)
        for v in variants.get(i,(None,[0]))[1]:
            threshold = [11000,10500,10500,11000,11200,16000 if v==3 else 12000,
                         10500,10500,10500,11000,12000][ref]
            delay=[60000 if v else 15000,3000,3000,480000 if v in (25,26) else 15000,
                   3000,3000,60000,3000,3000,15000,3000][ref]
            for level in (0,1,2):
                for value in (threshold-1,threshold):
                    trace=observe(i,v,level,value,[0,delay,delay+1])
                    expected=level-int((level==2 or i==4 and level==1) and value==threshold)
                    assert trace[1][1]==level and trace[-1][1]==expected,(i,v,level,value,trace)
                    yield [i,b['file'],hex(timers[i][0]),v,level,value,delay,*(a[1] for a in trace)]

if __name__=='__main__':
    import csv,sys
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow('build file entry variant level measurement ticks initial at_end next_tick'.split())
    out.writerows(audit())
