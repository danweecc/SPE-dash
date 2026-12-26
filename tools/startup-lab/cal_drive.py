"""Replay the normal MAX branch between temperature load and P0 handoff."""
from guard_cal import *
def sweep(b,t,live):
    d=dis(b)
    k=int(next(v[0] for key,v in live['reads'].items() if key.startswith('P0 MAX')),16)
    direct=d[k+4].startswith('j ')
    j=k if direct else max(p-4 for p in range(k-96,k,4) if d[p].startswith('sltiu ') and d[p].endswith(', 0x15'))
    end=imm(d[k+4])&0x7ffff if direct else imm(d[imm(d[k+4])])
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,0x10000);u.mem_map(0x1d000000,0x80000);u.mem_write(0x1d000000,b)
    addr=t['rows'][0]['ram']
    assert t['rows'][0]['field']=='P0 LOW 0'
    writer=end if direct else next(imm(d[l])&0x7ffff for l in range(end,end+48,4) if d[l].startswith('j '))
    u.mem_map(0x1f800000,0x90000)
    store=next(l for l in range(writer,writer+260,4) if '0x5820(' in d[l] and d[l].startswith('sw '))
    results={}
    for code in (120,5):
        u.mem_write(addr,bytes([code])*30)
        values=[]
        for temp in range(151):
            for reg in range(UC_MIPS_REG_1,UC_MIPS_REG_31+1):u.reg_write(reg,0)
            u.reg_write(UC_MIPS_REG_GP,0xa0008170)
            if direct:u.reg_write(UC_MIPS_REG_T4,0xa0000000+addr+8)
            else:
                u.mem_write(0x8170+imm(d[j]),temp.to_bytes(2,'little'))
                u.mem_write(0x3000,bytes([2])*40)
                u.reg_write(UC_MIPS_REG_A0,0xa0003000)
                u.reg_write(UC_MIPS_REG_A1,0xa0003000)
                u.reg_write(UC_MIPS_REG_A3,0xa0000000)
                if k==0x684c:
                    u.reg_write(UC_MIPS_REG_A1,0)
                    u.reg_write(UC_MIPS_REG_A3,0xa0003000)
                if d[j-4].startswith('addiu ') and '$zero' in d[j-4]:
                    reg=d[j-4].split()[1][1:-1].upper()
                    u.reg_write(globals()['UC_MIPS_REG_'+reg],imm(d[j-4]))
                u.reg_write(UC_MIPS_REG_T0,0x16)
                if d[j-4]=='move $t0, $v1':
                    u.reg_write(UC_MIPS_REG_T0,0xa0000000)
                    u.reg_write(UC_MIPS_REG_A3,22)
                u.reg_write(UC_MIPS_REG_V1,0xa0000000)
                u.reg_write(UC_MIPS_REG_T1,0xa0003000)
            try:u.emu_start(BASE+j,BASE+end,count=500)
            except Exception:raise ValueError((t['file'],temp)) from None
            assert u.reg_read(UC_MIPS_REG_PC)==BASE+end,(t['file'],temp,hex(u.reg_read(UC_MIPS_REG_PC)))
            values.append(u.reg_read(UC_MIPS_REG_A0))
        results[code]=values
    spi=[]
    for code in sorted(set(results[120]+results[5])):
        u.reg_write(UC_MIPS_REG_A0,code)
        u.emu_start(BASE+writer,BASE+store+4,count=5000)
        word=int.from_bytes(u.mem_read(0x1f805820,4),'little')
        assert word==(0x1100|code),(code,hex(word))
        spi.append(word)
    return dict(writer=hex(writer),store=hex(store),spi=spi,file=t['file'],entry=hex(j),end=hex(end),direct=direct,values=results)
if __name__=='__main__':
    from calibration import records
    with open('cal-drive.jsonl','w') as f:
        for (i,n,p),t,l in zip(images(sys.argv[1]),records('cal-trace'),records('cal-live')):
            x=sweep(group(p,0),t,l);print(json.dumps(x),file=f)
            print(i,x['values'][120][::30],x['values'][5][0])
