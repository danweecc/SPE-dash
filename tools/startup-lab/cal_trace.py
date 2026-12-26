from fw import dis,images,group,sys,csv
from rails_map import fields
from unicorn import Uc,UC_ARCH_MIPS,UC_MODE_MIPS32,UC_HOOK_CODE
from unicorn.mips_const import *
import json
BASE=0x9d000000
def imm(v):return int(v.split()[-1].split('(')[0],0)
def trace(name,b,c):
    d=dis(b)
    f=fields(d)
    at=max(k for k,v in d.items() if k<0xb000 and v.endswith('$zero, 0x805f'))
    start=next(k for k in range(at,0,-4) if d[k].startswith('addiu $sp, $sp, -'))
    end=next(k for k in range(at,len(b),4) if d[k]=='jr $ra')
    read=imm(d[at+8])&0x7ffff
    calls=set(imm(d[k])&0x7ffff for k in range(start,end,4) if d[k].startswith('jal '))
    write=next((k for k in calls if k<read),None)
    assert len(calls)==2+bool(write)
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,0x10000)
    u.mem_map(0x1d000000,0x80000)
    u.mem_write(0x1d000000,b)
    def intercept(c,pc,*args):
        a=c.reg_read(UC_MIPS_REG_A0)
        v=c.reg_read(UC_MIPS_REG_A1)
        site=c.reg_read(UC_MIPS_REG_RA)-BASE-8
        if pc==BASE+read:
            c.mem_write(v&65535,bytes([ee.get(a,255)]))
            history.setdefault(a,[]).append((v&65535,site))
            reads[a]=(v&65535,site)
        else:
            writes.append((a,v&255,site))
            ee[a]=v&255
        c.reg_write(UC_MIPS_REG_V0,0)
        c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    for k in [read,write]:
        if k:u.hook_add(UC_HOOK_CODE,intercept,begin=BASE+k,end=BASE+k)
    def run(a):
        u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
        u.emu_start(BASE+a,BASE+0x60000,count=100000)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+0x60000
    offset=int(c['current_offset'],16)
    two=offset==0x809b
    width=10 if two else 11
    band=d[at-36]
    bandptr=0x8170+imm(band) if band.startswith('lbu ') else None
    sel=None
    if not two:
        op=d[int(c['reads']['0x80a5'][1],16)+12]
        if op.startswith('lbu ') and '($gp)' in op:sel=0x8170+imm(op)
    def replay(value,volts=1000,flag=0,variant=0,other=None):
        nonlocal history,reads,writes,ee
        u.mem_write(0,bytes(65536))
        u.reg_write(UC_MIPS_REG_GP,0xa0008170)
        u.reg_write(UC_MIPS_REG_SP,0xa000f000)
        if bandptr:u.mem_write(bandptr,bytes([12]))
        if sel:u.mem_write(sel,bytes([variant]))
        reads={};history={};writes=[]
        ee={a:value for a in range(0x805f,offset+(2 if two else 5))}
        ee.update({0x80d9:value,0x80dd:volts&255,0x80de:volts>>8,0x80df:flag,0x80e0:flag})
        ee.update(other or {})
        run(start)
        return bytes(u.mem_read(0,65536))
    history={};reads={};writes=[];ee={}
    replay(255)
    rows=[]
    def add(a,label,ptr=None,site=None):
        dest,k=reads[a]
        rows.append(dict(ee=a,field=label,ram=ptr if ptr is not None else dest,site=site or k))
    for idx in range(6):
        base=0x805f+idx*width
        tag=('P0' if idx<3 else 'RF')+' '+('LOW','MID','MAX')[idx%3]
        pc=reads[base+1][1]
        for a in sorted(history):
            for ptr,k in history[a]:
                if k==pc:add(a,tag+' '+str(a-base),ptr,k)
    add(offset,'I offset',int(c['offset_ram'],16))
    add(offset+1,'I gain')
    if not two:
        for j,tag in enumerate(('LOW','MID','MAX')):add(0x80a3+j,'P1 '+tag)
    tick=0x8170+imm(d[reads[0x80d9][1]+40])
    add(0x80d9,'Timer trim',tick)
    def value(r,mem):
        return int.from_bytes(mem[r['ram']:r['ram']+1],'little',signed=r['field'] in ('Timer trim','I offset'))
    samples=[replay(j) for j in range(256)]
    selector_runs={}
    if sel:
        for j in range(256):
            mem=replay(255,variant=j)
            selector_runs.setdefault(mem[reads[0x80a5][0]],[]).append(j)
    margin=[]
    if not two and 0x80a6 in reads:
        for j in range(11):
            k=0x80a6+j
            if k in reads:
                dest,pc=reads[k]
                margin.append([k,dest,pc])
        for base,extra in [(0,1),(1,1),(25,20),(25,21),(25,25),(25,26),(250,250),(250,251),(255,255)]:
            mem=replay(base,other={k:extra for k,_,_ in margin})
            for k,dest,pc in margin:
                if mem[dest]!=(extra if extra<=mem[reads[0x805f+k-0x80a6][0]] else 0):
                    raise ValueError((name,k,base,extra,mem[dest]))
    variant=replay(255,variant=1)
    for r in rows:
        v=[value(r,m) for m in samples]
        r['ff']=v[-1]
        r['alt']=value(r,variant)
        r['mismatches']=[(j,m) for j,m in enumerate(v) if m!=(j-256 if j>=128 and r['field'] in ('Timer trim','I offset') else j)]
        assert len(set(x[1] for x in r['mismatches']))==1
        r['fallback']=r['mismatches'][0][1]
    if c['edit']:
        ptr=0x8170+imm(d[f['vc']+28])
        add(0x80dd,'V gain',ptr)
        v=[0,1,799,800,801,999,1000,1199,1200,1201,65535]
        out=[int.from_bytes(replay(0,n)[ptr:ptr+2],'little') for n in v]
        rows[-1].update(fallback=out[0],alt=out[0],bounds=list(zip(v,out)))
    flags=[]
    for flag in (0,1,2,127,255):
        m=replay(17,flag=flag)
        flags.append([flag,[x for x in writes if x[0] in (offset,0x80df,0x80e0,0x80d9)],value(next(r for r in rows if r['field']=='I offset'),m),int.from_bytes(m[tick:tick+1],'little',signed=True)])
    # Record direct references to data and table bases apart from the loader.
    bases={}
    for r in rows:
        tag=r['field'].split()[0] if r['field'].startswith(('P0','RF','P1')) else r['field']
        bases.setdefault(tag,r['ram'])
    refs={}
    for tag,addr in bases.items():
        refs[tag]=[hex(k) for k,s in d.items() if k<len(b) and not start<=k<=end and
            (s.endswith(hex(addr-0x8170)+'($gp)') or s.endswith('$gp, '+hex(addr-0x8170)) or
            (tag in ('P0','RF') and s.startswith('addiu ') and s.endswith(', '+hex(addr))))]
    return dict(file=name,margin=margin,selector_runs=selector_runs,entry=start,volts=f['vc'],bandptr=bandptr,selector=sel,rows=rows,flags=flags,refs=refs)
if __name__=='__main__':
    with open('guard-cal.jsonl') as f:cs=list(map(json.loads,f))
    with open('cal-trace.jsonl','w') as f:
        for i,n,p in images(sys.argv[1]):
            assert cs[i]['file']==n
            row=trace(n,group(p,0),cs[i])
            print(json.dumps(row),file=f,flush=True)
            print(i,len(row['rows']))
