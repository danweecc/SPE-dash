"""Join static and live evidence by firmware name. No firmware needed."""
import csv,json,collections
from pathlib import Path


def events(name):
    with open('rails-'+name+'.jsonl') as f:
        return [json.loads(l) for l in f]


def summarize():
    with open('rails-map.csv') as f:
        index={x['file']:x for x in csv.DictReader(f)}
    trials=events('full')
    assert len(index)==len(trials)==25
    assert {d['name'] for d in trials}==set(index)
    for d in trials:
        name=d['name']
        obs=d['rows']
        assert 'Standby' in ''.join(obs[0]['lcd'])
        x=index[name]
        sel=[]
        pot=[]
        p0=[]
        for code in range(3):
            rows={r['tag']:r for r in obs if r['level']==code}
            ref=rows['ref']
            for tag,target in [('highV',[1023,0]),('zeroV',[0,0]),('highI',[500,1023])]:
                q=rows[tag]
                assert q['bias']==0 and q['pair']==target,(name,code,tag,q)
            assert ['LOW','MID','MAX'][code] in ref['lcd'][-1],(name,ref)
            sel.append(str(ref['sel']))
            pot.append(str(ref['pots'][1]) if ref['pots'][1] is not None else '-')
            p0.append(str(ref['pots'][0]))
        x.update(SEL_LMH='/'.join(sel),P1_LMH='/'.join(pot),P0_LMH='/'.join(p0))
    with open('rails-builds.csv','w',newline='') as f:
        w=csv.DictWriter(f,next(iter(index.values())).keys())
        w.writeheader()
        w.writerows(index.values())
    print('Matched 25 builds. 75 level samples, 225 short excursions.')
    print(collections.Counter((r['P1_LMH'],r['SEL_LMH']) for r in index.values()))
    held=events('hold')+events('boundary')
    assert len(held)==16
    with open('rails-long.csv','w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['file','AN1','AN2','AN0','V_internal','I_internal','bias_high_at','last_LCD'])
        for item in held:
            r=item['rows']
            trip=next((s[0] for s in r if s[3]),None)
            assert bool(trip)==(r[10][2]>=120 and not item.get('rf',0))
            w.writerow([item['name'],item['v'],item['i'],item.get('rf',0),r[10][1],r[10][2],trip,r[-1][-1]])
    print('16 long holds matched expected bias outcome')


if __name__=='__main__':
    summarize()
