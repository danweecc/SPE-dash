"""Before/after audits during virtual April to June restart."""
import sys, json
from pathlib import Path
from flash import Pair, parse, halves
from lab import Rig
from ee_audit import audit


def run(old, new):
    pair=Pair()
    r=Rig(pair.install(Path(old).read_bytes()))
    r.advance(1950)
    print(r.m.screen()[4],len(r.m.changes),r.m.ee[0x80a3:0x80a6],flush=True)
    seed=bytearray(r.m.ee)
    for bank in range(8):
        seed[bank*32768+0x7ffc]=20+bank
    seed[0x805f:0x8080]=bytes(range(64,97))
    seed[0x80a3:0x80a6]=bytes([91,154,219])
    r=Rig(pair.install(Path(new).read_bytes()),seed)
    reads=set()
    class Audit(bytearray):
        def __getitem__(self,k):
            if type(k)==int:
                reads.add(k)
            return super().__getitem__(k)
    r.m.ee=Audit(r.m.ee)
    r.advance(1950)
    r.press(13)
    r.advance(2500)
    def report(tag):
        result=dict(stage=tag,audit=audit(seed, r.m.ee),lcd=r.m.screen(),pots=list(r.m.pots),psu=list(r.m.ee[0x80a3:0x80a6]),
            banks=[r.m.ee[i*32768+0x7ffc] for i in range(8)],
            cal_access=[hex(i) for i in sorted(reads) if 0x8050<=i<=0x80af],
            diff=[hex(i) for i,(a,b) in enumerate(zip(seed,r.m.ee)) if a!=b],
            changes=[x for x in r.m.changes if 0x8050<=int(x[1],16)<=0x80af])
        print(tag,result['pots'],result['psu'],len(result['diff']),result['changes'][:4],flush=True)
        return result
    result=[report('operate')]
    r.p.port[6]=32768
    r.advance(2650)
    r.press(10)
    r.advance(7200)
    result.append(report('after OFF'))
    for row in result:
        assert all(x['same'] for x in row['audit']['regions'].values())
        assert row['banks']==list(range(20,28))
    assert 'STORING DATA' in ''.join(result[-1]['lcd'])
    Path('pa-preserve.json').write_text(json.dumps(result,indent=1))


if __name__=='__main__':
    run(*sys.argv[1:3])
