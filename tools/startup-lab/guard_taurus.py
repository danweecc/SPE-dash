"""Taurus-specific antenna SWR paths, synthetic values in firmware units."""
from guard_cal import *
from pathlib import Path

def test(b):
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536)
    u.mem_map(0x1d000000,0x80000)
    u.mem_write(0x1d000000,b)
    u.reg_write(UC_MIPS_REG_GP,0xa0008170)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    def put(k,v,n=1):u.mem_write(k,v.to_bytes(n,'little'))
    def get(k,n=1):return int.from_bytes(u.mem_read(k,n),'little')
    def run(k,end=0x60000):
        u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
        u.emu_start(BASE+k,BASE+end,count=500)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+end,hex(u.reg_read(UC_MIPS_REG_PC))
    mp=next(x for x in map(json.loads,open('guard-map.jsonl')) if x['file'].endswith('pk4'))
    ref=next(x for x in csv.DictReader(open('guard-swr.csv')) if x['file'].endswith('pk4'))
    assert int(mp['fault'],0)==0x3f4
    def reset(swr,current):
        u.mem_write(0,bytes(0x6000))
        put(int(ref['screen'],0),int(ref['enabled_screens'][1:].split(',')[0]))
        put(mp['tx'],1)
        put(0x34c,swr,2)
        put(0x32c,current,2)
        put(0x192,150,2)
    out=[]
    for kind,k,addr,flag,state,timer,mask in [('rapid',0x82b0,0x3544,0x398,0x25c,0x25a,1024),('absolute',0x83cc,0x3918,0x397,0x270,0x26e,2048)]:
        end=0x35e8 if kind=='rapid' else 0x39c4
        for swr,amps in ([(210,91),(211,90),(211,91),(549,91),(550,91)] if k==0x82b0 else [(499,51),(500,50),(500,51)]):
            reset(swr,amps)
            history=[]
            for _ in range(3):
                run(k)
                history.append(get(flag))
            run(addr,end)
            arm=get(timer,2)
            if arm:
                assert arm==500
                put(timer,2,2)
                run(addr,end)
                assert not get(0x3f4,4)
                run(addr,end)
            observed=get(0x3f4,4)
            assert observed==(mask if (211<=swr<=549 and amps>=91 if k==0x82b0 else swr>=500 and amps>=51) else 0),(kind,swr,amps,history,arm,observed)
            out.append(dict(path=kind,swr=swr,current=amps,flags=history,arm=arm,fault=hex(observed)))
        reset(211 if k==0x82b0 else 500,91)
        put(flag,1)
        run(addr,end)
        put(flag,0)
        run(addr,end)
        put(flag,1)
        put(timer,1,2)
        run(addr,end)
        assert get(0x3f4,4)==mask
    reset(211,91)
    for _ in range(2):run(0x82b0)
    put(0x32c,0,2)
    run(0x82b0)
    out.append(dict(path='rapid retained delta',delta=get(0x3b8,2),flag=get(0x398)))
    return out

if __name__=='__main__':
    _,_,p=next(x for x in images(sys.argv[1]) if x[1].endswith('pk4'))
    data=test(group(p,0))
    Path('guard-taurus.json').write_text(json.dumps(data,indent=2))
    print(data[-1])
