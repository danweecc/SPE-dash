"""Sweep the firmware thermal decision routine. Display, timer and queue callees stubbed."""
from guard_cal import *
def test(name,b,ref,mp):
    d=dis(b)
    cmp=int(mp['thermal_cmp'],0)
    start=next(a for a in range(cmp,0,-4) if d[a].startswith('addiu $sp, $sp, -'))
    end=next(a for a in range(cmp,cmp+768,4) if d[a]=='jr $ra')
    check=imm(d[start+8])&0x7ffff
    assert d[start+8].startswith('jal ')
    sm=0x8170+imm(d[start+24])
    # Derive the per-input power field from the reduction to LOW.
    low=next(k for k in range(start,cmp,4) if d[k].startswith('sb $zero, ') and not '$gp' in d[k])
    base=next(imm(d[k]) for k in range(low-4,low-144,-4) if d[k].startswith('addiu ') and imm(d[k])>=0x500)
    field=base+imm(d[low])
    screen=int(ref['screen'],0)
    mode=int(ref['enabled_screens'][1:].split(',')[0])
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536)
    u.mem_map(0x1d000000,0x80000)
    u.mem_map(0x1f800000,0x100000)
    u.mem_write(0x1d000000,b)
    u.reg_write(UC_MIPS_REG_GP,0xa0008170)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    def put(k,v):u.mem_write(k,bytes([v]))
    def get(k):return u.mem_read(k,1)[0]
    def skip(c,pc,*args):
        c.reg_write(UC_MIPS_REG_V0,0)
        c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    for fn in set(imm(d[k])&0x7ffff for k in range(start,end,4) if d[k].startswith('jal ')):
        if fn!=check:u.hook_add(UC_HOOK_CODE,skip,begin=BASE+fn,end=BASE+fn)
    def tick():
        u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
        u.emu_start(BASE+start,BASE+0x60000,count=600)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+0x60000
        return [get(field),get(sm),get(int(mp['fault'],0))]
    def init(t,lev):
        u.mem_write(0,bytes(0x6000))
        put(field,lev)
        put(screen,mode)
        put(mp['operate'],1)
        put(mp['tx'],1)
        put(mp['temp'],t)
    tests=[]
    for level in [0,1,2]:
        prev=None
        for t in range(0,151):
            init(t,level)
            state=[tick(),tick()]
            if state!=prev:
                tests.append([level,t,*state])
                prev=state
    trip=mp['thermal_trip']
    init(trip,2)
    first=tick()
    second=tick()
    assert second[2]==4,(name,tests)
    recovery=[]
    for t in range(trip,trip-12,-1):
        init(trip,2)
        tick();tick()
        put(screen,0)
        put(mp['temp'],t)
        tick()
        put(screen,mode)
        recovery.append([t,tick()])
    return dict(file=name,entry=hex(start),power=hex(field),state=hex(sm),tests=tests,recovery=recovery)
if __name__=='__main__':
    refs={x['file']:x for x in csv.DictReader(open('guard-swr.csv')) if x['path']=='pin'}
    with open('guard-heat.jsonl','w') as out:
        for (i,n,p),m in zip(images(sys.argv[1]),map(json.loads,open('guard-map.jsonl'))):
            assert n==m['file']
            x=test(n,group(p,0),refs[n],m)
            out.write(json.dumps(x)+'\n')
            print(i,[s[1] for s in x['tests'] if s[0]==2])
