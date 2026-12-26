"""Replay continuous output/duty, module slope and combiner protection."""
from guard_cal import *
from struct import unpack_from
def limits(i,n,b,m,heat,ref):
    d=dis(b)
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536)
    u.mem_map(0x1d000000,0x80000)
    u.mem_map(0x1f800000,0x100000)
    u.mem_write(0x1d000000,b)
    u.reg_write(UC_MIPS_REG_GP,0xa0008170)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    def put(k,v,size=1):u.mem_write(k,v.to_bytes(size,'little'))
    def get(k,size=1):return int.from_bytes(u.mem_read(k,size),'little')
    def ram(k):return 0x8170+imm(d[k])
    def start(k):return next(a for a in range(k,0,-4) if d[a].startswith('addiu $sp, $sp, -'))
    def call(k):return imm(d[k])&0x7ffff
    def run(k):
        u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
        u.emu_start(BASE+k,BASE+0x60000,count=3000)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+0x60000,(i,hex(k))
    field=int(heat['power'],0)
    fault=int(m['fault'],0)
    def init(level=2):
        u.mem_write(0,bytes(0x6000))
        put(field,level)
        put(int(ref['screen'],0),int(ref['enabled_screens'][1:].split(',')[0]))
        put(m['tx'],1)
        put(m['operate'],1)
    def skip(c,*args):
        c.reg_write(UC_MIPS_REG_V0,0)
        c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    def bypass(fn):return u.hook_add(UC_HOOK_CODE,skip,begin=BASE+fn,end=BASE+fn)
    bypass(int(ref['queue'],0))
    x=dict(file=n)
    for mask,rows in m['sources'].items():
        k=int(rows[0][0],0)
        a=start(k)
        if mask=='0x10':
            size=imm(d[a+32])
            tbl=(imm(d[a+8])<<16)+imm(d[a+16])-BASE
            assert size in (120,132),(i,size)
            table=unpack_from('<%dI'%(size//4),b,tbl)
            t=ram(a+52)
            dif=ram(k-52)
            dest=ram(k-20)
            assert d[k-52].startswith('lw ') and d[k-20].startswith('sw ')
            init()
            put(t,40,2)
            run(a)
            assert get(dest,4)==table[2],(i,get(dest,4),table[2])
            scale=[]
            for sensor in range(151):
                put(t,sensor,2)
                run(a)
                value=get(dest,4)
                if not scale or scale[-1][1]!=value:scale.append([sensor,value])
            for lev in range(3):
                init(lev)
                put(t,40,2)
                for v in [table[lev]-1,table[lev]]:
                    put(dif,v,4)
                    run(a)
                    assert get(fault,4)==(16 if v==table[lev] else 0)
            x['module']=dict(site=hex(a),callers=[hex(addr) for addr,v in d.items() if v.startswith("jal ") and call(addr)==a],sensor=hex(t),delta=hex(dif),table=table,max_band0=scale)
        if mask=='0x8':
            cmp=next(j for j in range(k,k-52,-4) if d[j].startswith('sltiu '))
            t=ram(cmp-4)
            trip=imm(d[cmp])
            steps=[]
            for sensor in range(151):
                init()
                put(t,sensor,2)
                run(a)
                v=get(field)
                run(a)
                state=[v,get(fault,4)]
                if not steps or steps[-1][1:]!=state:steps.append([sensor]+state)
            assert steps[-1]==[trip,2,8],(i,steps)
            x['combiner']=dict(site=hex(a),callers=[hex(j) for j,v in d.items() if v.startswith('jal ') and call(j)==a],sensor=hex(t),steps=steps)
    hits=[k for k,v in d.items() if k<0x19000 and v.startswith('sltiu ') and imm(v) in [10500,11000,11200,12000]]
    if i==5:hits=[0xf1ec]
    if not hits:return x
    cmp=hits[0]
    a=start(cmp)
    if d[a-4].startswith('lbu '):a-=4
    end=next(k for k in range(cmp,cmp+768,4) if d[k]=='jr $ra')
    fns=[call(k) for k in range(a,end,4) if d[k].startswith('jal ')]
    clock=next(k for k in fns if d[k].startswith('lw $v0, ') and d[k+4]=='jr $ra')
    ticks=ram(clock)
    timer=clock+12
    assert timer in fns
    for fn in set(fns)-{fns[0],timer,clock}:bypass(fn)
    src=ram(cmp-4)
    threshold=12000 if i==5 else imm(d[cmp])
    sel=ram(a) if d[a].startswith('lbu ') else None
    delays=[]
    def probe(code,power,elapsed):
        init()
        if sel:put(sel,code)
        put(src,power,2)
        put(ticks,10,4)
        run(a)
        put(ticks,10+elapsed,4)
        run(a)
        return [get(field),get(fault,4)]
    for code in ([0,1,2,3,24,25,26,27,255] if sel else [0]):
        threshold=16000 if i==5 and code==3 else 12000 if i==5 else threshold
        changes=[]
        for delay in [0,2999,3000,3001,5001,7000,7001,15000,15001,30001,60000,60001,90000,90001,480000,480001,999999]:
            v=probe(code,threshold,delay)
            if not changes or changes[-1][1:]!=v:changes.append([delay]+v)
        assert probe(code,threshold-1,999999)==[2,0]
        delays.append([code,changes])
    x['duty']=dict(calls=[hex(k) for k,v in d.items() if v.startswith('jal ') and call(k)==a],entry=hex(a),signal=hex(src),threshold=threshold,selector=hex(sel) if sel else '',delays=delays)
    return x
if __name__=='__main__':
    refs={x['file']:x for x in csv.DictReader(open('guard-swr.csv')) if x['path']=='pin'}
    with open('guard-limits.jsonl','w') as out:
        for (i,n,p),m,h in zip(images(sys.argv[1]),map(json.loads,open('guard-map.jsonl')),map(json.loads,open('guard-heat.jsonl'))):
            assert n==m['file']==h['file']
            x=limits(i,n,group(p,0),m,h,refs[n])
            out.write(json.dumps(x)+'\n')
            print(i,x.get('duty',{}).get('delays',['_'])[0],flush=True)
