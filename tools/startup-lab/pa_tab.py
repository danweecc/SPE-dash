"""PA supply simulation controls in RF & I/O."""
from panel import row,label,btn,field,TEAL,GOLD,SUB,BG
from pa_supply import Settings,profiles,configure

class PATab:
    def __init__(self,u,parent):
        self.u=u
        self.last=None
        self.name=label(row(parent,BG),'',TEAL,11)
        label(row(parent),'Synthetic PSU and current sensor   •   Examples only',GOLD)
        label(row(parent),'RF0 enables the rail. RF1 enables bias and the test load.',SUB)
        self.edits={}
        self.labels={}
        for title,keys in [
            ('Supply V',('LOW','MID','MAX')),('P1 codes',('L','M','H')),
            ('Time constants (ticks)',('rise','fall')),('DC model',('ohms','bias A')),
            ('Test load',('extra A','sensor x'))]:
            w=row(parent)
            label(w,title).configure(width=19)
            for key in keys:
                self.labels[key]=label(w,key,SUB)
                self.edits[key]=field(w,'',5)
        w=row(parent)
        btn(w,'Example values',self.reset)
        btn(w,'Apply simulation',self.apply,'#156558')
        btn(w,'Release ADCs',lambda:configure(self.u.r.board))
        self.live=label(row(parent),'',TEAL,11,True)
        self.live.configure(height=5,justify='left')
        label(row(parent),'PA current limit and efficiency come from Power and faults.',SUB)
        label(row(parent),'Extra A draws current in TX without adding RF. It can trip protection.',SUB,9)
        label(row(parent),'This tab drives CPU2 AN1/2 even with Load & heat disabled.',SUB,9)
        self.draw()

    def reset(self):
        p=self.info
        for j,(e,v) in enumerate(zip(self.edits.values(),[*p['volts'],*(p['codes'] or ['-']*3),60,300,.05,.5,0,1])):
            e.config(state='normal')
            e.delete(0,'end')
            e.insert(0,str(v))
            if p['two'] and 3<=j<6:e.config(state='disabled')

    def apply(self):
        r=self.u.r
        if self.last is not r.board:
            self.draw()
            raise ValueError('Review the newly loaded build before applying')
        v=[e.get() for e in self.edits.values()]
        configure(r.board,Settings(tuple(map(float,v[:3])),() if self.info['two'] else tuple(map(int,v[3:6])),*map(float,v[6:])))

    def draw(self):
        r=self.u.r
        b=r.board
        if self.last is not b:
            self.info=profiles()[r.m.spec['sha']]
            self.last=b
            pk5=self.info['file'].endswith('pk5')
            self.labels['MID'].config(text='FULL' if pk5 else 'MID')
            self.labels['MAX'].config(text='Upper knot' if pk5 else 'MAX')
            self.name.config(text=self.info['file']+'    /    '+('Relay selection' if self.info['two'] else 'P1 interpolation'))
            self.reset()
        q=b.pa_model
        if not q:
            self.live.config(text='Released   |   Manual or legacy ADC inputs')
            return
        m=r.m
        self.live.config(text=(
            f"{q.command}    target {q.target:.1f} V    rail {b.vout:.2f} V\n"
            f"PA {b.amps:.2f} A   AN1 {r.p.adc[1]}   AN2 {r.p.adc[2]}  "+('CLIPPED' if q.saturated else '')+'\n'
            f"RF0 {int(b.rc)}  RF1 {m.lines.get(5,0)>>1&1}  RA6 {m.lines.get(0,0)>>6&1}  ALC {m.lines.get(6,0)&3:02b}\n"
            f"P0 {m.pots[0]}    P1 {m.pots[1]}   temp byte {m.c.get(q.info['temperature'])&255}\n"
            f"TX {m.c.get(q.info['tx'])&255}    OPERATE {m.c.get(q.info['op'])&255}    sensor gain {q.cfg.sensor:g}"))
