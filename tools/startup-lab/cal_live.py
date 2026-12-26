"""Exercise loaded calibrations with original paired applications, offline only."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,json,sys,PC,BASE
from unicorn import UC_HOOK_MEM_READ
def run(job):
    a,b,t=job
    name=t['file']
    r=Rig((a,b));m=r.m;p=r.p
    if name.endswith('pk4'):m.ee[156]=61
    if name.endswith('pk5'):m.ee[156]=100
    seen={};fields={}
    for x in t['rows']:
        key=x['field']
        if key.endswith(' 10') and name.endswith('pk1'):continue
        if key.startswith('P0'):v=60+30*['LOW','MID','MAX'].index(key.split()[1])
        elif key.startswith('RF'):v=112
        elif key.startswith('P1'):v={'LOW':85,'MID':160,'MAX':220}[key.split()[1]]
        else:v={'I gain':103,'I offset':6,'Timer trim':3,'V gain':1017}[key]
        w=2 if key=='V gain' else 1
        m.ee[x['ee']:x['ee']+w]=v.to_bytes(w,'little')
        fields[x['ram']]=(key,w,v)
    m.ee[0x80df:0x80e1]=bytes(2)
    r.advance(1950)
    ram={key:int.from_bytes(m.u.mem_read(addr,w),'little') for addr,(key,w,v) in fields.items()}
    bad={key:[v,ram[key]] for addr,(key,w,v) in fields.items() if v!=ram[key]}
    def read(u,op,loc,size,value,data):
        low=loc&65535
        if low in fields:seen.setdefault(fields[low][0],set()).add(hex(u.reg_read(PC)-BASE))
    for addr in fields:
        m.u.hook_add(UC_HOOK_MEM_READ,read,begin=addr,end=addr)
    r.press(13);r.advance(2500)
    p.adc[1]=500;p.adc[2]=580 if name.endswith(('pk4','pk5')) else 68
    samples=[]
    for i in range(3):
        if i:r.press(11);r.advance(r.time+550)
        r.setptt(1);r.advance(r.time+120)
        m.adc[:4]=[160,0,160,0]
        r.advance(r.time+350)
        samples.append(dict(level=r.board.power_index,pots=list(m.pots),relay=p.lines.get(6,0)&3,lcd='|'.join(x.strip(' ~') for x in m.screen())))
        m.adc[:4]=[0]*4;r.setptt(0);r.advance(r.time+200)
    return dict(file=name,loaded=ram,unexpected=bad,reads={k:sorted(v) for k,v in seen.items()},samples=samples)
if __name__=='__main__':
    with open('cal-trace.jsonl') as f:traces=list(map(json.loads,f))
    with ProcessPoolExecutor(6) as pool,open('cal-live.jsonl','w') as f:
        for x in pool.map(run,[(group(p,0),group(p,1),traces[i]) for i,n,p in images(sys.argv[1])]):
            print(json.dumps(x),file=f,flush=True)
