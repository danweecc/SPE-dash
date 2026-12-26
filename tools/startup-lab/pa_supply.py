"""Optional offline PA supply. No physical interface. Times are simulated ticks."""
from dataclasses import dataclass
from pathlib import Path
import json, math, csv
from functools import lru_cache

@lru_cache(maxsize=1)
def profiles():
    root=Path(__file__).resolve().parent
    def rows(name):
        with (root/name).open(encoding="utf-8-sig") as f:
            return {r['file']:r for r in map(json.loads,f)}
    maps=rows("guard-map.jsonl")
    cal=rows("guard-cal.jsonl")
    out={}
    with (root/'rails-builds.csv').open(encoding='utf-8-sig') as f:
        for x in csv.DictReader(f):
            n=x['file']
            m=maps[n]
            d=cal[n]['rows'][0]
            two=n.endswith('pk1')
            knots=() if two else tuple(int(a) for a in x['P1_LMH'].split('/'))
            sha=m['main_sha256']
            files=out.get(sha,{}).get('files',())+(n,)
            label=n if len(files)==1 else 'June V3 1.3K / 1.5K'
            out[sha]=dict(file=label,files=files,two=two,taurus=n.endswith('pk4'),codes=knots,
                volts=(30.,35.,48.) if two else (32.,38.,48.),
                gain=d['mul_ram']/100,tx=m['tx'],op=m['operate'],temperature=m['temp'])
    for sha,row in json.loads((root/'extra-profiles.json').read_text()).items():
        data=row['supply']
        for key in ('files','codes','volts'):data[key]=tuple(data[key])
        out[sha]=data
    return out

@dataclass(frozen=True)
class Settings:
    volts: tuple
    codes: tuple
    rise: float=60
    fall: float=300
    resistance: float=.05
    bias: float=.5
    load: float=0
    sensor: float=1
    def __post_init__(self):
        if len(self.volts)!=3 or not 0<self.volts[0]<=self.volts[1]<=self.volts[2]<=79:
            raise ValueError('Specify three ordered simulation voltages above 0 and up to 79 V')
        if self.codes and (len(self.codes)!=3 or not 0<=self.codes[0]<self.codes[1]<self.codes[2]<=255 or
                           any(int(k)!=k for k in self.codes)):
            raise ValueError('P1 knots must be three increasing bytes')
        for key,lo,hi in [('rise',0,10000),('fall',0,10000),('resistance',0,10),('bias',0,100),
                          ('load',0,100),('sensor',.01,10)]:
            if not lo<=getattr(self,key)<=hi:raise ValueError(f'{key} must be within {lo} to {hi}')

class Supply:
    def __init__(self,board,settings):
        self.info=profiles()[board.r.m.spec['sha']]
        if self.info['two']==bool(settings.codes):raise ValueError('Use relay selection on 2K only')
        self.cfg=settings
        self.saved=board.r.p.adc[1:3]
        self.rail=self.target=self.current=self.out=0.
        self.command='Waiting'
        self.saturated=False
        self.enabled=False

    def select(self,r):
        volts=self.cfg.volts
        if self.info['two']:
            sel=r.p.lines.get(6,0)&3
            self.command=f'RG1:0 {sel:02b}'
            if sel==2:
                self.command+=' unknown, hold'
                return self.target
            return volts[{3:0,1:1,0:2}[sel]]
        code=r.m.pots[1]
        self.command=f'P1 {code}'
        if code is None:return 0.
        a,b,c=self.cfg.codes
        x,y,z=volts
        if code<=a:return x
        if code>=c:return z
        if code<b:return x+(y-x)*(code-a)/(b-a)
        return y+(z-y)*(code-b)/(c-b)

    def step(self,b):
        r=b.r
        valid=5 in r.p.lines and bool(r.p.lines[5]&1)==self.info['two']
        self.enabled=b.pa and b.live and not b.alarm and valid
        self.target=self.select(r) if self.enabled else 0.
        if not self.enabled:self.command="RF0 / PA off"
        tau=self.cfg.rise if self.target>self.rail else self.cfg.fall
        self.rail+=(self.target-self.rail)*(-math.expm1(-r.delta/36000/tau) if tau else 1)
        if self.rail<.001:self.rail=0.
        self.out=0.
        self.current=0.
        b.vout=self.rail
        b.amps=b.alc=0.
        self.draw(b,0)

    def draw(self,b,watts):
        r=b.r
        biased=self.enabled and self.rail>0 and not r.m.lines.get(5,2)&2
        fixed=(self.cfg.bias+self.cfg.load) if biased else 0.
        demand=watts if biased and not b.trip else 0.
        R=self.cfg.resistance
        # Stable branch of V = Voc - R I and I = Ifixed + P/(eff V).
        limit=min(b.limit,self.rail/R if R else b.limit)
        fixed=min(fixed,limit)
        cap=min(limit,(self.rail/R+fixed)/2) if R else limit
        self.out=min(demand,(cap-fixed)*max(0,self.rail-cap*R)*b.eff)
        head=self.rail-R*fixed
        disc=max(0,head*head-4*R*self.out/b.eff)
        extra=2*self.out/b.eff/(head+math.sqrt(disc)) if self.out else 0.
        self.current=b.amps=min(limit,fixed+extra)
        b.vout=max(0.,self.rail-R*self.current)
        b.alc=1-self.out/watts if watts else 0.
        return self.out

    def inject(self,b):
        # Use nominal calibration, never auto-cancel a changed virtual EEPROM trim.
        raw=self.current*10*self.cfg.sensor/self.info['gain']
        i=512+round(raw/.8695) if self.info['taurus'] else round(raw/.8064)
        v=round(b.vout*10/.782)
        self.saturated=max(v,i)>1023
        b.r.p.adc[1:3]=[min(1023,v),min(1023,i)]

def configure(board,settings=None):
    old=board.pa_model
    if settings is None:
        if old:board.r.p.adc[1:3]=old.saved
        board.pa_model=None
    else:
        if board.supply:raise ValueError('Release legacy Supply ADCs first')
        model=Supply(board,settings)
        if old:model.saved,model.rail=old.saved,old.rail
        board.pa_model=model
    board.vout=board.amps=board.alc=0
    board.on_time=None
    board.record('PA simulation '+('on' if settings else 'off'))
