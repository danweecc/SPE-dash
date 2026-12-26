"""Compare paired raw dumps described by a local inventory. No device access."""
from hashlib import sha256
from pathlib import Path
import json, sys

REQUIRED = {f"cpu{i}.{part}" for i in (1,2) for part in
            ("program","boot","configuration","identity")} | {"external.eeprom"}


def check(path):
    path=Path(path)
    spec=json.loads(path.read_text(encoding='utf-8-sig'))
    problems=[]
    records={}
    seen=[]
    for k in ["unit","board_revision","memory_map_source","cpu1_part","cpu2_part"]:
        if not spec.get(k):
            problems.append("Missing "+k)
    regions=spec["regions"]
    for name in sorted(REQUIRED - regions.keys()):
        problems.append("Missing "+name)
    for name,entry in regions.items():
        try:
            size=entry["size_bytes"]
            if type(size)!=int or size<1 or not entry.get("address_or_source"):
                raise ValueError("unconfirmed extent or location")
            reads=[]
            for key in ["read1","read2"]:
                fn=(path.parent/entry[key]).resolve()
                if not fn.is_file() or fn.stat().st_size!=size:
                    raise ValueError("missing file or wrong size")
                if any(fn.samefile(other) for other in seen):
                    raise ValueError("reused file")
                seen.append(fn)
                data=fn.read_bytes()
                if not data.strip(b'\xff') or not data.strip(b'\x00'):
                    raise ValueError("uniform erased or zero read requires review")
                reads.append(sha256(data).hexdigest())
            if reads[0]!=reads[1]:
                raise ValueError("copies differ")
            records[name]=dict(size=size,sha256=reads[0],location=entry['address_or_source'])
        except (KeyError,TypeError,ValueError,OSError) as e:
            problems.append(f"{name} - {e}")
    return dict(unit=spec.get("unit"),paired_reads_match=not problems,issues=problems,
                records=records,hardware_restore_verified=False,
                limitation="File checks only. Inventory completeness, read independence and restore capability need separate evidence.")


if __name__=='__main__':
    report=check(sys.argv[1])
    print(json.dumps(report,indent=2))
    sys.exit(0 if report['paired_reads_match'] else 1)
