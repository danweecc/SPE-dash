from pa_matrix import *
from observer import Heat,Observer
def one(job):
    name,a,b=job
    try:
        r=Rig((a,b))
        if name.endswith('pk4'):r.m.ee[156]=61
        r.heat=Heat(r,24,10,100)
        r.advance(1950)
        r.observer=o=Observer(r)
        r.press(13)
        r.advance(2500)
        r.setptt(1)
        r.advance(2650)
        before=o.last
        r.board.faults.add('Drive trip')
        r.advance(4200)
        return dict(file=name,initial=before,final=o.last,events=list(o.log),flags=o.issues,temp=r.heat.temp)
    except Exception as e:return dict(file=name,error=repr(e))
if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool,open('observer-runs.jsonl','w') as f:
        for row in pool.map(one,[(n,group(p,0),group(p,1)) for i,n,p in images(sys.argv[1])]):print(json.dumps(row),file=f,flush=True)
