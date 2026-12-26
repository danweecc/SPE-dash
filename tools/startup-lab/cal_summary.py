"""Verify captured results and produce tables without any firmware."""
import csv
from calibration import records,limits
def save(n,rows):
    with open('cal-'+n+'.csv','w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
def main():
    fields=[];summary=[];gates=[];consumers=[]
    manual={x['file']:x['states'] for x in records('cal-manual')}
    legacy={x['file']:x for x in records('cal-legacy')}
    for t,a,l,h,d,z in zip(*(records('cal-'+k) for k in ('trace','accept','live','check','drive','timer')),strict=True):
        n=t['file']
        assert all(x['file']==n for x in (a,l,h,d,z))
        assert not l['unexpected'] and not h['diffs'] and h['read_only'] and h['planned']==h['stores']
        assert z['counts']==list(range(17980,18021))
        assert all((v-115)%256==w for v,w in zip(d['values']['120'],d['values']['5']))
        assert all(0x1100|v in d['spi'] for vs in d['values'].values() for v in vs)
        marker=a['marker']
        s=a['states'] if marker else legacy[n]['states']
        gate=a['gate'] if marker else legacy[n]['gate']
        if marker:
            assert [r['gate'] for r in s]==[0,0,0,0,0,0,1,0,0,0,1]
            assert all(not r['writes'] for r in s[1:6])
            assert s[6]['writes']==[[marker,255,1]] and s[8]['marker']==1
            assert '*' in s[8]['lcd'] and 'POWER_IN SETUP' in s[-1]['lcd']
        else:assert [r['gate'] for r in s]==[0,0,1,0]
        m=manual[n]
        assert '[+003]' in m[-4]['lcd'] and not m[-4]['writes'] and not m[-1]['writes']
        assert m[-3]['writes']==[['0x80d9',3,4]] and m[-2]['writes']==[['0x80d9',4,3]]
        gates.append(dict(file=n,timer_gate=hex(z['timer_gate']),timer_editor=z['editor'],
          after_DISPLAY='manual' if 'MANUAL' in m[-1]['lcd'] else 'standby',marker=marker,marker_RAM=hex(a['reads'][marker][0]) if marker else '',gate_RAM=hex(gate),
          entry='prompt' if marker else 'direct',gate_values=' '.join(str(x['gate']) for x in s),
          banner=s[8]['lcd'].split('|')[1] if marker else s[0]['lcd'].split('|')[1],lcd=s[-1 if marker else 2]['lcd'].split('|')[4]))
        def refs(key):
            return ' '.join(sorted(set(pc for k,v in l['reads'].items() if k==key or k.startswith(key+' ') for pc in v)))
        for x in t['rows']:
            key=x['field'];lo,hi=limits(key)
            if 'mismatches' in x:
                observed=dict(x['mismatches'])
                for j in range(256):
                    value=j-256 if lo<0 and j>=128 else j
                    assert observed.get(j,value)==(value if lo<=value<=hi else x['fallback']),(n,key,j)
            else:
                for j,v in x['bounds']:assert v==(j if lo<=j<=hi else x['fallback'])
            alias=key.endswith(' 10') and n.endswith('pk1')
            fields.append(dict(file=n,field=key,EEPROM=hex(x['ee']),RAM=hex(x['ram']),read_pc=hex(x['site']),
                        minimum=lo,maximum=hi,isolated_fallback=x['fallback'],raw_FF=x.get('ff',x['fallback']),
                        scope='extra alias' if alias else 'selector at zero' if key=='P1 MAX' else 'fixture',
                        observed_readers=refs(key)))
        for k,ptr,pc in t['margin']:
            fields.append(dict(file=n,field='LOW reduction '+str(k-0x80a6),EEPROM=hex(k),RAM=hex(ptr),read_pc=hex(pc),
                        minimum=0,maximum='loaded LOW',isolated_fallback=0,raw_FF=0,scope='dependent',observed_readers=''))
        for key,v in t['refs'].items():
            consumers.append(dict(file=n,field=key,observed_RAM_read_PC=refs(key),direct_reference_candidates=' '.join(v)))
        fallback={r['field']:r['fallback'] for r in t['rows']}
        summary.append(dict(file=n,loader=hex(t['entry']),validated=h['checked'],I_bad=fallback['I offset'],I_init=t['flags'][1][2] if t['flags'][1][1] else '',
         gain=fallback['I gain'],V=fallback.get('V gain','fixed'),timer_bad=fallback['Timer trim'],compare=z['compare'],
         selector=hex(t['selector']) if t['selector'] else '',P1_MAX=' / '.join(k+' for '+('all' if len(v)==256 else 'other' if len(v)>128 else ','.join(map(str,v))) for k,v in t['selector_runs'].items()),
         cold_subtract=120-min(d['values']['120']),SPI=d['store'],P0_MAX_5=d['values']['5'][0],
         TX_samples=' / '.join(str(r['level'])+' '+str(r['pots'])+' SEL '+str(r['relay']) for r in l['samples'])))
    assert len(summary)==25
    save('builds',summary);save('fields',fields);save('gates',gates);save('consumers',consumers)
    print(len(fields),'mapped rows',sum(r['validated'] for r in summary),'paired comparisons')
if __name__=='__main__':main()
