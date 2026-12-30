"""Exercise unmodified load and OFF paths with synthetic EEPROM bytes."""
from collections import defaultdict
from unicorn.mips_const import UC_MIPS_REG_A1
from emulator import builds, EEPROM, new, UC_HOOK_CODE, UC_MIPS_REG_A0

class Trace(EEPROM):
    def hook(self,cpu,i,a,call):
        self.targets = defaultdict(set)
        def trace(c,*args):
            self.targets[c.reg_read(UC_MIPS_REG_A1)&65535].add(c.reg_read(UC_MIPS_REG_A0))
        pc = 0x9d000000+a.get('reader',a['writer']+0x218)
        cpu.hook_add(UC_HOOK_CODE,trace,begin=pc,end=pc)
        super().hook(cpu,i,a,call)

def power_range(i):
    return range(0x809d,0x80d9) if i==24 else range(0x8200,0x8248)

def test(i,seed=0,series=None):
    nv = Trace(i,builds[i])
    nv.cells.update({k:1+(j+seed)%49 for j,k in enumerate(power_range(i))})
    cpu,step,w = new(i,eeprom=nv,series=series)
    nv.mark()
    step('x')
    return nv,w


def audit():
    from hardware import SERIES
    for i,b in enumerate(builds):
        cases=[None]+(list(range(1,len(SERIES[i])+1)) if i in SERIES else [3] if i==5 else [])
        for series in cases:
            for seed in [0,8,21]:
                n,w=test(i,seed,series)
                collisions={r:sorted(v) for r,v in n.targets.items()
                            if r<0xe000 and len(v)>1}
                changes=sorted(int(k,16) for k in n.report()['changes']
                               if int(k,16) in power_range(i))
                count=6 if i in (9,11) else 3 if i in (10,20,26,27,29,31,37) or (series==1 and b["model"]=="1.3K-FA") else 0
                start=0x821e if i in (9,10,11,20,26,27,29,31,37) else 0x8221
                assert changes==list(range(start,start+count)),(i,series,changes)
                assert len(collisions)==count,(i,collisions)
                assert len(set(w)&set(power_range(i)))==(60 if i==24 else 72 if i in (9,11) or start==0x8221 and count else 66)
                yield [i,b['file'],series or 'default',seed,len(n.targets),len(w),
                       ' '.join(f'{k:04X}' for k in changes),
                       ' '.join(f'{r:04X}={a:04X}/{b:04X}' for r,(a,b) in collisions.items())]

if __name__=='__main__':
    import csv,sys
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow('build file series seed RAM_destinations OFF_writes changed_power_bytes RAM_and_sources'.split())
    out.writerows(audit())
