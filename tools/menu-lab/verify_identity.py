"""Compare native identity migration with read-only serial LCD evidence."""
import csv
import re
import sys
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_PC
from emulator import builds, new, EEPROM, rows
from hardware import SERIES, SERIES_RAM, compatibility

# Entry of the identity routine. Only its first EEPROM field is simulated.
ENTRIES = {9:0x90e8,12:0xa06c,13:0xa044,14:0xa1e4,0:0xa85c,15:0xa85c,
           16:0xa8e8,17:0xaa2c,18:0xaab4,19:0xaab4,1:0xa894,7:0xa894}
BASE = 0x9d000000

def migration(i):
    cpu,_,_=new(i)
    writer=BASE+builds[i]['writer']
    reader=writer+0x218
    def access(c,pc,*args):
        nonlocal value
        addr=c.reg_read(UC_MIPS_REG_A0)
        dest=c.reg_read(UC_MIPS_REG_A1)
        if addr!=0x9c:
            assert pc==reader and addr==0xc0
            c.emu_stop()
            return
        if pc==reader:
            c.mem_write(dest & 65535,bytes([value]))
        else:
            value=dest & 255
        c.reg_write(UC_MIPS_REG_PC,c.reg_read(UC_MIPS_REG_RA))
    for pc in [writer,reader]:
        cpu.hook_add(UC_HOOK_CODE,access,begin=pc,end=pc)
    result={}
    for original in range(256):
        value=original
        cpu.mem_write(0,bytes(65536))
        cpu.reg_write(UC_MIPS_REG_SP,0xa000f000)
        cpu.emu_start(BASE+ENTRIES[i],BASE+0x2ff00,count=300)
        assert cpu.reg_read(UC_MIPS_REG_PC)==reader
        if value!=original:
            result[original]=value
        if i!=9:
            slots=cpu.mem_read(418,1)[0]
            assert slots==(12 if value==(41 if i in (1,7,16,17,18,19) else 13) else 11),(i,original,value,slots)
        if i in SERIES_RAM and value in SERIES[i]:
            assert cpu.mem_read(SERIES_RAM[i],1)[0]==SERIES[i].index(value)+1
    return ' '.join(f'{a}->{b}' for a,b in result.items())

def audit():
    for i,b in enumerate(builds):
        changes=migration(i) if i in ENTRIES else ''
        options=range(1,len(SERIES[i])+1) if i in SERIES else (2,3) if i==5 else (None,)
        for series in options:
            nv=EEPROM(i,b)
            cpu,step,_=new(i,eeprom=nv,series=series)
            nv.mark()
            assert 'CAT SETTING' in rows(step('c'))[0]
            info=rows(step('c'))
            assert 'Standby' in str(rows(step('c')))
            grid=rows(step('ss' if i in (9,11,24,26,27) else 's>s'))
            assert 'SET ANTENNA' in grid[0]
            assert 'Standby' in str(rows(step('d')))
            bands=sorted(map(int,re.findall(r'(\d+) m:', ' '.join(grid[1:5]))))
            assert len(bands)==compatibility(i,cpu)['slots']
            assert nv.report()['byte_requests']==0
            yield [i,b['file'],series or '',SERIES[i][series-1] if i in SERIES else '',
                   ' / '.join(r.strip() for r in info if any(t in r for t in ('EXPERT','Series','_'))),
                   ' '.join(map(str,bands)),0,hex(ENTRIES[i]) if i in ENTRIES else '',changes]

if __name__=='__main__':
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow('build file fixture selector system_info bands_m probe_writes startup_entry migration_decimal'.split())
    out.writerows(audit())
