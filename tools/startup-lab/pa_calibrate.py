"""Counterfactual EEPROM settings and open-loop ADC tests, offline only."""
from pa_matrix import Rig, images, group, ProcessPoolExecutor, sys, json
from pathlib import Path


def trial(job):
    name, a,b, override = job
    r = Rig((a,b))
    m,p=r.m,r.p
    if name.endswith('pk4'):
        m.ee[156]=61
    if override:
        m.ee[0x80a3:0x80a6]=bytes([91,154,219])
    out=[]
    def snap(tag,dt):
        r.advance(r.time+dt)
        out.append(dict(tag=tag,t=r.time,code=r.board.power_index,adc=m.adc[:4],peer=p.adc[:6],
                        pots=m.pots.copy(),bias=m.lines[5]>>1&1,display=m.screen()))
    snap('boot',1950)
    r.press(13)
    snap('operate',550)
    for j in range(3):
        if j:
            r.press(11)
            snap('power',550)
        r.setptt(1)
        snap('tx',180)
        if not j and not override:
            for main0,main2,volts,current in [(0,100,300,20),(100,0,450,40),(160,0,550,60),(220,0,620,80)]:
                m.adc[0],m.adc[2]=main0,main2
                p.adc[1],p.adc[2]=volts,current
                snap('sweep',480)
            m.adc[0]=m.adc[2]=p.adc[1]=p.adc[2]=0
        r.setptt(0)
        snap('rx',330)
    return dict(name=name,override=override,samples=out)


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),v) for i,n,p in images(sys.argv[1]) if i in [7,8,6,5] for v in [False,True]]
    with ProcessPoolExecutor(4) as pool:
        Path('pa-adc.json').write_text(json.dumps(list(pool.map(trial,jobs)),indent=1))
