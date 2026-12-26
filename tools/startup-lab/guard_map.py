"""Isolated alarm dispatcher, thermal compare, input comparator and event map."""
from guard_cal import *
from pathlib import Path
from itertools import combinations
from hashlib import sha256

def study(i,name,b,ref,*,dispatch_only=False):
    d=dis(b)
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536)
    u.mem_map(0x1d000000,0x80000)
    u.mem_map(0x1f800000,0x100000)
    u.mem_write(0x1d000000,b)
    u.reg_write(UC_MIPS_REG_GP,0xa0008170)
    u.reg_write(UC_MIPS_REG_SP,0xa000f000)
    def put(k,v,n=1):u.mem_write(k,v.to_bytes(n,'little'))
    def get(k,n=1):return int.from_bytes(u.mem_read(k,n),'little')
    def ram(k):return 0x8170+imm(d[k])
    def run(a,z):
        h=u.hook_add(UC_HOOK_CODE,lambda c,*args:c.emu_stop(),begin=BASE+z,end=BASE+z)
        u.emu_start(BASE+a,BASE+0x60000,count=600)
        u.hook_del(h)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+z,(i,hex(a),hex(z),hex(u.reg_read(UC_MIPS_REG_PC)))
    assert ref['file']==name
    fault=int(ref['fault'],0)
    tx=int(ref['tx'],0)
    handler=int(ref['handler'],0)
    q=hex(fault-0x8170)+'($gp)'
    def op(k,ins):return d[k].startswith(ins+' ')
    def jal(k):return imm(d[k])&0x7ffff
    def prev(k,fn):return next(j for j in range(k,k-640,-4) if fn(j))
    def following(k,fn):return next(j for j in range(k,k+640,4) if fn(j))
    entry=following(handler,lambda j:op(j,'lw') and d[j].endswith(q) and any(op(a,'andi') and imm(d[a])==1 for a in [j+4,j+8]))
    log=jal(following(entry,lambda j:op(j,'jal')))
    end=following(entry,lambda j:d[j].startswith('sw ') and d[j].endswith(q))
    stores=[k for k,v in d.items() if v.startswith('sw ') and v.endswith(q)]
    sources={}
    unmatched=[]
    for k in stores:
        if entry<=k<=entry+512:continue
        src=next((j for j in range(k-4,k-24,-4) if op(j,'ori')),None)
        if not src:
            unmatched.append(hex(k))
            continue
        mask=imm(d[src])
        event=next((imm(d[j]) for j in range(k-16,k+12,4) if d[j].startswith('addiu $a0, $zero,')),None)
        sources.setdefault(hex(mask),[]).append([hex(k),hex(event) if event else ''])
    # Ignore output helpers and intercept the first logging argument.
    hits=[]
    def jump(c,pc,*args):
        if pc==BASE+log:
            m=c.reg_read(UC_MIPS_REG_A0)-BASE
            hits.append(b[m:m+60].split(b'\0')[0].decode('ascii','replace'))
            c.emu_stop()
        else:c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    hooks=[]
    for fn in set(jal(k) for k in range(entry,end+100,4) if op(k,'jal')):
        hooks.append(u.hook_add(UC_HOOK_CODE,jump,begin=BASE+fn,end=BASE+fn))
    def alert(mask):
        hits.clear()
        u.mem_write(0,bytes(0x6000))
        put(fault,mask,4)
        u.reg_write(UC_MIPS_REG_S0,1)
        u.reg_write(UC_MIPS_REG_S1,0xffffffbf)
        u.emu_start(BASE+entry,BASE+end+84,count=85)
        return hits[0] if hits else ''
    labels={hex(1<<j):alert(1<<j) for j in range(12)}
    labels={k:v for k,v in labels.items() if v and v!='NO ALARM'}
    assert labels['0x1']=='SWR EXCEEDING LIMITS' and 'OVERDRIV' in labels['0x2'],labels
    pairs={hex(int(a,0)|int(b1,0)):alert(int(a,0)|int(b1,0)) for a,b1 in combinations(labels,2)}
    for h in hooks:u.hook_del(h)
    if dispatch_only:
        return dict(dispatch=hex(entry), logger=hex(log), labels=labels, sources=sources, pairs=pairs)
    # Locate and run the final thermal comparison in isolation.
    th=int(sources['0x4'][0][0],0)
    cmp=prev(th,lambda k:op(k,'sltiu'))
    bound=imm(d[cmp])
    assert op(cmp-4,'lbu'),(i,hex(cmp))
    temp=ram(cmp-4)
    stop=imm(d[cmp+4])
    queue=int(ref['queue'],0)
    def skip(c,*args):c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    h=u.hook_add(UC_HOOK_CODE,skip,begin=BASE+queue,end=BASE+queue)
    for heat in [bound-1,bound]:
        put(temp,heat)
        put(fault,0,4)
        run(cmp-4,stop if heat<bound else th+(12 if op(th+4,'jal') else 4))
        assert get(fault,4)==(4 if heat==bound else 0)
    # Poll /PW_IN_PROT. Test both selector branches if present.
    store=int(sources['0x2'][0][0],0)
    s=prev(store-20,lambda k:op(k,'jal'))
    state=ram(s+12)
    assert ram(s+16)==tx
    mode=int(ref['enabled_screens'][1:].split(',')[0].split(']')[0])
    halt=imm(d[s+8])
    if i in (12,29):halt+=4
    result=[]
    for sel in [0,1]:
        u.mem_write(0,bytes(0x6000))
        put(tx,1)
        put(int(ref['screen'],0),mode)
        def step(pin=0):
            put(0x1f886010,0x8000|(pin<<14),4)
            if op(s-16,'beq'):
                u.reg_write(UC_MIPS_REG_0+((int.from_bytes(b[s-16:s-12],'little')>>21)&31),sel)
                u.reg_write(UC_MIPS_REG_0+((int.from_bytes(b[s-16:s-12],'little')>>16)&31),1)
                run(s-20,halt)
            else:run(s,halt)
            return [get(state),get((state&~1)+4,2),get((state&~1)+2,2)]
        test=step(1)
        arm=step()
        gap=step(1)
        assert test[0]==0 and arm[0]==1 and gap[0]==2,(i,test,arm,gap)
        step()
        put((state&~1)+4,1,2)
        step()
        assert get(fault,4)==2,(i,hex(s))
        result.append([arm[1],gap[2]])
    return dict(file=name,main_sha256=sha256(b).hexdigest(),tx=tx,operate=int(ref['operate'],0),temp=temp,
        fault=hex(fault),dispatch=hex(entry),logger=hex(log),sources=sources,other_stores=unmatched,
        labels=labels,pairs=pairs,thermal_cmp=hex(cmp),thermal_trip=bound,drive=hex(s),drive_timer=result)
if __name__=='__main__':
    refs={x['file']:x for x in csv.DictReader(open('guard-swr.csv')) if x['path']=='pin'}
    with open('guard-map.jsonl','w') as out:
        for i,n,p in images(sys.argv[1]):
            x=study(i,n,group(p,0),refs[n])
            print(i,x['thermal_trip'],x['drive_timer'],x['other_stores'],flush=True)
            out.write(json.dumps(x)+'\n')
