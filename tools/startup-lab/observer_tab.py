"""Optional stimulus and passive comparison in the RF bench."""
from panel import row,label,btn,field,TEAL,GOLD,SUB,BG,filedialog
from observer import Heat,Observer
import json
class ObserverTab:
    def __init__(self,ui,frame):
        self.ui=ui
        label(row(frame,BG),'Thermal simulation   /   independent comparison',TEAL,12)
        label(row(frame),'Illustrative temperatures and timing. The observer cannot inhibit TX.',GOLD)
        w=row(frame)
        self.fields=[]
        for name,v in [('Ambient C',24),('Heat speed x',1),('Extra PA W',0)]:
            label(w,name,SUB)
            self.fields.append(field(w,str(v),6))
        w=row(frame)
        btn(w,'Start / reset heat',self.start)
        btn(w,'Release sensors',self.release)
        btn(w,'Observe',self.observe)
        btn(w,'Stop observer',self.stop)
        btn(w,'Export events',self.export)
        self.state=label(row(frame),'',TEAL,10,True)
        self.state.configure(height=7,justify='left',anchor='nw')
        self.events=label(row(frame),'',SUB,9,True)
        self.events.configure(height=6,justify='left',anchor='nw')
        self.draw()
    def start(self):
        r=self.ui.r
        heat=Heat(r,*[float(v.get()) for v in self.fields])
        if r.heat:heat.saved=r.heat.saved
        r.heat=heat
    def release(self):
        r=self.ui.r
        if r.heat:r.heat.release(r)
        r.heat=None
    def observe(self):
        r=self.ui.r
        r.observer=Observer(r)
    def stop(self):
        self.ui.r.observer=None
    def export(self):
        r=self.ui.r
        if not r.observer:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')])
        if path:
            with open(path,'w',encoding='utf8') as f:
                json.dump(dict(sha=r.m.spec['sha'],events=list(r.observer.log)),f,indent=2)
    def draw(self):
        r=self.ui.r
        o,h=r.observer,r.heat
        lines=['Thermal ADCs released']
        events=[]
        if h:
            lines=['PA %.1f   sink %.1f   combiner %.1f   supply %.1f C   fan %.0f%%'%(*h.temp,100*h.fan)]
        if o and o.last:
            x=o.last
            lines+=['ADC  T / T2 / combiner / RF / V / I    '+str(x['adc']),
                    'K7 %d   bias %d   OPERATE %d   TX %d   mask %s'%(x['k7'],x['bias'],x['op'],x['tx'],x['fault']),
                    'Reference cap or trip   '+x['reference']+'     level   '+str(x['level']),
                    'Flags %d    '%o.issues+(', '.join(x['flags']) or 'none active')]
            for v in list(o.log)[-6:]:
                events.append('%8.1f   bias %d  K7 %d  OP %d  %-10s  %s'%(v['t'],v['bias'],v['k7'],v['op'],v['reference'],', '.join(v['flags'])))
        else:lines+=['Waiting for execution' if o else 'Observer off']
        self.state.config(text='\n'.join(lines))
        self.events.config(text='\n'.join(events))
