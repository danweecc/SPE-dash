"""Dual PIC32 board comparison. No hardware or firmware writes outside virtual RAM."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys, json, csv
from lab import Rig, PC, BASE
from fw import images, group


def run(item):
    name, main, peer, identity = item
    r = Rig((main, peer))
    m, p = r.m, r.p
    m.ee[156] = identity
    events, rows = [], []
    class Trace(dict):
        def __init__(self, cpu):
            self.cpu = cpu
            super().__init__(cpu.lines)
        def __setitem__(self, k, v):
            mask = ({0:64,5:3,6:3} if self.cpu is m else {5:1,6:3}).get(k,0)
            if (v ^ self.get(k,0)) & mask:
                events.append([r.time, ('M' if self.cpu is m else 'P')+'ABCDEFG'[k],
                               hex(self.cpu.u.reg_read(PC)-BASE),v & mask])
            super().__setitem__(k,v)
    m.lines, p.lines = Trace(m),Trace(p)
    spi = []
    def step(label, ticks):
        start = r.time
        r.advance(start+ticks)
        spi.extend([t,hex(pc),hex(v)] for t,pc,v in m.spi1)
        m.spi1.clear()
        rows.append(dict(file=name,id=hex(identity),phase=label,t=r.time,code=r.board.power_index,
                         pot0=m.pots[0],pot1=m.pots[1],bias=m.lines.get(5,0)>>1&1,alc=m.lines.get(6,0)&3,
                         ra6=m.lines.get(0,0)>>6&1,rf0=p.lines.get(5,0)&1,sel=p.lines.get(6,0)&3,
                         pm=m.pm,led=hex(m.led),exp=' '.join(f'{a:02x}={bytes(d.reg[20:22]).hex()}' for a,d in m.i2c.chips.items()),
                         screen='|'.join(x.strip(' ~') for x in m.screen())))
    step('boot',1950)
    r.press(13)
    step('operate',550)
    for j in range(3):
        if j:
            r.press(11)
            step('power',550)
        events.append([r.time,'PTT','request',1])
        r.setptt(1)
        step('tx',200)
        m.adc[0]=m.adc[2]=160
        step('rf',150)
        m.adc[0]=m.adc[2]=0
        r.setptt(0)
        events.append([r.time,'PTT','request',0])
        step('rx',300)
    frames = [[t,hex(b)] for _,t,a,b,*_ in r.trace if b>>26==16]
    return dict(rows=rows,events=events,spi=spi,frames=frames)


if __name__ == '__main__':
    jobs = [(n,group(p,0),group(p,1),61 if n.endswith('pk4') else 255)
            for _,n,p in images(sys.argv[1])]
    with ProcessPoolExecutor(5) as pool,open('pa-traces.jsonl','w') as f,open('pa-samples.csv','w',newline='') as g:
        for i,data in enumerate(pool.map(run,jobs)):
            if not i:
                w=csv.DictWriter(g,data['rows'][0].keys())
                w.writeheader()
            w.writerows(data['rows'])
            f.write(json.dumps(data)+'\n')
            f.flush()
            g.flush()
            print(data['rows'][0]['file'],flush=True)
