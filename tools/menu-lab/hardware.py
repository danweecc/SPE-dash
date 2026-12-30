"""Read-only isolated replay of the model/series decision after the identity read."""
from unicorn import Uc,UC_ARCH_MIPS,UC_MODE_MIPS32
from unicorn.mips_const import *
# offsets from load address, after EEPROM 009C read to next call or return
V3=(0xa984,0x40a0)
DECISIONS={0:(0xa8c0,0x3f1c),1:V3,2:(0xab90,0x40d0),3:(0xa1f8,0x2ff00),
           6:(0xa9b8,0x4220),7:V3,8:V3}
def decode(i,flash,value):
    start,end=DECISIONS[i]
    c=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    c.mem_map(0,65536)
    c.mem_map(0x1d000000,0x30000)
    c.mem_write(0x1d000000,flash)
    c.reg_write(UC_MIPS_REG_GP,0xa0008170)
    c.reg_write(UC_MIPS_REG_SP,0xa000f000)
    c.mem_write(0xf010,(0x9d02ff00).to_bytes(4,'little'))
    count=0x1a6 if i==6 else 0x1a2
    c.mem_write(count+1,bytes([value]))
    c.emu_start(0x9d000000+start,0x9d000000+end,count=250)
    assert c.reg_read(UC_MIPS_REG_PC)==0x9d000000+end
    return c


# One representative selector per tested model/series. Never write an identity to EEPROM.
SERIES={0:(13,23,33),1:(41,43,45),2:(42,44,46),7:(41,43,45),8:(42,44,46)}
SERIES_RAM={0:932,1:957,2:953,5:834,7:957,8:957}

import json
from pathlib import Path
for i,b in enumerate(json.loads(Path(__file__).with_name("builds.json").read_text())):
    if "decision" in b: DECISIONS[i]=b["decision"]
    if "selectors" in b:
        SERIES[i]=b["selectors"]
        if "series_ram" in b: SERIES_RAM[i]=b["series_ram"]

def apply_series(cpu,i,series):
    if i==5 and series in (2,3):
        cpu.mem_write(834,bytes([series]))
        return
    if i not in SERIES or series not in range(1,len(SERIES[i])+1):
        raise ValueError('No tested hardware series override for this profile')
    result=decode(i,bytes(cpu.mem_read(0x1d000000,0x30000)),SERIES[i][series-1])
    if i not in SERIES_RAM:
        cpu.mem_write(418,bytes(result.mem_read(418,2)))
        return
    end=SERIES_RAM[i]
    assert result.mem_read(end,1)[0]==series
    for address,size in ((end-3,4),(418,1)):
        cpu.mem_write(address,bytes(result.mem_read(address,size)))

def compatibility(i,cpu):
    from emulator import builds
    b=builds[i]
    series=cpu.mem_read(SERIES_RAM[i],1)[0] if i in SERIES_RAM else None
    if i in SERIES and i not in SERIES_RAM:
        value=cpu.mem_read(419,1)[0]
        if value in SERIES[i]:series=SERIES[i].index(value)+1
    slots=(12 if i in (9,11) else 10 if i==24 else 11 if i in (4,5,10,26,27) else
           cpu.mem_read(422 if i in (6,25,34,35) else 418,1)[0])
    note='Power table passed the tested load and OFF round trip.'
    if i in (26,27,29,31,37):
        note='Power RAM overlap. OFF rewrote 0x821E-0x8220 in the synthetic power-table test.'
    elif i>=25:
        note='Power table passed the default synthetic OFF test. Other hardware variants unverified.'
    elif i==24:
        note='2011 uses a different EEPROM layout. The two 30-byte tables passed the tested OFF round trip.'
    elif i==20:
        note='Power RAM overlap on input 1 (60 m) and input 2 (160 m).'
    elif i==10:
        note='Power RAM overlap on input 1 (60 m) and input 2 (160 m). Input 2 (60 m) also overlaps a sample buffer.'
    elif i in (9,11):
        note='Legacy power RAM overlaps both inputs. Verify both 60 m and the last band slot before saving.'
    elif slots==12:
        note='12-slot power RAM overlaps input 1 slot 12 and input 2 slot 1.'
    return dict(sha256=b['sha256'],series=series,slots=slots,note=note)
