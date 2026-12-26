"""Replay all 17-contact subsets through the primary application's own MIPS scanner."""
from guard_cal import *
import struct,collections,itertools
labels='- INPUT BAND- BAND+ ANT L- L+ C- C+ TUNE OFF POWER DISPLAY OPERATE CAT LEFT RIGHT SET'.split()
def scan(b,d,*,raw=False):
    a=next(k for k,v in d.items() if v=='lbu $a2, 3($a0)' and k<0x6000)
    k=b.index(bytes.fromhex('00380034002c001c'))+104
    assert imm(d[a+32])==((k+32768)%65536)-32768
    masks={}
    for j in range(4):
        for h in range(5):
            t=b[k-j*32+(31^(1<<h))]&63
            if t:masks[t]=1<<(8*j+h)
    assert sorted(masks)==list(range(1,18))
    vals=[0x1f1f1f1f]
    for i in range(1,18):vals.extend([x^masks[i] for x in vals])
    u=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
    u.mem_map(0,65536);u.mem_map(0x1d000000,0x80000);u.mem_map(0x2000000,0x100000)
    u.mem_write(0x1d000000,b)
    u.mem_write(0x2000000,struct.pack('<131072I',*vals))
    # jal scanner / move a0,s0 / sb v0,0(s1) / increment / bne / increment
    u.mem_write(0x1d070000,struct.pack('<6I',0xc000000|((BASE+a)>>2&0x3ffffff),0x02002021,0xa2220000,0x26100004,0x1612fffb,0x26310001))
    for reg,v in [(UC_MIPS_REG_GP,0xa0008170),(UC_MIPS_REG_SP,0xa000f000),(UC_MIPS_REG_S0,0x82000000),(UC_MIPS_REG_S1,0x82080000),(UC_MIPS_REG_S2,0x82080000)]:u.reg_write(reg,v)
    u.emu_start(BASE+0x70000,BASE+0x70018)
    assert u.reg_read(UC_MIPS_REG_S1)==0x820a0000
    res=u.mem_read(0x2080000,len(vals))
    if raw:return res
    counts=collections.Counter(res)
    hits={}
    for j,v in enumerate(res):
        if (v&63)>17 and v not in hits:hits[v]=[]
        if (v&63)>17 and j.bit_count()==2:hits[v].append('+'.join(labels[i+1] for i in range(17) if j>>i&1))
    assert all(len(x)==1 for x in hits.values()),hits
    return hex(a),{f'{v:02X}':(hits[v][0],counts[v]) for v in sorted(hits)},sum(c for v,c in counts.items() if 0<(v&63)<=17)-17
if __name__=='__main__':
    with open('keys-scanner.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(['file','scanner','raw_hex','event_hex','pair','all_masks_including_aliases','multi_masks_reporting_single_per_build'])
        for i,n,p in images(sys.argv[1]):
            b=group(p,0);a,hits,singles=scan(b,dis(b))
            print(i,len(hits),','.join(hits))
            for v,(pair,count) in hits.items():w.writerow([n,a,v,f'{256+(int(v,16)&63):03X}',pair,count,singles])
