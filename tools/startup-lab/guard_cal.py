"""Execute the original setup loader. Replace only the EEPROM transport."""
from fw import dis,images,group,sys,csv
from rails_map import fields
from unicorn import Uc,UC_ARCH_MIPS,UC_MODE_MIPS32,UC_HOOK_CODE
from unicorn.mips_const import *
import json
BASE=0x9d000000
def imm(v):return int(v.split()[-1].split('(')[0],0)
def calibration(name,b):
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
    rows=[]
    offset=0x809b if name.endswith("pk1") else 0x80a1
    for idx,(v,p0,p1,aux) in enumerate( [(65535,255,255,255),(799,251,254,201),(800,250,0,200),(1000,0,160,0),(1200,115,1,100),(1201,252,253,202),(1001,127,78,90)]):
        u.mem_write(0,bytes(65536))
        u.reg_write(UC_MIPS_REG_GP,0xa0008170)
        u.reg_write(UC_MIPS_REG_SP,0xa000f000)
        band=d[at-36]
        if band.startswith('lbu '):u.mem_write(0x8170+imm(band),bytes([12]))
        reads={};history={};writes=[]
        ee={0x80dd:v&255,0x80de:v>>8,0x805f:p0,0x80a3:p1,0x8080:aux}
        ofs=[-17,-100,-99,0,99,100,17][idx]
        mul=[255,49,50,100,150,151,111][idx]
        ee.update({offset:ofs&255,offset+1:mul,0x80e0:[255,0,0,0,0,0,1][idx],0x80df:0 if idx else 255})
        run(start)
        site=reads[offset][1]
        dest=next(0x8170+imm(d[k]) for k in range(site,site+72,4) if d[k].startswith('sb ') and d[k].endswith('($gp)'))
        observed=int.from_bytes(u.mem_read(dest,1),'little',signed=True)
        def val(a):
            if a in reads:return u.mem_read(reads[a][0],1)[0]
        def ram(a):return int.from_bytes(u.mem_read(a,2),'little')
        mult=d[f['vc']+28]
        trim=ram(0x8170+imm(mult)) if mult.startswith('lhu ') else 1000
        u.reg_write(UC_MIPS_REG_A0,500)
        run(f['vc'])
        result=u.reg_read(UC_MIPS_REG_V0)
        assert result==391*trim//1000,(name,result,trim)
        row=dict(ofs=ofs,offset_ram=observed,mul=mul,mul_ram=val(offset+1),voltage=v,trim=trim,adc500=result,p0=p0,p0ram=val(0x805f),p1=p1,p1ram=val(0x80a3),aux=aux,auxram=val(0x8080),writes=writes)
        if v==65535:
            defaults={hex(a):val(a) for a in sorted(reads) if 0x805f<=a<=0x80a5 and reads[a][0]<0xe000}
        rows.append(row)
    # Independently exercise the bulk calibration writeback helper, if present.
    bulk={}
    helpers=[k for k in range(0,at,4) if d.get(k,'').endswith('$zero, 0x805f')]
    if helpers:
        helper=next(k for k in range(helpers[0],0,-4) if d[k].startswith('addiu $sp, $sp, -'))
        callers=[k for k,v in d.items() if v.startswith('jal ') and imm(v)&0x7ffff==helper]
        writes=[]
        run(helper)
        high=[(hex(k),v,hex(site)) for k,v,site in writes if k>=0x805f]
        bulk=dict(helper=hex(helper),callers=list(map(hex,callers)),writes=high,
                  aliases=sorted(set(k for k,v,site in high if sum(a==k for a,b,c in high)>1)))
    else:bulk={}
    # Voltage adjustment path. Use synthetic flag values and intercept transport.
    edit={}
    if mult.startswith('lhu '):
        lo=max(j for j,v in d.items() if v.endswith('$zero, 0x80dd'))
        entry=lo-132
        assert d[entry].startswith('lbu ') and d[entry+24].startswith('lbu ')
        assert imm(d[lo-4])&0x7ffff==write and imm(d[lo+20])&0x7ffff==write
        gate=0x8170+imm(d[entry])
        repeat=0x8170+imm(d[entry+24])
        ptr=0x8170+imm(mult)
        def quiet(c,*args):c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
        beep=imm(d[lo-16])&0x7ffff
        u.hook_add(UC_HOOK_CODE,quiet,begin=BASE+beep,end=BASE+beep)
        states=[]
        for initial,key,held,active in [(1000,16,0,0),(1000,16,0,1),(1000,15,1,1),(801,15,1,1),(1199,16,1,1),(1023,16,0,1)]:
            key=imm(d[entry+44 if key==16 else entry+32])
            u.mem_write(ptr,initial.to_bytes(2,'little'))
            u.mem_write(gate,bytes([active]))
            u.mem_write(repeat,bytes([held]))
            u.reg_write(UC_MIPS_REG_A0,key)
            writes=[]
            run(entry)
            target=min(1200,max(800,initial+(1 if key==imm(d[entry+44]) else -1)*(5 if held else 1))) if active else initial
            assert ram(ptr)==target,(name,initial,key,ram(ptr),target)
            assert [v[:2] for v in writes]==([(0x80dd,target&255),(0x80de,target>>8)] if active else [])
            states.append([initial,key,held,active,target,writes])
        edit=dict(entry=hex(entry),gate=hex(gate),step_flag=hex(repeat),tests=states)
    return dict(file=name,edit=edit,bulk=bulk,entry=hex(start),read=hex(read),write=hex(write or 0),
        reads={hex(k):[hex(x) for x in v] for k,v in sorted(reads.items()) if 0x805f<=k<=0x80e5},
        alias={hex(k):[list(map(hex,e)) for e in v] for k,v in history.items() if len(v)>1 and 0x805f<=k<=0x80a5},
        current_offset=hex(offset),offset_ram=hex(dest),defaults=defaults,rows=rows)
if __name__=='__main__':
    with open('guard-cal.jsonl','w') as out:
        for i,n,p in images(sys.argv[1]):
            x=calibration(n,group(p,0))
            out.write(json.dumps(x)+'\n')
            print(i,len(x['defaults']),[a['trim'] for a in x['rows']],list(x['defaults'])[-3:])
