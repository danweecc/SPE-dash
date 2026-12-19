import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from explore import *
pages={'CONFIG':1,'ANTENNA':2,'CAT':3,'MANUAL':4,'DISPLAY':5,'TEMP':8,'ALARMS':9,'TUNANT':10,'RXANT':11}
names={1:'INPUT',2:'BAND-',3:'BAND+',4:'ANT',5:'L-',6:'L+',7:'C-',8:'C+',9:'TUNE',10:'OFF',11:'POWER',12:'DISPLAY',13:'OPERATE',14:'CAT',15:'LEFT',16:'RIGHT',17:'SET'}
sel=sys.argv[1:] or list(pages)
for n in sel:
    i=pages[n]; base=[17]+[16]*(i-1)+[17]
    d0,_=run(base)
    print('=====',n)
    for k in names:
        try: d,w=run(base+[k])
        except Exception as e: print(f'  {names[k]:8} EMULATION STOPPED ({e})'); continue
        diff=[(r,d['rows'][r].rstrip()) for r in range(8) if d['rows'][r]!=d0['rows'][r]]
        h=hl(d)
        if not diff and h==hl(d0) and not w: print(f'  {names[k]:8} no change'); continue
        print(f'  {names[k]:8} hl={h} writes={w}')
        for r,t in diff: print(f'      r{r}|{t}')
