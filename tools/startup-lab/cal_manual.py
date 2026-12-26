"""Manual tune screen context for the hidden chord. Disposable virtual EEPROM only."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys
def run(job):
    i,n,a,b=job
    r=Rig((a,b));m=r.m
    if n.endswith('pk4'):m.ee[156]=61
    m.ee[0x80d9]=3;m.ee[0x80df]=0
    rows=[]
    def step(key,t):
        m.changes.clear()
        r.advance(r.time+t)
        rows.append(dict(key=key,lcd='|'.join(s.strip(' ~') for s in m.screen()),writes=[x[1:] for x in m.changes]))
    step('boot',1950)
    for k in [17]+[16]*(2 if i in (9,11,24) else 3)+[17]:
        r.press(k);step(k,430)
    if 'MANUAL' in rows[-1]['lcd']:
        m.key=[r.keys[8],r.keys[12]];r.release=r.time+1180
        step('DISPLAY+C+',1350)
        for k in (16,15,12):
            r.press(k);step(k,480)
    return dict(file=n,states=rows)
if __name__=='__main__':
    with ProcessPoolExecutor(7) as pool,open('cal-manual.jsonl','w') as f:
        for x in pool.map(run,[(i,n,group(p,0),group(p,1)) for i,n,p in images(sys.argv[1])]):
            print(json.dumps(x),file=f,flush=True)
