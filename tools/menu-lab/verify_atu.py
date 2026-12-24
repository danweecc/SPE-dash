"""Replay optimized MANUAL TUNE restores on recognized local firmware."""
import argparse
import json
import random
import tempfile
from pathlib import Path
from emulator import available, builds, EEPROM
from atu import PROFILES, Lab, address, decode, encode, raw, plan


def check(i,folder,full):
    path = folder/f'{i}.json'
    nv = EEPROM(i,builds[i],path)
    t = Lab(nv)
    assert len(set(map(address,t.slots)))==1848
    for s,(_,_,lo,hi) in t.ranges.items():
        for hz in (lo,hi):
            assert t.lookup(hz)==s
            t.select((0,1,s),hz)
    for tx,ratio in [(False,0),(True,9999),(True,0)]:
        t.select((1,6,275))
        t.adjust(6)
        saved = t.save(tx,ratio)
        assert bool(saved['writes'])==(tx and (ratio==0 or t.ratio is None))
    assert nv.cells.get(0x1d039) is None
    nv.cells[0x20000] = 99
    slots = t.slots if full else t.slots[::89]+[t.slots[-1]]
    rng = random.Random(900+i)
    def random_record():
        return rng.randrange(128),rng.randrange(1024),rng.randrange(2)
    def seed():
        for slot in slots:
            for k,v in enumerate(encode(random_record()),address(slot)):
                if v:
                    nv.cells[k] = v
                else:
                    nv.cells.pop(k,None)
    seed()
    goal = nv.cells.copy()
    backup = folder/f'{i}-atu.json'
    t.export(backup)
    targets = t.load(backup)
    bad = folder/'bad.json'
    for records in ([],[[0,1,0,0,0,0]]*2,[[0,1,0,0,1024,0]],[[0,0,0,0,0,0]]):
        bad.write_text(json.dumps(dict(format='SPE-ATU-1',profile=nv.meta,records=records)))
        try:
            t.load(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted invalid records')
    seed()
    nv.save()
    before = nv.cells.copy()
    t = Lab(nv)
    changes = list(t.simulate(targets))
    assert nv.cells==before and EEPROM(i,builds[i],path).cells==before
    assert sum(len(e['writes']) for e in changes)==3*sum(
        raw(before,s)!=raw(goal,s) for s in slots)
    t.publish(changes)
    reloaded = EEPROM(i,builds[i],path)
    assert reloaded.cells==goal
    fresh = Lab(reloaded)
    assert not list(fresh.simulate(targets))
    for slot in slots:
        fresh.select(slot)
        assert fresh.working()==decode(raw(goal,slot))
    print(i,builds[i]['file'],len(changes),'restored',sum(len(e['keys']) for e in changes),
          'adjustments, exact EEPROM match, repeat skipped',flush=True)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full',action='store_true')
    args = parser.parse_args()
    assert plan((0,100,0),(0,149,0))==[25,7] or plan((0,100,0),(0,149,0))==[7,25]
    profiles = [i for i in range(len(PROFILES)) if available(i)]
    if not profiles:
        raise SystemExit('No recognized firmware')
    with tempfile.TemporaryDirectory() as tmp:
        for i in profiles:
            check(i,Path(tmp),args.full)
    print('Passed',len(profiles),'profiles')
