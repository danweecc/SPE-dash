"""Exercise the two behavioral profiles, including raw STATUS field layouts."""
from one_k import Model,keys
from one_grid import render
from status_1k import decode,inspect
from pathlib import Path
import json,sys,tempfile

def verify(rev,out):
    m=Model(rev)
    samples=[]
    def run(path):
        for key in path:
            if key=='r':b=m.press(key)
            else:
                code=keys[key]
                b=m.exchange(bytes([85,85,85,2,16,code,16+code]))
                assert m.events[-1]['accepted'],(path,key,m.page)
            assert m.exchange(bytes.fromhex('555555018181'))==b
            assert len(render(m))==369
            item=decode(b)
            assert item['revision']==rev
            if 'highlight' in item:assert item['highlight']==m.label()
            samples.append(dict(key=key,page=m.page,hex=b.hex(),series=rev))
        return b
    def expect_bad(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('Bad input accepted')
    assert run('c')[7:13]==bytes([1,0,3,2,0,3])
    run('ccs')
    run('>'*len(m.frames('SET')))
    assert m.label()=='ANTENNA'
    run('s')
    assert m.packet()[6]==(8 if rev==1 else 7)
    if rev==1:
        assert run('s')[9]==16
    else:
        assert run('>s')[8]==0xa0
        run('<')
    assert run('<s')[6]==(6 if rev==1 else 5)
    run('ri'+'ss')
    assert m.antennas[0]==([0] if rev==1 else [0,1])
    run('rs>s'+'s'+'s'+'<s')
    assert m.saved['CAT1']==[1,0,2]
    assert run('ric')[7:13]==bytes([1,0,2,2,0,3])
    run('ccs>s>s>s<s')
    assert m.saved['CAT2']==[3,1,2]
    run('r'+'s>>>>>s')
    assert 'BEEP' in m.report()['pending']
    old=m.packet()
    for ch in 'dx':
        assert m.press(ch)==old and not m.events[-1]['accepted']
    run('>'*(1 if rev==1 else 3)+'s')
    assert m.saved['BEEP']==0
    run('rs>>>s>s')
    assert m.saved['BACKLIGHT']==181
    run('rs>>sLCs')
    assert m.tune==[0,0]
    run('s>>sLCt')
    assert m.tune==[1,1]
    run('r+-oom')
    if rev==2:
        run('as>>>>>>s>s>s')
        assert m.saved['START']==1 and m.saved['TEMP.']==0
        assert run('r')[4]==161
        run('o')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'test.json'
        m.export(path)
        replica=Model(rev)
        replica.load(path)
        assert replica.saved==m.saved
        expect_bad(lambda:Model(3-rev).load(path))
    expect_bad(lambda:decode(bytes(35)))
    expect_bad(lambda:m.exchange(bytes.fromhex('55555502102c00')))
    for inp in ('','i'):
        for index in range(6 if rev==1 else 8):
            run('r'+('o' if m.saved.get('START') else '')+inp+'s>s')
            run('>'*((index-m.pos)%len(m.frames('CAT')))+'s')
            if m.page in ('ICOM','YAESU','TEN-TEC'):
                run('>'*len(m.frames(m.page))+'s')
            if m.page=='Rate':run('>>>>s')
            assert m.page=='Stored' and m.cat[0]==index
    if rev==1:
        for order in (0,1):
            data=bytearray(m.packet())
            data[6:8]=bytes([5,order])
            for j in range(10):data[j+8]=(16*j+2 if order else 32+j)
            data[34]=sum(data[4:34])%256
            assert decode(data)['reported']['band_report_input2'][-1]==[6,'ANT3']
    if out:
        (out/f'rev{rev}.json').write_text(json.dumps(samples,indent=2))
        trace=b''.join(bytes.fromhex(r['hex']) for r in samples)
        (out/f'rev{rev}.bin').write_bytes(trace)
    print('PASS revision',rev,len(samples),'frames')

if __name__=='__main__':
    out=Path(sys.argv[1]) if len(sys.argv)>1 else None
    if out:out.mkdir()
    for rev in (1,2):verify(rev,out)
