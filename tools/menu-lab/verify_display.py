from emulator import *
from eeprom import diff
import csv,sys

def test(i):
    def machine():
        nv=EEPROM(i,builds[i])
        k=new(i,eeprom=nv)[1]
        k('ccc')
        nv.mark()
        return nv,k
    for key in '-+ao':
        n,k=machine()
        assert len(k(key))==371
    n,k=machine()
    k('x')
    ref=n.cells.copy()
    n,k=machine()
    k('s'+'>'*(4 if i in (9,11,24,26,27) else 5)+'sd')
    assert not n.report()['byte_requests']
    assert 'SHUTDOWN' in str(rows(k('x')))
    assert 'BEEP    On' in str(rows(new(i,eeprom=n)[1]('s')))
    print(i,builds[i]['file'],flush=True)
    pages=json.loads((base/f'graph{i}.json').read_text())
    for title,page in pages.items():
        path=page['frames'][0][0]
        if path.startswith(('B','i')) or title in ('STORING DATA','STANDBY') or 'INPUT 2' in title:continue
        edits=['']
        if title.startswith('SETUP'):
            edits+=['>'*j+'s' for j in ([4,5] if i in (9,11,24,26,27) else [5,6,7] if i in (4,5,10) else [5,6])]
        elif title.startswith(('OTHER','STORAGE')):edits+=['s' if i in (4,5,10,26,27) else '>s']
        elif title.endswith(' PORT') or title.startswith(('SET CAT','SET CIV','SET YAESU','SET TEN')):edits+=['>']
        elif title.startswith(('CAT MODE','CAT CABLE','Confirm NONE')):edits+=['>s']
        elif title.startswith('TEMPERATURE'):edits+=['s','>s']
        elif title.startswith('POWER-SUPPLY'):edits+=['s','<s']
        elif title.startswith(('SET ANTENNA','TUNABLE ANTENNAS','RX-')):edits+=['s']
        elif title.startswith(('DISPLAY SETTINGS','MANUAL TUNE')):edits+=['l']
        for edit in edits:
            n,k=machine()
            b=k(path)
            entry=n.report()['byte_requests']
            n.mark()
            if edit:
                before=k(edit[:-1]) if len(edit)>1 else b
                after=k(edit[-1])
            else:before=after=b
            display=k('d')
            home='Standby' in str(rows(display))
            count=n.report()['byte_requests']
            changed=before[9:329]!=after[9:329]
            label=focus(before) or title
            match='â€”'
            off='â€”'
            delta='â€”'
            if home:
                shutdown=k('x')
                assert 'SHUTDOWN' in str(rows(shutdown))
                off=len(n.history[-1]['writes'])
                delta=' '.join(diff(ref,n.cells)) or 'none'
                n,k=machine()
                reopened=k(path+edit+'d'+path)
                match='same' if reopened[9:369]==b[9:369] else 'different'
            result=('stayed or nested' if not home else 'write before return' if count else
                    'OFF differs' if delta!='none' else 'reopen differs' if match!='same' else
                    'returned' if not edit else 'preview cleared' if changed else 'cursor only or unverified')
            yield [i,builds[i]['file'],title,path,edit or 'â€”',label,entry,count,
                   'standby' if home else desc(display),match,off,delta,result]

def batch(i):
    return list(test(i))

if __name__=='__main__':
    with open(sys.argv[1],'x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow('build firmware page path edit focus entry_writes edit_and_display_writes destination reopen OFF_requests OFF_delta_addresses result'.split())
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(4) as pool:
            for cases in pool.map(batch, range(len(builds))):
                w.writerows(cases)
