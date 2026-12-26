"""Compare read-only reports against paired real loader output, using a stress fixture."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys
from calibration import snapshot,profiles,inspect
from lab import PC
from hashlib import sha256
def run(job):
    i,n,a,b=job
    r=Rig((a,b));m=r.m
    if n.endswith('pk4'):m.ee[156]=61
    t=profiles()[m.spec['sha']]['t']
    for j,x in enumerate(t['rows']):
        k=x['ee'];key=x['field']
        if key.endswith(' 10') and n.endswith('pk1'):continue
        if key.startswith('P0'):m.ee[k]=251+j%5
        elif key.startswith('RF'):m.ee[k]=201+j%54
        elif key=='I offset':m.ee[k]=100
        elif key=='I gain':m.ee[k]=49
        elif key=='V gain':m.ee[k:k+2]=(1201).to_bytes(2,'little')
        elif key=='Timer trim':m.ee[k]=21
    m.ee[0x80df:0x80e1]=bytes([i%2,i%2])
    pre=bytes(m.ee)
    prior=inspect(m.spec['sha'],pre)
    r.advance(1950)
    def state():
        return (r.time,len(r.trace),m.u.reg_read(PC),r.p.u.reg_read(PC),len(m.changes),
                sha256(bytes(m.ee)+bytes(m.u.mem_read(0,65536))+bytes(r.p.u.mem_read(0,65536))).hexdigest())
    before=state()
    report=snapshot(r)
    assert state()==before
    diffs=[x for x in report['rows'] if 'differs' in x['result']]
    stores=[(k,v) for _,k,old,v in report['events']]
    planned=[(hex(int(k,16)),v) for k,v in prior['next_writes'].items()]
    return dict(file=n,stores=stores,planned=planned,diffs=diffs,checked=sum(x['live']!=None and x['expected']!=None for x in report['rows']),
        read_only=True,boot='|'.join(x.strip(' ~') for x in m.screen()))
if __name__=='__main__':
    with ProcessPoolExecutor(7) as pool,open('cal-check.jsonl','w') as f:
        for x in pool.map(run,[(i,n,group(p,0),group(p,1)) for i,n,p in images(sys.argv[1])]):
            print(json.dumps(x),file=f,flush=True)
