import sys, json, time; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from explore import *
start=[int(x) for x in sys.argv[1].split(',')]
keys=[int(x) for x in sys.argv[2].split(',')]
limit=int(sys.argv[3]) if len(sys.argv)>3 else 400
def sid(d): return '\n'.join(d['rows'])+'\n'+'\n'.join(d['attributes'])
d0,_=run(start)
seen={sid(d0):0}; states=[(start,d0,0)]; edges=[]
q=[0]; t=time.time()
while q and len(states)<limit:
    i=q.pop(0); seq,d,wc=states[i]
    for k in keys:
        try: d2,w=run(seq+[k])
        except Exception as e: edges.append((i,k,'ERR',0)); continue
        s=sid(d2)
        if s not in seen:
            seen[s]=len(states); states.append((seq+[k],d2,len(w))); q.append(seen[s])
        edges.append((i,k,seen[s],len(w)-wc, [x for x in w[wc:]][:6]))
print('states',len(states),'time %.0fs'%(time.time()-t))
json.dump({'states':[{'seq':s,'rows':d['rows'],'hl':hl(d)} for s,d,_ in states],'edges':edges},open(sys.argv[4],'w'))
