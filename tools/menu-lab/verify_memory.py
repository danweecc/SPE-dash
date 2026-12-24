"""Exercise unmodified load and OFF paths with synthetic EEPROM bytes."""
from collections import defaultdict
from unicorn.mips_const import UC_MIPS_REG_A1
from emulator import builds, EEPROM, new, UC_HOOK_CODE, UC_MIPS_REG_A0

class Trace(EEPROM):
    def hook(self,cpu,i,a,call):
        self.targets = defaultdict(set)
        def trace(c,*args):
            self.targets[c.reg_read(UC_MIPS_REG_A1)&65535].add(c.reg_read(UC_MIPS_REG_A0))
        pc = 0x9d000218+a['writer']
        cpu.hook_add(UC_HOOK_CODE,trace,begin=pc,end=pc)
        super().hook(cpu,i,a,call)

def test(i,seed=0,series=None):
    nv = Trace(i,builds[i])
    nv.cells.update({0x8200+j:1+(j+seed)%49 for j in range(72)})
    cpu,step,w = new(i,eeprom=nv,series=series)
    nv.mark()
    step('x')
    return nv,w


def audit():
    from hardware import SERIES
    for i,b in enumerate(builds):
        cases=[None]+([1,2,3] if i in SERIES else [3] if i==5 else [])
        for series in cases:
            for seed in [0,8,21]:
                n,w=test(i,seed,series)
                collisions={r:sorted(v) for r,v in n.targets.items()
                            if r<0xe000 and len(v)>1}
                changes=sorted(int(k,16) for k in n.report()['changes']
                               if 0x8200<=int(k,16)<0x8248)
                count=6 if i==9 else 3 if i==10 or (series==1 and i in (0,1,7)) else 0
                start=0x821e if i in (9,10) else 0x8221
                assert changes==list(range(start,start+count)),(i,series,changes)
                assert len(collisions)==count,(i,collisions)
                assert len(set(w)&set(range(0x8200,0x8248)))==(72 if i==9 or start==0x8221 and count else 66)
                yield [i,b['file'],series or 'default',seed,len(n.targets),len(w),
                       ' '.join(f'{k:04X}' for k in changes),
                       ' '.join(f'{r:04X}={a:04X}/{b:04X}' for r,(a,b) in collisions.items())]

if __name__=='__main__':
    import csv,sys
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow('build file series seed RAM_destinations OFF_writes changed_power_bytes RAM_and_sources'.split())
    out.writerows(audit())
