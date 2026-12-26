"""Verify offline PA observations and rebuild portable summaries."""
from pathlib import Path
import json,csv,collections

def lines(s):
    return [json.loads(v) for v in Path('guard-'+s+'.jsonl').read_text().splitlines()]
def write(name,rows):
    with open('guard-'+name+'.csv','w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,rows[0].keys())
        w.writeheader()
        w.writerows(rows)
def main():
    datasets=[lines(k) for k in ['map','heat','limits','cal','ack','edges','supply']]
    assert all(len(d)==25 for d in datasets)
    families={x['file']:x for x in csv.DictReader(open('guard-families.csv'))}
    rows=[];cycles=[];alarms=[];trips=[]
    for m,h,l,c,a,e,v in zip(*datasets):
        n=m['file']
        assert all(x['file']==n for x in (h,l,c,a,e,v))
        assert m['pairs']['0x3']=='SWR EXCEEDING LIMITS'
        for k,label in m['labels'].items():
            alarms.append(dict(file=n,mask=k,first_log=label,post_sites_and_events=str(m['sources'].get(k,[])),dispatch=m['dispatch'],logger=m['logger']))
        assert all(x['p0ram']==x['p0'] and x['auxram']==x['aux'] and x['offset_ram']==x['ofs'] and x['mul_ram']==x['mul'] for x in c['rows'][2:5])
        assert len(c['rows'])==7
        if c['edit']:
            assert len(c['edit']['tests'])==6
            assert [x['trim'] for x in c['rows'][2:5]]==[800,1000,1200]
            assert c['rows'][-1]['offset_ram']==c['rows'][0]['offset_ram']
            assert all(all(j not in (0x80dd,0x80de) for j,value,pc in x['writes']) for x in c['rows'])
        assert all(len(e['reads'][k])==2 for k in c['alias'])
        assert {s['level'] for s in e['samples']}=={0,1,2}
        assert e['second']['ALC']==1 and not e['second']['RF1'] and e['final']['RF1']==1
        assert all(s['ALC']==2 and s['RF1']==0 for s in e['samples'])
        tx=[s for s in v['rows'] if s['tag']=='tx']
        assert len(tx)==3 and {s['level'] for s in tx}=={0,1,2}
        for s in tx:
            assert s['amps']==3.5 and s['RF1']==0 and s['tx']==s['operate']==1
            assert s['target']==((30,35,48) if n.endswith('pk1') else (32,38,48))[s['level']]
            assert s['vi'][0]>0 and s['vi'][1]>0
        assert v['rows'][-1]['volts']<.05
        ee=e['events']
        marks=[(t,value) for t,k,value in ee if k=='PTT']
        assert len(marks)==8
        for j,s in enumerate(e['samples']+[e['second']]):
            (t,inp),(off,z)=marks[j*2:j*2+2]
            end=marks[j*2+2][0] if j<3 else off+300
            def delay(tag,value,release=False):
                start,stop=(off,end) if release else (t,off)
                return next((tm-start for tm,k,val in ee if start<=tm<stop and k==tag and val==value),'')
            cycles.append(dict(file=n,input=inp,level=s['level'],P0=s['P0'],P1=s['P1'],ALC=s['ALC'],RA6=s['RA6'],RF0=s['RF0'],SEL=s['SEL'],
                spi_on=delay('SPI2',inp),k7_on=delay('K7',1),bias_on=delay('RF1',0),
                spi_off=delay('SPI2',0,True),bias_off=delay('RF1',1,True),k7_off=delay('K7',0,True)))
        heat=[k[1] for k in h['tests'] if k[0]==2][1:]
        assert heat[-1]==m['thermal_trip']
        recover=next(t for t,state in h['recovery'] if state[1]==0)
        f=families[n]
        duty=l['duty']
        def delay_list(x):return '/'.join(str(t) for t,state,fault in x if state==1)
        c0=c['rows'][0]
        rows.append(dict(file=n,model=f['model'],thermal_MID=heat[0],thermal_LOW=heat[1],thermal_trip=heat[2],cooldown_at_or_below=recover,
                         drive_default=str(m['drive_timer'][0]),drive_alt=str(m['drive_timer'][1]),SWRpin=f['pin'],SWR_warning=f['warning'],SWR_direct=f['direct'],
                         MAX_raw='12000 or 16000' if n=='08_06_26_A.pk1' else duty['threshold'],
                         MAX_first_elapsed=' '.join(sorted(set(delay_list(d) for code,d in duty['delays']))),selector=duty['selector'],
                         slope_call=bool(l.get('module',{}).get('callers')),combiner_call=bool(l.get('combiner',{}).get('callers')),
                         TX_release_exit=a['release']!='0x0',repeat_latch=a['repeat']!='0x0',I_offset_EE=c['current_offset'],
                         I_invalid=c['rows'][1]['offset_ram'],I_init=c0['offset_ram'] if c['edit'] else '',I_percent=c0['mul_ram'],
                         V_per_mille=c0['trim'] if c['edit'] else 'fixed',V_editor=c['edit'].get('entry',''),bulk_count=len(c['bulk'].get('writes',[])),
                         shared_reads=' '.join(c['alias']),sha256=f['sha256']))
    assert len(set(x['file'] for x in rows))==25
    write('builds',rows);write('alarms',alarms);write('cycles',cycles)
    print('25 builds,',len(alarms),'labels,',len(cycles),'PTT intervals')
    data={}
    for origin in ('trials','recheck','legacy'):
        for x in lines(origin):
            data[x['file'],x['test']]=(origin,x)
    for (n,case),(origin,x) in sorted(data.items()):
        assert 'error' not in x,(n,case,x.get('error'))
        initial=x['changes'][0]
        assert initial[1]==0 and initial[5]==1,(n,case,initial)
        def time(i,value):
            return next((s[0]-2650 for s in x['changes'] if s[0]<=x['end']+300 and s[i]==value),'')
        trips.append(dict(file=n,case=case,source=origin,hold=x['end']-2650,
                          bias_release_by=time(1,1),OP_clear_by=time(5,0),bias_active_retry=1-x['final'][0],
                          OP_retry=x['final'][4],held=x['screens']['held'],retry=x['screens']['retry']))
    assert len(trips)==333,len(trips)
    write('outcomes',trips)
    counts=collections.Counter((x['case'],x['OP_retry']) for x in trips)
    expected={'drive':25,'both':25,'swrpin':23,'hot':19,'hotter':6,'peer0':4,'peer8':3,'rd9':2,
              'AL':0,'link':0,'reflected':5,'forward':0,'overdrive':0,'loweff':23,'nominal':0}
    for k,v in expected.items():
        assert counts[k,0]==v and counts[k,0]+counts[k,1]=={'hotter':6,'rd9':2}.get(k,25),k
    assert sum(r['repeat_latch'] for r in rows)==5
    assert sum(bool(r['shared_reads']) for r in rows)==3
    assert all(r['bias_on']!='' and r['bias_off']!='' for r in cycles)
    assert all((r['RA6']==1)==(r['file'].endswith('pk4') and r['level']==2) for r in cycles)
    assert sum(len(m['pairs']) for m in datasets[0])==514
    print('case, OP clear, OP still set')
    for case in sorted(set(x['case'] for x in trips)):print(case,counts[case,0],counts[case,1])
if __name__=='__main__':main()
