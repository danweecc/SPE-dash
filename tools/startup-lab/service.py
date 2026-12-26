"""Offline paired reset and hidden settings trials. See SERVICE.md."""
from guard_cal import dis,imm
from pa_matrix import *
from hashlib import sha256
def spans(xs):
    out=[]
    for x in sorted(set(xs)):
        if out and x==out[-1][1]+1:out[-1][1]=x
        else:out.append([x,x])
    return ' '.join(f'{x:04X}'+(f'-{y:04X}' if y>x else '') for x,y in out)
def run(job):
    i,n,a,b,case=job
    keys={'display':[17]+[16]*(3 if i in (9,11,24) else 4)+[17,1],'pair':[1,10],'verify':[1,10],'log':[4,10],'alt':[7,10],
          'volts':[13,12,[12,8],6,16,12,13], 'controls':[13,[12,8],6,16,12,6,16,12,13]}.get(case,[])
    res=dict(file=n,keys=keys,phases=[])
    try:
        r=Rig((a,b));m=r.m
        if n.endswith('pk4'):m.ee[156]=61
        off=0x809b if n.endswith('pk1') else 0x80a1
        for k,v in {0xb1:1,0x805f:117,0x8080:101,0x80a3:88,off:8,off+1:111,0x80dd:239,0x80de:3,0x80df:0,0x80e0:0,0x8100:13,0x10000:11,0x18000:12,0x20000:14}.items():m.ee[k]=v
        if case in ('entry','accept'):m.ee[0xb1]=255
        if case in ('band','mixed','volts','controls','verify') and i in (4,5,10):
            m.ee[0xb1]=255
            m.ee[0xb0 if i==5 else 0xad]=1
        if case=='log':
            m.ee[0xad]=m.ee[0xb0]=1
            m.ee[3]=17
            m.ee[0x805e]=99
        if case=='alt':m.ee[0x805f:0x8080]=bytes(range(80,113))
        def step(t):
            before=bytes(m.ee)
            m.changes.clear()
            r.advance(r.time+t)
            loc=[int(x,16) for _,x,*_ in m.changes]
            changed=[k for k in set(loc) if before[k]!=m.ee[k]]
            res['phases'].append(dict(t=r.time,screen='|'.join(x.strip(' ~') for x in m.screen()),writes=len(loc),touched=spans(loc),changed=spans(changed),details={hex(k):[before[k],m.ee[k]] for k in sorted(changed) if k<0x8100},sha=sha256(m.ee).hexdigest()))
        step(1950)
        if case in ('band','mixed'):
            if not n.endswith('pk1'):return res
            res['keys']=[13,[8,12],8,3,12,3,13,13,12,[8,12],3]
            if case=='band':del res['keys'][2]
            for k in res['keys']:
                if isinstance(k,list):
                    m.key=[r.keys[key] for key in k];r.release=r.time+1180
                    step(1350)
                else:r.press(k);step(550)
            return res
        if case=='display':
            for key in keys:
                if key==1 and 'FACTORY DEFAULTS' not in res['phases'][-1]['screen']:break
                r.press(key);step(420)
            return res
        if case in ('volts','controls','entry','accept'):
            r.press(13);step(550)
            if case=='volts':r.press(12);step(500)
            def chord():
                m.key=[r.keys[8],r.keys[12]];r.release=r.time+1180
                step(1350)
            chord()
            if case in ('controls','volts'):
                for key in keys[keys.index([12,8])+1:]:r.press(key);step(480)
            elif 'WARRANTY' in res['phases'][-1]['screen']:
                for key in ([16,17] if case=='entry' else [16,17,16,17]):
                    r.press(key);step(600)
                if case=='accept':
                    chord()
                    r.press(12);step(600)
            return res
        if case=='log':
            c=list(map(json.loads,open('guard-cal.jsonl')))[i]
            if not c['bulk']:return res
            pos=int(c['bulk']['callers'][0],16)
            d=dis(a)
            j=max(k for k in range(pos-512,pos,4) if d[k].startswith('bne '))
            page=imm(d[j-4]);addr=0x8170+imm(d[j+4])
            res.update(page=page,addr=hex(addr),check=hex(j))
            m.u.mem_write(addr,bytes([page]))
        if case=='verify':
            # Fill only after boot to separate stores from initial EEPROM contents.
            expected=list(map(json.loads,open('service-pair.jsonl')))[i]
            assert expected['file']==n
            cells=set()
            for phase in expected['phases'][1:3]:
                for part in phase['touched'].split():
                    v=[int(x,16) for x in part.split('-')]
                    cells.update(range(v[0],v[-1]+1))
            for k in cells:m.ee[k]=0x55
            pre=bytes(m.ee)
        m.key=[r.keys[k] for k in keys];r.release=r.time+1250
        step(1450)
        if case=='alt' and 'RESTORING' not in res['phases'][-1]['screen']:return res
        step(dict(alt=1600,log=1300,pair=2700,verify=4000)[case])
        if case=='verify':
            res['non_ff']={hex(k):m.ee[k] for k in cells if m.ee[k]!=255}
            res['other']=spans(k for k,(x,y) in enumerate(zip(pre,m.ee)) if x!=y and k not in cells)
        r=Rig((a,b),bytes(m.ee));m=r.m
        step(1950)
        if case=='verify':
            res['survivors']={hex(k):m.ee[k] for k in [0x9c,0xad,0xb0,0xb1,0x805f,0x8080,off,off+1,0x80a3,0x80dd,0x80de,0x8100,0x10000,0x18000,0x20000]}
    except Exception as e:res['error']=str(e)
    return res

if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool:
        for case in sys.argv[2:] or ['pair','verify','entry','accept','volts','controls','band','mixed','display','alt','log']:
            assert case in ('pair','verify','entry','accept','volts','controls','band','mixed','display','alt','log')
            jobs=[(i,n,group(p,0),group(p,1),case) for i,n,p in images(sys.argv[1])]
            results=list(pool.map(run,jobs))
            assert len(results)==25 and all('error' not in x for x in results),[x.get('error') for x in results]
            with open('service-'+case+'.jsonl','w') as out:
                for row in results:print(json.dumps(row),file=out)
