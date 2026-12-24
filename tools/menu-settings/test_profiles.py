"""Regression checks for firmware profile preflight and virtual power-byte protection."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from engine import Engine, Conflict
from lab import E, LabDevice

def test():
    with TemporaryDirectory() as tmp:
        for i,series in [(9,None),(10,None),(7,1),(7,2),(4,None)]:
            path=Path(tmp)/f'{i}-{series}.json'
            nv=E.EEPROM(i,E.builds[i],path)
            nv.cells.update({0x8200+k:1+k%49 for k in range(72)})
            nv.save()
            dev=LabDevice(i,path,series=series)
            before=path.read_bytes()
            ram=bytes(dev.cpu.mem_read(0,65536))
            try:
                dev.press(10)
            except RuntimeError as exc:
                assert 'Power table changed' in str(exc) and (i in (9,10) or series==1)
                assert before==path.read_bytes() and ram==bytes(dev.cpu.mem_read(0,65536))
            else:
                assert i==4 or series==2
        lib=json.loads(Path('lib/7.json').read_text())
        original=Engine(LabDevice(7,Path(tmp)/'source.json',series=2),lib)
        dev=LabDevice(7,Path(tmp)/'dest.json',series=3)
        target=Engine(dev,lib)
        for snapshot,restore in [(original.read_cat(), target.restore_cat), (original.read(),target.restore),(original.read_all(),target.restore_all)]:
            assert snapshot['firmware_profile']['series']==2
            count=dev.keys
            try:
                restore(snapshot)
            except Conflict:
                assert dev.keys==count
            else:
                raise AssertionError('mismatch accepted')
        for i in (0, 1, 7, *range(12,20)):
            device=LabDevice(i,Path(tmp)/f'first-{i}.json',series=1)
            eng=Engine(device,json.loads(Path(f'lib/{i}.json').read_text()))
            snap=eng.read_all()
            page='SET ANTENNA ON BANK "A"'
            key='SET 1st ANTENNA ON 4m BAND'
            assert snap['scopes']['A'][page][key]=='NO'
            snap['scopes']['A'][page][key]='1'
            eng.restore_all(snap)
            assert eng.read_all()['scopes']['A'][page][key]=='1'
            snap['scopes']['A'][page][key]='NO'
            eng.restore_all(snap)
    print('PASS profile preflight and power guard')

if __name__=='__main__':
    test()
