"""Regenerate evidence tables from offline observations, no firmware required."""
import csv,json
from pathlib import Path

def read(name):
    with Path(name+'.jsonl').open() as f:rows=list(map(json.loads,f))
    assert len(rows)==25 and not any('error' in r for r in rows),name
    return rows
def cells(parts):
    out=set()
    for part in parts.split():
        v=[int(x,16) for x in part.split('-')]
        out.update(range(v[0],v[-1]+1))
    return out
def spans(xs):
    out=[]
    for x in sorted(xs):
        if out and x==out[-1][1]+1:out[-1][1]=x
        else:out.append([x,x])
    return ' '.join(f'{x:04X}'+(f'-{y:04X}' if y>x else '') for x,y in out)
def save(name,rows):
    with open(name+'.csv','w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

def main():
    cases={k:read('service-'+k) for k in 'pair verify log entry accept controls alt volts display band mixed'.split()}
    summary=[];events=[];reset=[];mon=[]
    for i,(o,c) in enumerate(zip(read('observer-runs'),read('guard-cal'))):
        name=o['file']
        assert c['file']==name and all(rows[i]['file']==name for rows in cases.values())
        p={k:rows[i]['phases'] for k,rows in cases.items()}
        for case,phases in p.items():
            for j,s in enumerate(phases):
                events.append(dict(file=name,case=case,step=j,tick=s['t'],writes=s['writes'],touched=s['touched'],changed=s['changed'],lcd=s['screen']))
        v=cases['verify'][i]
        assert not v['other'] and not v['non_ff']
        def covered(case):return cells(' '.join(s['touched'] for s in p[case][1:3]))
        a=covered('pair')
        assert a==covered('verify') and 'RESTORING FACTORY' in p['pair'][1]['screen']
        assert not a&cells('805F-809C 80DD-80E0')
        if not name.endswith('pk1'):assert not a&cells('809D-80A5')
        assert (len(a&cells('10000-1FFFF'))==65536)==(i!=24)
        marker=p['accept'][6]['details'] if len(p['accept'])>6 else {}
        assert all(s['writes']==0 for s in p['entry'][2:])
        assert bool(marker)==(i not in (11,24))
        address=next(iter(marker),'')
        if address:
            assert marker[address]==[255,1] and v['survivors'][address]==1
            assert p['log'][1]['details'][address]==[1,255]
        controls=p['controls'];volts=p['volts'];disp=p['display']
        assert 'FACTORY DEFAULTS' in disp[-2]['screen'] and disp[-1]['touched']=='7FFF-8000'
        alt=p['alt'][1]['touched']
        assert alt==('805F-807F' if i==9 else '')
        summary.append(dict(file=name,entry='warning' if address else 'direct',marker=address,after_reset=v['survivors'].get(address,''),
          power_Lplus=controls[3]['touched'],power_right=controls[4]['touched'],current_Lplus=controls[6]['touched'],current_right=controls[7]['touched'],
          second_page=volts[3]['screen'].split('|')[4],second_Lplus=volts[4]['touched'],second_right=volts[5]['touched'],
          display_INPUT=disp[-1]['touched'],display_values=' '.join(str(v[1]) for v in disp[-1]['details'].values()),power_Cplus=p['mixed'][3]['touched'] if len(p['band'])>1 else '',current_BANDplus=p['mixed'][6]['touched'] if len(p['band'])>1 else '',V_BANDplus=p['band'][-1]['touched'] if len(p['band'])>1 else '',V_after_mixed=p['mixed'][-1]['touched'] if len(p['mixed'])>1 else '',alt_reset=alt))
        reset.append(dict(file=name,reset_unique=len(a),stores=sum(s['writes'] for s in p['verify'][1:3]),reset_FF=spans(a),reboot=p['verify'][3]['touched'],
          log_page=cases['log'][i].get('page',''),log_touched=p['log'][1]['touched'] if address else 'untested',
          log_reboot=p['log'][-1]['touched'] if address else '',alternate=alt))
        assert o['initial']['bias'] and o['initial']['op'] and not o['final']['bias'] and not o['final']['op']
        e=[x for x in o['events'] if x['t']>2650]
        def when(pred):return next(x['t']-2650 for x in e if pred(x))
        k=next((x['t']-2650 for x in e if not x['k7']),None);b=when(lambda x:not x['bias'])
        mon.append(dict(file=name,reference_drive=when(lambda x:'drive' in x['reference']),mask=when(lambda x:int(x['fault'],16)&2),
          K7_low=k,bias_release=b,operate_clear=when(lambda x:not x['op']),bias_after_K7=b-k if k is not None else None,flags=' / '.join(sorted({s for x in e for s in x['flags']}))))
    save('service-access',summary);save('service-reset',reset);save('service-steps',events);save('observer-edges',mon)
    print(len(summary),'builds',len(events),'phase snapshots')
if __name__=='__main__':main()
