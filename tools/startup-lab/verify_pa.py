"""Offline regression checks. Uses saved observations and synthetic files."""
import csv,json,tempfile
from pathlib import Path
from recovery_check import check, REQUIRED


def read(name):
    return json.loads(Path(name+'.json').read_text())


def test():
    rows=list(csv.DictReader(open('pa-builds.csv')))
    assert len(rows)==len(set(x['file'] for x in rows))==25
    for row in rows:
        dual=not row['file'].endswith('pk1')
        assert bool(row['P0_stores']) and bool(row['P1_stores'])==dual
        assert set(row['live_stores'].split())<=set((row['P0_stores']+' '+row['P1_stores']).split())
        assert int(row['PSU_labels'])==3*dual
        assert row['SEL']==('0 0 0' if dual else '1 0 1')
    for r in read('pa-preserve'):
        assert all(v['same'] for v in r['audit']['regions'].values())
        assert r['banks']==list(range(20,28))
    for trial in read('pa-adc'):
        if trial['override']:
            codes=[s['pots'][1] for s in trial['samples'] if s['tag']=='tx']
            assert codes==([None]*3 if trial['name'].endswith('pk1') else [91,154,219])
    for group in ['pa-sensors','pa-sequence']:
        assert len({t['name'] for t in read(group)})==4
    assert not check("recovery-template.json")["paired_reads_match"]
    with tempfile.TemporaryDirectory() as folder:
        spec=read('recovery-template')
        for key in spec.keys()-{'regions'}:
            spec[key]='synthetic'
        path=Path(folder)/'inventory.json'
        for name in REQUIRED:
            data=name.encode()
            item=spec['regions'][name]
            item.update(size_bytes=len(data),address_or_source='synthetic')
            for k in ['read1','read2']:
                (path.parent/item[k]).write_bytes(data)
        path.write_text(json.dumps(spec))
        assert check(path)['paired_reads_match'] and not check(path)['hardware_restore_verified']
        (path.parent/item['read2']).write_bytes(b'x'*len(data))
        assert not check(path)['paired_reads_match']
    print("PASS 25 profiles, ADC and sequence coverage, retained calibration, paired dump checks")


if __name__=='__main__':
    test()
