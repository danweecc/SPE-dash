"""Replay both ADC conversions plus the arming predicate in original CPU1 code."""
from rails_map import fields, dis, group, images, csv, sys
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32
from unicorn.mips_const import UC_MIPS_REG_GP, UC_MIPS_REG_RA, UC_MIPS_REG_A0, UC_MIPS_REG_V0, UC_MIPS_REG_PC
from struct import pack

BASE=0x9d000000


def off(s):
    return int(s.split(', ')[-1].split('(')[0],0)


def check(name,b):
    d=dis(b)
    f=fields(d)
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0x1d000000,0x80000)
    u.mem_write(0x1d000000,b)
    u.mem_map(0,65536)
    u.reg_write(UC_MIPS_REG_GP,0xa0008000)
    u.reg_write(UC_MIPS_REG_RA,BASE+0x60000)
    def put(k,v):
        u.mem_write(0x8000+k,pack('<H',v))
    def execute(start,end):
        u.emu_start(BASE+start,BASE+end,count=100)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+end,(name,hex(start),hex(end),hex(u.reg_read(UC_MIPS_REG_PC)))
    mult=d[f['vc']+28]
    if mult.startswith('lhu '):
        put(off(mult),1000)
    taurus=name.endswith('pk4')
    for channel in ['vc','ic']:
        for q in range(1024):
            u.reg_write(UC_MIPS_REG_A0,q)
            execute(f[channel],0x60000)
            v=u.reg_read(UC_MIPS_REG_V0)
            expected=(q*7820+5000)//10000 if channel=='vc' else (max(0,q-512)*8695//10000 if taurus else (q*8064+5000)//10000)
            assert v==expected,(name,channel,q,v,expected)
    def refs(t):
        return [k for k,v in d.items() if v.endswith(hex(f[t])+'($gp)') and v.startswith('lhu ')]
    out=dict(file=name,handler=hex(f['handler']),volts_fn=hex(f['vc']),current_fn=hex(f['ic']),
             voltage_multiplier=mult.split(', ')[-1] if mult.startswith('lhu ') else 'fixed',
             V_refs=' '.join(map(hex,refs('V'))),I_refs=' '.join(map(hex,refs('I'))),
             voltage_lt30='',current_ge120='',RF_lt11='',extra_gate='',timer='',alarm_mask='',current_adc_min='')
    for k in refs('V'):
        if d[k+4].startswith('slti') and off(d[k+4])==30:
            out['voltage_lt30']=hex(k+4)
    candidates=[k for k in refs('I') if k<0x4000]
    if not candidates:
        return out
    k=candidates[0]
    start=k+28
    assert d[start].startswith('sltiu ') and off(d[start])==120
    end=off(d[start+4])
    extra=d[k+36].startswith('lbu ')
    rf=k+44 if extra else k+36
    assert d[rf].startswith('lhu ') and off(d[rf+4])==11
    assert off(d[rf+12])==3000
    timer=off(d[rf+20])
    mask=next(off(d[j]) for j in range(k+64,k+100,4) if d[j].startswith('ori '))
    from unicorn import UC_HOOK_CODE
    u.hook_add(UC_HOOK_CODE,lambda cpu,*args:cpu.emu_stop(),begin=BASE+end,end=BASE+end)
    for current,power,flag,arm in [(119,0,1,False),(120,10,1,True),(120,11,1,False),(121,0,0,not extra)]:
        put(f['I'],current)
        put(off(d[rf]),power)
        if extra:
            put(off(d[k+36]),flag)
        put(timer,0)
        assert d[k-4].startswith("beqz ") and off(d[k-4])==start
        import unicorn.mips_const as regs
        u.reg_write(getattr(regs,'UC_MIPS_REG_'+d[k-4].split('$')[1].split(',')[0].upper()),0)
        u.emu_start(BASE+k-4,BASE+0x61000,count=100)
        assert u.reg_read(UC_MIPS_REG_PC)==BASE+end
        result=int.from_bytes(u.mem_read(0x8000+timer,2),'little')
        assert result==(3000 if arm else 0),(name,current,power,result)
    out.update(current_ge120=hex(start),RF_lt11=hex(rf+4),extra_gate=d[k+36].split(', ')[-1] if extra else '',
               timer=3000,alarm_mask=hex(mask),current_adc_min=651 if taurus else 149)
    return out


if __name__=='__main__':
    with open('rails-map.csv','w',newline='') as f:
        for i,n,p in images(sys.argv[1]):
            row=check(n,group(p,0))
            peer=dis(group(p,1))
            [k]=[k for k,v in peer.items() if v.endswith(', 0x800') and v.startswith('lui ') and any('0x12($sp)' in peer.get(j,'') for j in range(k,k+56,4))]
            raw=[peer[j].split(', ')[-1] for j in range(k,k+40,4) if peer[j].startswith('lhu ') and '($gp)' in peer[j]]
            assert len(raw)==2
            row['peer_TX']=hex(k)
            for key,field in zip(['peer_AN1_extra','peer_AN2_extra'],raw):
                extra=[t for t,s in peer.items() if s.endswith(field) and not s.startswith('sh ') and not k<=t<k+40]
                row[key]=' '.join(map(hex,extra))
                for addr in extra:
                    assert key=='peer_AN2_extra'
                    assert {400,300,200,100}<={off(peer[j]) for j in range(addr,addr+172,4) if peer[j].startswith('slti')}
            if i==0:
                w=csv.DictWriter(f,row.keys())
                w.writeheader()
            w.writerow(row)
            print(i,row['extra_gate'],row['alarm_mask'])
