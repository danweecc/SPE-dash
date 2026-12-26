"""Extract independent code references and summarize dual-core observations."""
import csv,sys,json
from fw import dis, group, images
from pathlib import Path


def refs(code):
    z=dis(code)
    out={}
    for key,cmd in [('P0','0x1100'),('P1','0x1200')]:
        pcs=[k for k,v in z.items() if v.startswith('sw ') and '0x5820(' in v and
             any(z.get(k-i,'').endswith(', '+cmd) for i in (4,8,12))]
        out[key+'_stores']=' '.join(map(hex,pcs))
    for addr in [0x805f,0x8069,0x806a,0x8073,0x8075,0x80a3,0x80a4,0x80a5]:
        out['ref_'+hex(addr)]=' '.join(hex(k) for k,v in z.items() if v.endswith('$zero, '+hex(addr)))
    out['PSU_labels']=sum(x in code for x in [b'PSU LOW:',b'PSU MID:',b'PSU MAX:'])
    out['bias_label']=b'BIAS CHECK' in code
    return out


def table():
    raw=[json.loads(x) for x in Path('pa-traces.jsonl').read_text().splitlines()]
    assert len(raw)==25
    for d in raw:
        r=d['rows']
        name=r[0]['file']
        assert 'Standby' in r[0]['screen'], name
        tx=[x for x in r if x['phase']=='tx']
        assert len(tx)==3 and all(x['bias']==0 for x in tx),name
        assert all(x['bias']==1 for x in r if x['phase']=='rx'),name
        first=[(t,c,v) for t,c,pc,v in d['events'] if c=='MF' and t>=2500]
        yield dict(file=name,id=r[0]['id'],levels=' '.join(['LOW','MID','MAX'][x['code']] for x in tx),
                   P0=' '.join(str(x['pot0']) for x in tx),
                   P1=' '.join(str(x['pot1']) for x in tx),
                   SEL=' '.join(str(x['sel']) for x in tx),
                   RF0=' '.join(str(x['rf0']) for x in [r[0],r[1],r[2],r[4]]),
                   bias_on=next(t-2500 for t,c,v in first if not v&2),
                   bias_off=next(t-2850 for t,c,v in first if t>=2850 and v&2),
                   live_stores=' '.join(sorted(set(x[1] for x in d['spi']))))


if __name__=='__main__':
    code={n:refs(group(p,0)) for _,n,p in images(sys.argv[1])}
    with open('pa-builds.csv','w',newline='') as f:
        for i,x in enumerate(table()):
            x.update(code[x['file']])
            if not i:
                w=csv.DictWriter(f,x.keys())
                w.writeheader()
            w.writerow(x)
            print(x['file'],x['P0_stores'],x['P1_stores'],x['bias_on'],x['bias_off'])
