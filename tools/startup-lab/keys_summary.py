"""Combine scanner, isolated dispatch and paired evidence. No firmware needed."""
import json,csv,collections
def csvrows(name):
    with open(name+'.csv',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def byfile(name):return {r['file']:r for r in csvrows(name)}
def logs(name):
    with open('keys-'+name+'.jsonl') as f:return {r['file']:r for r in map(json.loads,f)}
scan=csvrows('keys-scanner')
names=list(dict.fromkeys(x['file'] for x in scan))
assert len(names)==25 and len(scan)==422
cases={x:logs(x) for x in 'time config log extra classic manual events two report'.split()}
assert all(list(r)==names for r in cases.values())
reset=byfile('service-reset');clear=byfile('cal-clearing');access=byfile('service-access')
pages=csvrows('keys-pages')
assert len(pages)==12512 and all(x['execution']=='ok' for x in pages)
assert all(x['writer_arguments']=='7FFF-8000' for x in pages if x['event_hex']=='113')
assert not any(x['diff_from_123']=='1' for x in pages if x['event_hex']=='114')
labels=['TUNE + OPERATE','DISPLAY + INPUT','DISPLAY + C-','DISPLAY + C+','DISPLAY + L-','DISPLAY + L+','POWER + C-','POWER + C+','CAT + C-','CAT + C+','POWER + L-','POWER + L+','CAT + L-','CAT + L+','OFF + INPUT','OFF + C-','OFF + ANT']
with open('keys-index.csv','w',newline='') as f,open('keys-builds.csv','w',newline='') as g:
    w=csv.writer(f);v=csv.writer(g)
    w.writerow(['file','pair','raw_hex','event_hex','page_hex','screen','action','direct_EEPROM_hex','follow_up_or_limit'])
    v.writerow(['file','chords','pages','display_input_7FFF_8000_decimal','standby_display_Cplus','accept_marker','log_detail','log_CAT','log_OPERATE','system_info_audio','time_reset_menu','time_reset_stores_hex','secondary_OFF_ANT'])
    for i,n in enumerate(names):
        def states(k):return cases[k][n]['states']
        ev=cases['events'][n];log=states('log');ext=states('extra')
        assert [x[3] for x in ev['atu']]==[-50,50,-10,10,-10,10,-5,5]
        assert all(x[2]==x[3] and not x[4] for x in ev['atu'])
        assert all(t['count']==0 for t in states('manual'))
        two=i in (4,5,10)
        if two:
            assert [t['addresses'] for t in states('two')[:4]]==['','','806B','8089']
            assert all(t['count']==0 for t in states('report'))
        assert (ext[2]['addresses']=='0032')==(not n.endswith('pk1'))
        active={x['event_hex']:x['raw_hex'] for x in scan if x['file']==n}
        sub=[x for x in pages if x['file']==n]
        bycode=collections.defaultdict(list)
        for x in sub:
            if x['diff_from_123']=='1':bycode[x['event_hex']].append(x['page_hex'])
        assert set(bycode)<=set(active)
        manual=bycode['119'][0];alarm=bycode['112'][0]
        time=states('time') or states('config')
        menu=('FAN NOISE' if two else 'BANK' if i==9 else 'CONFIG') if time else ''
        if menu:assert time[-1]['addresses'].startswith('0048-004B')
        gate='POWER + C- first' if '00' in bycode['118'] else 'direct' if n in clear else 'none'
        if n in clear:
            assert ev['armed'][3][1].startswith('OP Time')
            assert ev['plain'][2][1].startswith('OP Time')==(gate=='direct')
        def title(idx):
            if not ev['counters']:return ''
            h=ev['counters'][idx][1].split('|')[0]
            return h.split(':')[0] if h!='ALARMS LOG' else ''
        tones=[]
        standby='PA setup' if two else 'none' if i==24 else 'XCTR_MUL'
        for j,label in enumerate(labels,18):
            code=f'{256+j:03X}'
            def emit(pg,name,action,ee='none',note=''):
                w.writerow([n,label,active.get(code,''),code,pg,name,action,ee,note])
            if code not in active:emit('','-','not decoded');continue
            if j==19:
                emit('all','global','reload LCD settings','7FFF-8000','after key admission');continue
            if not bycode[code]:emit('','-','no distinct handler found');continue
            for pg in bycode[code]:
                if j==18:
                    touched=clear[n]['ordinary_touched'] if n in clear else states('classic')[-1]['addresses']
                    emit(pg,'ALARMS LOG','clear history',touched)
                elif j==32:emit(pg,'STANDBY','factory defaults',reset[n]['reset_FF'],'FF including ATU banks from 2015')
                elif j==34:
                    if pg==alarm:emit(pg,'ALARMS LOG','clear marker and serialize live tables',clear[n]['hidden_touched'],'includes calibration')
                    elif pg=='13':emit(pg,'OPERATE voltage','toggle counter processing inhibit',note='RAM only')
                    else:emit(pg,menu,'erase operating time',time[-1]['addresses'],'see keys-time or keys-config')
                elif j==33 and pg=='00':emit(pg,'STANDBY','erase power codes','805F-807F')
                elif j==23:emit(pg,'ALARMS LOG','set RAM history count to ten',note='empty slots may look like faults')
                elif pg==manual:
                    if j==21:emit(pg,'MANUAL TUNE','timer trim',note='arrows immediately write 80D9')
                    else:
                        delta=ev['atu'][j-24][3]
                        emit(pg,'MANUAL TUNE',('L' if j>=28 else 'C')+f' {delta:+d}',note='working code only, separate save')
                elif pg=='00':
                    if j==24:emit(pg,'STANDBY','enable log detail controls')
                    elif two:emit(pg,'STANDBY','arm PA setup',note='OPERATE then C+ and RIGHT wrote 806B and 8089')
                    else:emit(pg,'STANDBY','arm XCTR_MUL',note='virtual PTT then arrows wrote 0032 at 40 m')
                elif j in (33,22) or (j==21 and pg=='0E'):
                    tones.append(label);emit(pg,'SYSTEM INFO','queue buzzer pattern')
                elif pg=='14' and two:emit(pg,'MEASUREMENTS REPORT','set service flag and refresh output',note='no stores on tested keys')
                else:
                    assert j==21
                    emit(pg,'OPERATE main' if int(pg,16)==int(alarm,16)+2 else 'OPERATE voltage','open service prompt or editor',note='accept 01 at '+access[n]['marker'] if access[n]['marker'] else 'direct editor')
        v.writerow([n,len(active),len(sub)//17,' '.join(str(t[2]) for t in log[0]['writes']),standby,access[n]['marker'],gate,title(2),title(4),' / '.join(tones),menu,time[-1]['addresses'] if menu else '','inhibit toggle' if i in (9,20) else ''])
print('25 builds, 422 scanner pairs, 12512 event trials, 200 manual adjustments verified')
