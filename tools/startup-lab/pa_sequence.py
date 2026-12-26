"""Correlate board commands and PTT with a known P0 test pattern."""
from pa_matrix import Rig, images, group, ProcessPoolExecutor, sys, json
from pathlib import Path


def probe(job):
    name, a,b, seed = job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith('pk4'):
        m.ee[156]=61
    if seed:
        stride=10 if name.endswith('pk1') else 11
        for level in range(3):
            for i in range(stride):
                m.ee[0x805f+stride*level+i]=60+30*level+i
    events=[]
    def emit(label, value):
        events.append([r.time,label,value])
    prev={}
    def advance(t):
        while r.time<t:
            r.step()
            if r.time<1920:
                continue
            state=dict(bias=m.lines.get(5,0)>>1&1,alc=m.lines.get(6,0)&3,sel=p.lines.get(6,0)&3,
                       rf0=p.lines.get(5,0)&1,pm=m.pm,led=m.led,level=r.board.power_index)
            for cpu,letter in [(m,'M'),(p,'P')]:
                for addr,d in cpu.i2c.chips.items():
                    state[letter+hex(addr)]=hex(d.word)
            for k,v in state.items():
                if v!=prev.get(k):
                    emit(k,v)
            prev.update(state)
            while m.spi1:
                when,pc,v=m.spi1.popleft()
                events.append([when,'SPI1',hex(v)])
    advance(1950)
    r.press(13)
    advance(2500)
    for i in range(3):
        if i:
            r.press(11)
            advance(r.time+560)
        r.setptt(1)
        emit('PTT',1)
        advance(r.time+90)
        emit('lcd',m.screen()[-1])
        r.setptt(0)
        emit('PTT',0)
        advance(r.time+260)
    r.press(3)
    emit('BAND+',1)
    advance(r.time+500)
    emit('lcd',m.screen()[-1])
    r.setptt(2)
    emit('PTT',2)
    advance(r.time+180)
    emit('lcd',m.screen()[-1])
    r.setptt(0)
    emit('PTT',0)
    advance(r.time+300)
    events.extend([t,'SPI2',hex(b)] for _,t,a,b,*_ in r.trace if b>>26==16)
    return dict(name=name,pattern=seed,events=sorted(events,key=lambda x:x[0]))


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),v) for i,n,p in images(sys.argv[1]) if i in [7,8,6,5] for v in [False,True]]
    with ProcessPoolExecutor(4) as pool:
        Path('pa-sequence.json').write_text(json.dumps(list(pool.map(probe,jobs)),indent=1))
