"""Observe real boot read arguments and TX boundaries with the optional PA model."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,sys,json
from guard_cal import BASE,UC_HOOK_CODE,UC_MIPS_REG_A0,UC_MIPS_REG_A1,UC_MIPS_REG_RA
from collections import defaultdict

def probe(job):
    name,a,b,fn=job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith('pk4'):m.ee[156]=61
    reads=defaultdict(list)
    def capture(u,pc,*args):
        k=u.reg_read(UC_MIPS_REG_A0)
        if 0x805f<=k<=0x80e0:
            reads[hex(k)].append([hex(u.reg_read(UC_MIPS_REG_A1)&65535),hex(u.reg_read(UC_MIPS_REG_RA)-BASE-8)])
    h=m.u.hook_add(UC_HOOK_CODE,capture,begin=BASE+fn,end=BASE+fn)
    r.advance(1950)
    m.u.hook_del(h)
    r.press(13)
    r.advance(2500)
    events=[]
    last={}
    def watch(dt):
        end=r.time+dt
        while r.time<end:
            r.step()
            state=dict(RF1=m.lines.get(5,0)>>1&1,ALC=m.lines.get(6,0)&3,RA6=m.lines.get(0,0)>>6&1,
                       SEL=p.lines.get(6,0)&3,RF0=p.lines.get(5,0)&1,level=r.board.power_index,
                       P0=m.pots[0],P1=m.pots[1],filter=r.board.filters.command,
                       K7=(m.i2c.chips[33].word>>7)&1 if 33 in m.i2c.chips else -1)
            for k,v in state.items():
                if last.get(k)!=v:events.append([r.time,k,v])
            last.update(state)
    watch(1)
    samples=[]
    for n in range(4):
        if n:
            r.press(11)
            watch(530)
        if r.board.power_index in [s['level'] for s in samples]:continue
        def key(k):
            events.append([r.time,'PTT',k])
            r.setptt(k)
        key(1)
        watch(95)
        samples.append(dict(t=r.time,**last))
        key(0)
        watch(250)
        if len(samples)==3:break
    key(2)
    watch(180)
    second=dict(t=r.time,**last)
    key(0)
    watch(300)
    events.extend([t,'SPI2',v&3] for _,t,_,v,*_ in r.trace if v>>26==16 and t>=2500)
    return dict(file=name,reads=reads,events=sorted(events,key=lambda e:e[0]),samples=samples,second=second,final=last)

if __name__=='__main__':
    fn={x['file']:int(x['read'],0) for x in map(json.loads,open('guard-cal.jsonl'))}
    jobs=[(n,group(p,0),group(p,1),fn[n]) for i,n,p in images(sys.argv[1])]
    with ProcessPoolExecutor(4) as pool,open('guard-edges.jsonl','w') as out:
        for e in pool.map(probe,jobs):
            out.write(json.dumps(e)+'\n')
            out.flush()
