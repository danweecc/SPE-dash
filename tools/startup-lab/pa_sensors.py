"""Individual simulated inputs under PTT. Fixed 40 m. No host peripherals."""
from pa_matrix import Rig, images, group, ProcessPoolExecutor, sys, json
from pathlib import Path


def trial(job):
    name,a,b=job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith("pk4"):
        m.ee[156]=61
    r.advance(1950)
    r.press(13)
    r.advance(2500)
    r.setptt(1)
    out=[]
    def sample(label):
        r.advance(r.time+460)
        out.append(dict(label=label,t=r.time,lcd=m.screen(),pots=m.pots.copy(),bias=m.lines[5]>>1&1))
    sample('base')
    for chip, label, ch, steps in [(m,'M',5,[72,100,140]),(p,'P',2,[40,80]),(p,'P',3,[40]),(p,'P',4,[40]),(p,'P',5,[40])]:
        for v in steps:
            chip.adc[ch]=v
            sample(f'{label}{ch}={v}')
        chip.adc[ch]=0
    p.adc[1]=350
    r.press(12)
    sample('DISPLAY P1=350')
    p.adc[1]=600
    sample('DISPLAY P1=600')
    return dict(name=name,samples=out)


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1)) for i,n,p in images(sys.argv[1]) if i in [7,8,6,5]]
    with ProcessPoolExecutor(4) as pool:
        Path('pa-sensors.json').write_text(json.dumps(list(pool.map(trial,jobs)),indent=1))
