import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from explore import *
pages={'CONFIG':1,'ANTENNA':2,'CAT':3,'TEMP':8,'TUNANT':10,'RXANT':11}
def focus(d):
    h=hl(d); return ' | '.join(f'r{r}c{c}:{t}' for r,c,t in h) or '-'
for n in sys.argv[1:]:
    i=pages[n]; base=[17]+[16]*(i-1)+[17]
    d0,_=run(base); t0=d0['rows'][0]
    print('=====',n, 'start', focus(d0), '|', d0['rows'][6].strip('· '))
    seq=[];k=[]
    for step in range(60):
        k.append(16); d,_=run(base+k); f=focus(d); seq.append(f)
        if f==focus(d0): break
    print('  RIGHT cycle (%d):'%len(seq), seq)
    k=[];seql=[]
    for step in range(60):
        k.append(15); d,_=run(base+k); f=focus(d); seql.append(f)
        if f==focus(d0): break
    print('  LEFT cycle (%d):'%len(seql), seql[:6],'...')
    positions=[focus(d0)]+seq[:-1]
    for p,fp in enumerate(positions):
        pre=base+[16]*p
        vals=[];ws=[]
        for m in range(1,14):
            try: d,w=run(pre+[17]*m)
            except Exception as e: vals.append('EMU-ERR'); break
            ws=w
            if d['rows'][0]!=t0: vals.append('LEFT PAGE -> '+d['rows'][0].strip('· ')+' / '+d['rows'][2].strip()); break
            vals.append(focus(d))
            if focus(d)==fp: break
        print(f'  [{p}] {fp}  SET x n -> {vals}  writes={len(ws)}')
