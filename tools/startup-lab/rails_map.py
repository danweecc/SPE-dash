from fw import images,group,dis
import re,csv,sys


def fields(d):
    r=[k for k,v in d.items() if v.startswith('jal ') and d.get(k+4,'').startswith('lhu $a0, -') and d.get(k+8,'').startswith('lhu $a0, -') and d.get(k+12,'').startswith('jal ')]
    k=r[len(r)//2]
    return dict(zip(['v','i','V','I'],[int(d[j].split(', ')[-1].split('(')[0],0) for j in (k+4,k+8,k+16,k+24)]),vc=int(d[k].split()[1],0)&0x7ffff,ic=int(d[k+12].split()[1],0)&0x7ffff,handler=k)
