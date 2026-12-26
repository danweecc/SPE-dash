"""Offline shadow controller. Reference only receives immutable stimulus snapshots."""
from collections import deque
from dataclasses import dataclass
import json,csv,math
from pathlib import Path
from pa_supply import profiles
from functools import lru_cache

@lru_cache(None)
def profile(sha):
    info=profiles()[sha]
    name=info['files'][0]
    root=Path(__file__).parent
    extra=json.loads((root/'extra-profiles.json').read_text()).get(sha)
    if extra:
        data=extra['protection']
        data['limits']=tuple(data['limits'])
        return dict(info,**data)
    with (root/'guard-builds.csv').open(encoding='utf-8-sig') as f:
        row=next(x for x in csv.DictReader(f) if x['file']==name)
    with (root/'guard-map.jsonl').open() as f:
        loc=next(x for x in map(json.loads,f) if x['file']==name)
    return dict(info,limits=tuple(int(row[k]) for k in ('thermal_MID','thermal_LOW','thermal_trip','cooldown_at_or_below')),
        drive=json.loads(row['drive_default'])[0],swr=int(row['SWRpin'].split('/')[0]),fault=int(loc['fault'],16))

@dataclass(frozen=True)
class Inputs:
    time:float
    ptt:bool
    drive:bool
    swr:bool
    adc:tuple  # main temperature, secondary, combiner, forward, supply volts, supply current

class Reference:
    def __init__(self,info):
        self.info=info
        self.start={}
        self.hot=False
    def evaluate(self,s):
        mid,low,trip,clear=self.info['limits']
        a,b,c,forward,v,i=s.adc
        temp=round(.322*(max(a,b) if self.info['two'] else a),2)
        if temp>=trip:self.hot=True
        elif temp<=clear:self.hot=False
        amps=(max(0,i-512)*8695 if self.info['taurus'] else 8064*i+5000)//10000
        predicates={'heat':self.hot,'drive':s.ptt and s.drive,
                    'swr':s.ptt and s.swr and forward>0,
                    'low RF':s.ptt and amps>=120 and forward==0 and
                       not self.info['files'][0].startswith(('17_05_11','14_10_15','16_03_16'))}
        if self.info['two']:
            predicates['combiner']=c*.322>=(135 if trip==77 else 140)
        for k,on in predicates.items():
            if on:self.start.setdefault(k,s.time)
            else:self.start.pop(k,None)
        delay={'heat':0,'drive':self.info['drive'],'swr':self.info['swr'],'low RF':3000,'combiner':0}
        due={k:t+delay[k] for k,t in self.start.items() if s.time-t>=delay[k]}
        cap=0 if temp>=low else 1 if temp>=mid else 2
        return due,cap

class Observer:
    def __init__(self,r):
        self.info=profile(r.m.spec['sha'])
        self.log=deque(maxlen=512)
        self.reset()
    def reset(self):
        self.ref=Reference(self.info)
        self.active=set()
        self.last=None
        self.t0=None
        self.drop=None
        self.issues=0
    def sample(self,r):
        m,p=r.m,r.p
        a=m.pins(0)
        s=Inputs(r.time,bool(r.ptt),not a&16384,not a&32768,(m.adc[5],p.adc[0],p.adc[8],m.adc[0],p.adc[1],p.adc[2]))
        def read(k,n=1):return int.from_bytes(m.u.mem_read(self.info[k],n),'little')
        self.observe(s,bool(m.i2c.word(33)&128),not m.lines.get(5,2)&2,
                     bool(read('op')),bool(read('tx')),read('fault',4),r.board.power_index)
    def observe(self,s,k7,bias,op,tx,mask,level):
        due,cap=self.ref.evaluate(s)
        t=s.time
        if self.t0 is None:self.t0=t
        if s.ptt:self.drop=None
        elif self.last and self.last['ptt']:self.drop=t
        flags=set()
        if t-self.t0>=40:
            if bias and not k7:flags.add('bias without K7')
            if bias and not op:flags.add('bias outside OPERATE')
            if self.drop is not None and t-self.drop>32 and (bias or k7):flags.add('late TX release')
            for key,when in due.items():
                if bias and t-when>350:flags.add(key+' bias late')
                if op and t-when>600:flags.add(key+' OPERATE late')
            if op and level is not None and level>cap and not due:
                if not hasattr(self,'over') or self.over is None:self.over=t
                if t-self.over>500:flags.add('above reference power')
            else:self.over=None
        self.issues+=len(flags-self.active)
        row=dict(t=t,ptt=s.ptt,drive=s.drive,swr=s.swr,adc=s.adc,k7=k7,bias=bias,op=op,tx=tx,
                 fault=hex(mask),level=level,reference=','.join(due) or ('MAX','MID','LOW')[2-cap],flags=sorted(flags))
        if not self.last or any(self.last[k]!=v for k,v in row.items() if k not in ('t','adc')):
            self.log.append(row)
        self.last=row
        self.active=flags

class Heat:
    """Four coupled nodes, illustrative K, W, J and accelerated seconds."""
    def __init__(self,r,ambient=24,speed=1,extra=0):
        if not (0<=ambient<=100 and .1<=speed<=100 and 0<=extra<=3000):raise ValueError('Check ambient, speed and extra heat')
        self.info=profile(r.m.spec['sha'])
        self.ambient,self.speed,self.extra=ambient,speed,extra
        self.saved=(r.m.adc[5],r.p.adc[0],r.p.adc[8])
        self.temp=[ambient]*4
        self.sensor=[ambient]*3
        self.fan=0.
        self.capacity=(340,1250,200,720) if self.info['two'] else ((240,950,125,520) if self.info['taurus'] or self.info['files'][0].endswith('pk3') else (210,800,110,490))
    def advance(self,seconds,watts,dc,fan):
        self.fan+=(fan-self.fan)*(1-math.exp(-seconds/.5))
        g=self.fan
        pa,sink,comb,supply=self.temp
        amb=self.ambient
        coupling=18*(pa-sink)
        comb_loss=watts*.03 if self.info['two'] else 0
        flows=[self.extra+max(0,dc-watts)-coupling, coupling-(3+19*g)*(sink-amb),
               comb_loss-(1+4*g)*(comb-amb),dc*.09-(2+6*g)*(supply-amb)]
        for j,w in enumerate(flows):self.temp[j]+=seconds*w/self.capacity[j]
        for j in range(3):self.sensor[j]+=(self.temp[j]-self.sensor[j])*(1-math.exp(-seconds/1.5))
    def inject(self,r):
        b=r.board
        watts=r.plant.forward if r.plant else 0
        dc=b.vout*b.amps if b.pa_model else watts/b.eff
        from feedback import demands
        fan=r.plant.cooling if r.plant else sum(demands(r.p, getattr(b, "pwm", False)))/2
        self.advance(r.delta/36e6*self.speed,watts,dc,fan)
        a,h,c=[min(1023,max(0,round(t/.322))) for t in self.sensor]
        r.m.adc[5]=1023 if b.bad_temp else a
        if self.info['two']:
            r.p.adc[0]=1023 if 'Temp2' in b.faults else h
            r.p.adc[8]=1023 if 'Temp3' in b.faults else c
    def release(self,r):
        r.m.adc[5]=self.saved[0]
        if self.info['two']:r.p.adc[0],r.p.adc[8]=self.saved[1:]
