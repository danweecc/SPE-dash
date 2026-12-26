"""Single event trials using Menu Lab. Synthetic midrange L/C, no RF."""
from guard_cal import *
def run(i,n,b,m):
    from emulator import new,events,rows
    d=dis(b)
    table=next(t for t in m['tables'].values() if len(t)==14)
    c,l=[imm(d[int(table[x],16)+4]) for x in ['18','1C']]
    short=i in (9,11,24)
    events.update({'!':24,'?':23,'~':21,'@':33,'*':22,'#':34})
    u,step,w=new(i)
    step('s'+'>'*(3-short)+'s')
    atu=[]
    for j in range(24,32):
        events['$']=j
        u.mem_write(l,bytes([64]));u.mem_write(c,bytes([0,2]))
        step('$')
        addr=c if j<28 else l
        old=512 if j<28 else 64
        val=int.from_bytes(u.mem_read(addr,2 if j<28 else 1),'little')
        atu.append([hex(j),hex(addr),imm(d[int(table[f'{j:02X}'],16)+12]),val-old,w.copy()])
    def seq(keys):
        u,step,w=new(i)
        a=[]
        for key in keys:
            try:screen=rows(step(key))
            except Exception as e:
                a.append([key,str(e),w.copy()]);break
            a.append([key,'|'.join(x.strip() for x in screen),w.copy()])
        return a
    route='s'+'>'*(8-short)+'s'
    return dict(file=n,atu=atu,plain=seq([route,'?','d','c','c','o','d']),armed=seq(['!',route,'?','d','c','c','o','d']),counters=seq(['!',route,'c','c','o','o','d']) if i not in (11,24) else [],info=seq(['cc','~','@','*']),report=seq(['odd','~','>','C','L','+','d']) if i in (4,5,10) else [],secondary=seq(['od','#','#']))
if __name__=='__main__':
    maps=json.load(open('keys-dispatch.json'))
    with open('keys-events.jsonl','w') as f:
        for i,n,p in images(sys.argv[1]):
            r=run(i,n,group(p,0),maps[n])
            print(json.dumps(r),file=f,flush=True)
            print(i,[x[3] for x in r['atu']],r['armed'][4][1][:18] if len(r['armed'])>4 else 'error')
