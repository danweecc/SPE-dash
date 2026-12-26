"""Paired application measurements on disposable virtual EEPROMs."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys
import csv
from guard_cal import UC_HOOK_CODE,BASE,UC_MIPS_REG_A0,UC_MIPS_REG_A1

def probe(job):
    n,a,b,c,mark,mode=job
    r=Rig((a,b))
    if n.endswith('pk4'):r.m.ee[156]=61
    marker=int(mark,16) if mark else None
    if marker and mode=='zero':r.m.ee[marker]=0
    gate=int(c['edit']['gate'],16) if c['edit'] else 0x2c2
    reads={}
    def capture(u,pc,*unused):
        k=u.reg_read(UC_MIPS_REG_A0)
        if k==marker or 0x805f<=k<=0x80a5:reads.setdefault(hex(k),[]).append(u.reg_read(UC_MIPS_REG_A1)&65535)
    pc=BASE+int(c['read'],16)
    hook=r.m.u.hook_add(UC_HOOK_CODE,capture,begin=pc,end=pc)
    result=dict(file=n,mode=mode,gate=gate,marker=mark,reads=reads,states=[])
    def step(label,t):
        m=r.m
        m.changes.clear()
        r.advance(r.time+t)
        result['states'].append(dict(label=label,lcd='|'.join(x.strip(' ~') for x in m.screen()),
            writes=[list(x[1:]) for x in m.changes],gate=m.u.mem_read(gate,1)[0] if gate else None,
            marker=m.ee[marker] if marker else None))
    def enter():
        r.press(13);step('operate',550)
        r.m.key=[r.keys[8],r.keys[12]];r.release=r.time+1180
        step('chord',1350)
    step('boot',1950)
    r.m.u.hook_del(hook)
    result['ram']={k:[r.m.u.mem_read(x,1)[0] for x in v] for k,v in reads.items()}
    enter()
    if marker and mode!='zero':
        for key in ([16,17,16,17] if mode=='accept' else [15,17]):
            r.press(key);step(str(key),600)
        if mode=='accept':
            r.press(13);step('leave',600)
            r=Rig((a,b),bytes(r.m.ee))
            step('cold',1950);enter()
    if mode=='legacy':
        r.press(13);step('leave',600)
    return result

if __name__=='__main__':
    mode=sys.argv[2]
    assert mode in ('accept','zero','no','legacy')
    with open('service-access.csv') as f:marks={x['file']:x['marker'] for x in csv.DictReader(f)}
    with open('guard-cal.jsonl') as f:cal={x['file']:x for x in map(json.loads,f)}
    jobs=[(n,group(p,0),group(p,1),cal[n],marks[n],mode) for i,n,p in images(sys.argv[1]) if (i in (11,24) if mode=='legacy' else mode=='accept' or i in (5,6,7,9))]
    with ProcessPoolExecutor(7) as pool,open('cal-'+mode+'.jsonl','w') as f:
        for x in pool.map(probe,jobs):print(json.dumps(x),file=f,flush=True)
