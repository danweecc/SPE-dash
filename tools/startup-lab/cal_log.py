"""Exercise the actual key scanner and menu from standby, on disposable boards."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys
from calibration import records
from service import spans
def run(job):
    i,n,a,b,mark,ordinary=job
    r=Rig((a,b));m=r.m
    if n.endswith('pk4'):m.ee[156]=61
    m.ee[mark]=1
    m.ee[0x805f]=117
    m.ee[0x8080]=101
    m.ee[0x80dd:0x80e1]=bytes([239,3,0,0])
    rows=[]
    def step(key,t):
        m.changes.clear()
        r.advance(r.time+t)
        rows.append(dict(key=key,marker=m.ee[mark],lcd='|'.join(s.strip(' ~') for s in m.screen()),writes=[x[1:] for x in m.changes]))
    step('boot',1950)
    for k in [17]+[16]*(7 if i==9 else 8)+[17]:
        r.press(k);step(k,320)
    before=bytes(m.ee)
    if ordinary and 'LOG' in rows[-1]['lcd']:
        m.key=[r.keys[9],r.keys[13]];r.release=r.time+800
        step('TUNE+OPERATE',1200)
        after=bytes(m.ee)
    elif 'LOG' in rows[-1]['lcd']:
        m.key=[r.keys[4],r.keys[10]];r.release=r.time+1250
        step('ANT+OFF',1450)
        step('settle',2100)
        after=bytes(m.ee)
        r=Rig((a,b),after);m=r.m
        step('reboot',1950)
        r.press(13);step(13,550)
        m.key=[r.keys[8],r.keys[12]];r.release=r.time+1180
        step('DISPLAY+C+',1350)
    else:after=before
    return dict(file=n,marker=hex(mark),states=rows,changed=spans(j for j,(u,v) in enumerate(zip(before,after)) if u!=v))
if __name__=='__main__':
    ordinary='ordinary' in sys.argv[2:]
    tr=records('cal-accept')
    from pathlib import Path
    path=Path('cal-ordinary.jsonl' if ordinary else 'cal-log.jsonl')
    done={r['file'] for r in map(json.loads,path.read_text().splitlines())} if path.exists() and '--resume' in sys.argv else set()
    jobs=[(i,n,group(p,0),group(p,1),int(tr[i]['marker'],16),ordinary) for i,n,p in images(sys.argv[1]) if tr[i]['marker'] and n not in done]
    with ProcessPoolExecutor(8) as pool,path.open('a' if done else 'w') as f:
        for x in pool.map(run,jobs):
            print(json.dumps(x),file=f,flush=True)
