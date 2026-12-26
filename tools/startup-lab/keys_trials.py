"""Matrix trials on disposable paired boards. Supply the Menu Lab path."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys
from service import spans
def run(job):
    i,n,a,b,case=job
    if (case=='time' and i not in (4,5,9,10)) or (case=='classic' and i not in (11,24)):return dict(file=n,case=case,states=[])
    if case in ('two','report') and i not in (4,5,10):return dict(file=n,case=case,states=[])
    r=Rig((a,b));m=r.m
    if n.endswith('pk4'):m.ee[156]=61
    rows=[]
    r.advance(1950)
    m.ee[0x8001:0x8003]=bytes([99,27])
    def step(k,t=350):
        m.changes.clear()
        if isinstance(k,list):
            m.key=[r.keys[j] for j in k];r.release=r.time+t-170
        elif k:r.press(k,hold=125 if k==12 else None)  # Preserve the original short-tap controls.
        r.advance(r.time+t)
        rows.append(dict(key=k,lcd='|'.join(s.strip(' ~') for s in m.screen()),writes=[x[1:] for x in m.changes[:60]],count=len(m.changes),addresses=spans(int(x[1],16) for x in m.changes)))
    short=i in (9,11,24)
    def menu(pos):
        step(17)
        for _ in range(pos-int(short)):step(16)
        step(17)
    if case=='time' and i in (4,5,9,10):
        menu(11)
        step([10,4],2700)
    if case=='classic' and i in (11,24):
        menu(8)
        step([9,13],1400)
    if case=='report':
        for k in [13,12,12,[12,8],16,8,6,3,12,13]:
            step(k,1370 if type(k)==list else 680)
    if case=='two':
        step([12,8],1350)
        for k in [13,8,16,12,12,[12,8],16,13]:
            step(k,1370 if type(k)==list else 670)
    if case=='manual':
        menu(3)
        for k in [[11,8],[11,7],[14,8],[14,7],[11,6],[11,5],[14,6],[14,5]]:step(k,420)
        step(12,900)
    if case=='log':
        step([12,1],1370)
        step([11,7],425)
        menu(8)
        for k in [12,14,13,[12,6],12,17]:step(k,1400 if type(k)==list else 720)
    if case=='extra':
        step([12,8],1390)
        r.setptt(1)
        step(0,450)
        step(16)
        step(15)
        r.setptt(0)
        step(0,600)
        step(14,750)
        step(14,750)
        step([12,5],1600)
        step(12,700)
    if case=='config' and not short:
        menu(0)
        step([10,4],2600)
    return dict(file=n,case=case,states=rows)
if __name__=='__main__':
    with ProcessPoolExecutor(7) as pool:
        for case in sys.argv[2:]:
            with open('keys-'+case+'.jsonl','w') as f:
                for x in pool.map(run,[(i,n,group(p,0),group(p,1),case) for i,n,p in images(sys.argv[1])]):
                    print(json.dumps(x),file=f,flush=True)
