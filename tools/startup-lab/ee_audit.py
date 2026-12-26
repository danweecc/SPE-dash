"""Local, read-only comparison. Retain full snapshots, including unknown bytes."""
from hashlib import sha256
from pathlib import Path
import json,sys


def audit(before, after):
    if len(before)!=0x40000 or len(after)!=0x40000:
        raise ValueError("Need two full 256 KiB Startup Lab EEPROMs. Legacy dumps cannot establish preservation.")
    ranges={'identity':(0x9c,0x9d),'pot_table_union':(0x805f,0x8080),'small_model_psu':(0x80a3,0x80a6)}
    changed=[i for i,(a,b) in enumerate(zip(before,after)) if a!=b]
    return dict(before_sha256=sha256(before).hexdigest(),after_sha256=sha256(after).hexdigest(),
        changed=len(changed),regions={name:dict(offset=hex(lo),same=before[lo:hi]==after[lo:hi],
        before=before[lo:hi].hex(),after=after[lo:hi].hex()) for name,(lo,hi) in ranges.items()},
        offsets=[hex(i) for i in changed])


def checkpoint(ee, folder, name):
    from datetime import datetime
    if len(ee)!=0x40000:
        raise ValueError('Need full virtual EEPROM')
    folder.mkdir(parents=True, exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    path=folder/(stamp+'-'+Path(name).stem+'.eep')
    with path.open('xb') as f:
        f.write(ee)
    if path.read_bytes()!=ee:
        raise IOError("Virtual EEPROM checkpoint verification failed")
    return path


if __name__=='__main__':
    print(json.dumps(audit(*(Path(x).read_bytes() for x in sys.argv[1:3])),indent=1))
