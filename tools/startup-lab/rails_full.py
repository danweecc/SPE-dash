"""Independent sweeps at each POWER setting. All ADC inputs are synthetic."""
from pa_matrix import Rig, images, group, ProcessPoolExecutor, sys, json
from pathlib import Path


def trial(job):
    name,a,b=job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith("pk4"):
        m.ee[156]=61
    out=[]
    def sample(tag,dt):
        start=r.time
        r.advance(start+dt)
        v=[(w&1023,w>>16&1023) for _,t,_,w,*rest in reversed(r.trace) if t>=start and w>>26==2]
        out.append(dict(tag=tag,t=r.time,an1=p.adc[1],an2=p.adc[2],pair=v[0] if v else None,
                        level=r.board.power_index,led=m.led,bias=m.lines.get(5,0)>>1&1,
                        rf0=p.lines.get(5,0)&1,sel=p.lines.get(6,0)&3,pots=m.pots.copy(),lcd=m.screen()))
    sample('boot',1950)
    r.press(13)
    sample('operate',550)
    for j in range(4):
        if j:
            r.press(11)
            sample('power',530)
        if any(x['level']==r.board.power_index for x in out if x['tag']=='ref'):
            continue
        r.setptt(1)
        for v,i,tag in [(500,0,'ref'),(1023,0,'highV'),(0,0,'zeroV'),(500,0,'return'),(500,1023,'highI')]:
            p.adc[1],p.adc[2]=v,i
            sample(tag,350)
        r.setptt(0)
        p.adc[1]=p.adc[2]=0
        sample('rx',360)
        if len(set(x['level'] for x in out if x['tag']=='ref'))==3:break
    return dict(name=name,rows=out)


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1)) for i,n,p in images(sys.argv[1])]
    with ProcessPoolExecutor(5) as pool,open('rails-full.jsonl','w') as f:
        for d in pool.map(trial,jobs):
            f.write(json.dumps(d)+'\n')
            f.flush()
            print(d['name'],[x['bias'] for x in d['rows'] if x['tag']=='highI'],flush=True)
