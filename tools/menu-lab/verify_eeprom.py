"""Replay isolated, named procedures and export the evidence."""
import csv, json, tempfile, zipfile, sys
from pathlib import Path
from emulator import new,builds,rows,focus,EEPROM
from eeprom import profile

def check_antenna_tables(i,a,path):
    """Save distinct 160 m assignments, then reopen each table from disk."""
    two=i in (4,5,10,24,26,27)
    size=20 if i==24 else 24 if i in (9,11) else 22
    def enter(side):
        n=EEPROM(i,a,path)
        step=new(i,bank_b=bool(side and not two),eeprom=n)[1]
        route=('i' if two and side else '')+('ss' if i in (9,11,24,26,27) else 's>s')
        b=step(route)
        assert not n.report()['byte_requests'], (i,side)
        return n,step,rows(b)[1].split('20 m:' if i==24 else '30 m:')[0]
    # SET skips a port already occupied in the same band.
    for side,keys in enumerate(('s>ss<<s','ss>s<<s')):
        n,step,_=enter(side)
        step(keys)
        assert n.report()['byte_requests']==size, (i,side)
    for side,packed in enumerate((0x31,0x12)):
        n,_,row=enter(side)
        assert n.cells[(0x8001+20*side if i==24 else 0x8100+(22 if two else 24)*side)]==packed, (i,side)
        ports=[int(c) for c in row.split(':',1)[1] if c.isdigit()]
        assert ports==[packed&15,packed>>4], (i,side,row)

def verify(out):
    out=Path(out)
    out.mkdir(exist_ok=False)
    results=[]
    with zipfile.ZipFile(out/'evidence.zip','x',zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as tmp:
        for i,a in enumerate(builds):
            def boot(n):
                return new(i,eeprom=n)[1]
            def fresh():
                return EEPROM(i,a)
            def reopen(path):
                return EEPROM(i,a,path)
            check_antenna_tables(i,a,Path(tmp)/f'{i}-antenna.json')
            seed=fresh()
            boot(seed)('s<s')
            assert seed.report()['byte_requests']
            two=i in (4,5,10,24,26,27)
            older=i in (9,11,24,26,27)
            civ=i in (0,1,2,6,7,8,15,16,17,18,19,22,23,25,28,34,35,36)
            p='s'+'>'*(1 if older else 2)+'s'
            icom=p+('>' if i in (3,12,13,14,20,21,24,29,30,31,32,33) else '')+'s'
            beep='s'+'>'*(4 if older else 5)
            display='s'+'>'*(3 if older else 4)+'s'
            exitcat=p+('<<' if ((older or two) and i!=24) or i==37 else '<')+'s'
            def case(name,seq,expected=None,cold=False):
                n=fresh()
                if not cold:n.cells=seed.cells.copy()
                step=boot(n)
                assert not n.report()['byte_requests']
                n.mark()
                folder=f'{i:02d}/{name}/'
                for j,ch in enumerate(seq):
                    if ch=='r':
                        step=boot(n)
                        continue
                    b=step(ch)
                    z.writestr(folder+f'{j+1:02d}.bin',b)
                r=n.report()
                if expected:assert r['status']==expected,(i,name,r['status'],r['changes'])
                z.writestr(folder+'audit.json',json.dumps(r,indent=2))
                results.append([i,a['model'],a['file'],profile(i),name,seq,r['status'],r['byte_requests'],
                                r['transitions'],len(r['changes']),' '.join(f'{k}={x:02X}->{y:02X}' for k,(x,y) in r['changes'].items()),
                                rows(b)[0].strip(),focus(b)])
                return b,r
            clean='no writes observed'
            same='same-value writes'
            changed='net change'
            case('initial-SET-exit','s<s',changed,True)
            case('repeat-SET-exit','s<s',same)
            case('CAT-report-cycle','ccc',clean)
            case('SET-browse-DISPLAY','s><d',clean)
            case('CAT-selector-exit',exitcat,clean)
            case('DISPLAY-quit',display+'s',clean)
            case('DISPLAY-defaults',display+'i')
            case('DISPLAY-down-up',display+'lL','changed then restored')
            case('antenna-last-item','s'+('' if older else '>')+'s<s')
            if not older:case('CONFIG-save','ss<s',same)
            if not two and i!=11:case('temp-save','s'+'>'*(6 if older else 7)+'s<s',same)
            b,r=case('beep-DISPLAY-reenter',beep+'sds',clean)
            assert 'BEEP    On' in str(rows(b))
            b,r=case('beep-DISPLAY-reload',beep+'sdrs',clean)
            assert 'BEEP    Off' in str(rows(b))
            # 2011 retains the main cursor on BEEP after DISPLAY.
            leave=('s>>>>>>>s' if i==24 else 's<s')
            case('beep-revert-exit',beep+'ssd'+leave,same)
            b,r=case('beep-later-exit',beep+'sd'+leave+'rs',changed)
            assert 'BEEP    On' in str(rows(b))
            for input_id,prefix in [(1,''),(2,'i')]:
                route=prefix+icom
                label=f'input{input_id}-'
                b,r=case(label+'ICOM-open',route,clean)
                assert ('SET CIV' if civ else 'BAUD-RATE') in rows(b)[0] and f'INPUT {input_id}' in rows(b)[0]
                case(label+'ICOM-DISPLAY',route+'d',clean)
                if civ:
                    addr='080E4' if input_id==1 else '080E5'
                    b,r=case(label+'preview-DISPLAY',route+'>d'+icom,clean)
                    assert '00h' in rows(b)[3]
                    b,r=case(label+'disable-reload',route+'isr'+route,changed)
                    assert r['changes']=={addr:[0,255]} and 'DISABLED' in rows(b)[3]
                    b,r=case(label+'01-reload',route+'>sr'+route,changed)
                    assert r['changes']=={addr:[0,1]} and '01h' in rows(b)[3]
                    b,r=case(label+'01-decrement',route+'>sr'+route+'<s',changed)
                    assert r['changes']=={addr:[0,255]}
                    case(label+'same-address-save',route+'>sr'+route+'s',changed)
                    case(label+'baud-confirm',route+'>ss')
                else:case(label+'baud-confirm',route+'s')
            if civ:
                none=p+'>>>>>>>s'
                b,r=case('NONE-select',none,changed if i in (0,15,22,23) else clean)
                if i not in (0,15,22,23):
                    assert 'CONFIRM' in str(rows(b))
                    case('NONE-no-save',none+'>>s',clean)
                    case('NONE-yes-save',none+'>s>s',changed)
                else:assert 'STORING' in str(rows(b))
                path=Path(tmp)/f'{i}-civ.json'
                boot(reopen(path))(icom+'>s')
                boot(reopen(path))('i'+icom+'is')
                for pref,val in [('','01h'),('i','DISABLED')]:
                    assert val in rows(boot(reopen(path))(pref+icom))[3]
            path=Path(tmp)/f'{i}.json'
            boot(reopen(path))(beep+'sd'+leave)
            assert 'BEEP    On' in str(rows(boot(reopen(path))('s')))
            boot(reopen(path))(display+'l')
            n=reopen(path)
            boot(n)(display+'l')
            assert n.cells[0x7fff]==6
            try:EEPROM((i+1)%len(builds),builds[(i+1)%len(builds)],path)
            except ValueError:pass
            else:raise AssertionError('image mismatch accepted')
            n=reopen(path)
            step=boot(n)
            step(display)
            old=n.cells.copy()
            path.write_bytes(b'external modification')
            try:step('l')
            except RuntimeError:pass
            else:raise AssertionError('stale file')
            assert old==n.cells and n.report()['status']=='incomplete'
            print('PASS',i,a['file'],flush=True)
    with (out/'procedures.csv').open('x',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f)
        writer.writerow('build model firmware profile test keys result requests transitions net_bytes changes final_title final_focus'.split())
        writer.writerows(results)
    print(len(results),'procedures')

if __name__=='__main__':verify(sys.argv[1] if len(sys.argv)>1 else 'replay')
