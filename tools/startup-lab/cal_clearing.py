"""Compare key-only alarm screen trials, including equal-value writes."""
import csv
from calibration import records
from service import spans

def indexed(case):
    data=records('cal-'+case)
    rows={r['file']:r for r in data}
    assert len(rows)==len(data),case
    return rows

def compare(hidden,ordinary,site):
    n=site['file']
    mark=int(site['marker'],16)
    h=hidden['states']
    o=ordinary['states']
    assert h[:-5]==o[:-1],n
    assert 'LOG' in o[-2]['lcd'] and o[-2]['marker']==1,n
    assert h[-5]['key']=='ANT+OFF' and o[-1]['key']=='TUNE+OPERATE',n
    def writes(states):
        return [(int(k,16),old,new) for s in states for k,old,new in s['writes']]
    a=writes(h[-5:-3])
    b=writes(o[-1:])
    assert [w for w in a if w[0]==mark]==[(mark,1,255)],n
    assert not any(k==mark for k,_,_ in b) and o[-1]['marker']==1,n
    assert h[-3]['key']=='reboot' and h[-3]['marker']==255 and '*' not in h[-3]['lcd'],n
    assert '*' in h[0]['lcd'] and 'WARRANTY' in h[-1]['lcd'],n
    assert h[-1]['marker']==255,n
    trim=lambda ws:[k for k,_,_ in ws if 0x805f<=k<=0x80a5]
    assert trim(a) and not trim(b),n
    assert not any(k>=0x10000 for k,_,_ in a+b),n
    return dict(file=n,marker=site['marker'],save_pc=site['save'],accept_pc=site['accept'],clear_pc=site['clear'],
        ordinary_marker=o[-1]['marker'],ordinary_stores=len(b),ordinary_touched=spans(k for k,_,_ in b),
        ordinary_changed=ordinary['changed'],hidden_marker=h[-4]['marker'],hidden_stores=len(a),
        hidden_touched=spans(k for k,_,_ in a),hidden_changed=hidden['changed'],trim_writes=len(trim(a)),
        trim_addresses=spans(trim(a)),trim_changed=sum(0x805f<=k<=0x80a5 and v!=u for k,u,v in a),
        reboot_marker=h[-3]['marker'],reboot_banner=h[-3]['lcd'].split('|')[1],warning_returned='yes')

if __name__=='__main__':
    sites=indexed('marker')
    a=indexed('log')
    b=indexed('ordinary')
    assert len(sites)==23 and a.keys()==b.keys()==sites.keys()
    rows=[compare(a[n],b[n],sites[n]) for n in sites]
    with open('cal-clearing.csv','w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for k in ('hidden_stores','ordinary_stores','trim_writes','trim_changed'):
        print(k,min(r[k] for r in rows),max(r[k] for r in rows))
