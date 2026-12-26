"""Locate event branches and resolve compiler key tables in the application."""
from guard_cal import *
import struct,re
def analyze(i,b):
    d=dis(b)
    a=max(k for k,v in d.items() if v.endswith('$zero, 0x113') and k < (0x11000 if i==24 else 0x1a000))
    t=next(k for k in range(a,a-460,-4) if d.get(k,'').startswith('sb $v0,') and 'gp' in d[k])
    key=d[t].split()[-1]
    def table(x):
        s=0 if d[x+12].startswith("lui ") else (0 if d[x+16].startswith("lui ") else -4);h=imm(d[x+16] if d[x+16].startswith("lui ") else d[x+12+s]);l=imm(d[x+20+s]);base=(h<<16)+l-BASE
        return [j-BASE for j in struct.unpack_from('<%dI'%imm(d[x]),b,base)]
    dispatch=0xf450 if i==24 else next(k for k,v in d.items() if k>a+700 and v.startswith('sltiu ') and d.get(k+12,'').startswith('lui ') and d.get(k+32,'').startswith('jr ') and 24<=imm(v)<=40)
    pages={}
    for j,y in enumerate(table(dispatch)):
        if d[y].startswith('jal '):pages[imm(d[y])&0x7ffff]=j
    def page(k):
        return next((hex(p) for y,p in pages.items() if y<=k<y+1024 and not any(d.get(x)=='jr $ra' for x in range(y,k,4))),'?')
    tabs={};other={}
    for k,v in d.items():
        if not v.startswith('lbu ') or not v.endswith(key):continue
        x=next((j for j in range(k,k+24,4) if d.get(j,'').startswith('sltiu ') and d.get(j+32,'').startswith('jr ') and any(d.get(j+h,'').startswith('lui ') for h in (12,16))),None)
        if x:
            low=-imm(d[x-4]); targets=table(x)
            if low+len(targets)>18:
                tabs[hex(k)+'/'+page(k)]={f'{j:02X}':hex(y) for j,y in enumerate(targets,low) if j>=18}
        else:
            cmp=[v.split()[-1] for v in [d.get(j,'') for j in range(k,k+80,4)] if re.match('addiu .*?, .zero, 0x1[2-f]$|addiu .*?, .zero, 0x2[012]$',v)]
            other[hex(k)+'/'+page(k)]=cmp
    return dict(key=key,dispatch=hex(dispatch),pages={hex(p):hex(y) for y,p in pages.items()},tables=tabs,other=other,branches={hex(k):d[k] for k in range(t,a+144,4) if re.search('0x1[12][0-9a-f]$',d[k]) or d[k].startswith('b')})
if __name__=='__main__':
    out={}
    for i,n,p in images(sys.argv[1]):
        r=out[n]=analyze(i,group(p,0))
        print(i,r['dispatch'],[(k,len(v)) for k,v in r['tables'].items()],{k:v for k,v in r['other'].items() if v})
    json.dump(out,open('keys-dispatch.json','w'),indent=2)
