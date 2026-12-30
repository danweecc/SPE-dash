"""Build a versioned kit from an explicit inventory. Firmware is local-only."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
FILES = """
VERSION CHANGELOG.md README.md requirements.txt package_lab.py
hardware.py verify_identity.py verify_transition.py identity.csv verify_limits.py verify_memory.py FIRMWARE.md memory.csv limits.csv frequency-changes.csv
atu.py atu_panel.py atu-bands.csv verify_atu.py test_atu_panel.py ATU.md
panel.py emulator.py eeprom.py builds.json graph.py render_atlas.py MENU-PROFILES.md spe-font.bin legacy.json
one_grid.py one_k.py status_1k.py verify_1k.py test_selector.py
verify_display.py verify_eeprom.py verify_events.py verify_graph.py
SPE-1K-behavior.md SPE-DISPLAY-tests.csv SPE-EEPROM.html SPE-EEPROM.md
SPE-firmware-index.csv SPE-menu-atlas.html SPE-menu-reference.md
procedures.csv evidence.zip
""".split()
FILES += [f'graph{i}.json' for i in range(len(json.loads((ROOT/'builds.json').read_text())))]
FILES += [f'samples1k/rev{i}.{ext}' for i in (1,2) for ext in ('bin','json')]

def build(dest, private=None):
    version = (ROOT/'VERSION').read_text().strip()
    log = (ROOT/'CHANGELOG.md').read_text(encoding='utf8')
    if not re.fullmatch(r'\d+\.\d+\.\d+', version) or f'\n## {version} (' not in log:
        raise ValueError('Set VERSION and add a matching dated changelog heading')
    dest.mkdir(parents=True, exist_ok=True)
    suffix = 'local' if private else 'tools'
    output = dest/f'SPE-menu-lab-v{version}-{suffix}.zip'
    checksum = output.with_suffix('.zip.sha256')
    if output.exists() or checksum.exists():
        raise FileExistsError(f'Preserving existing release {output.name}')
    entries = {name:(ROOT/name).read_bytes() for name in FILES}
    if private:
        with ZipFile(private) as z:
            builds = json.loads(entries['builds.json'])
            expected = [a['path'] for a in builds] + ['README.md','SPE-firmware-index.csv']
            if sorted(z.namelist()) != sorted(expected):
                raise ValueError('Unexpected firmware inventory')
            for a in builds:
                if hashlib.sha256(z.read(a['path'])).hexdigest()!=a['sha256']:
                    raise ValueError(a['file'])
        entries['SPE-firmware-reference.zip'] = private.read_bytes()
    with ZipFile(output,'x',ZIP_DEFLATED) as z:
        for name, data in entries.items():
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item,data,compress_type=ZIP_DEFLATED)
    with ZipFile(output) as z:
        if z.testzip():raise ValueError('Damaged ZIP')
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    with checksum.open('x',encoding='ascii') as f:
        f.write(f'{digest}  {output.name}\n')
    print(output, digest)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--local-firmware',type=Path,help='Private kit only. Never publish this ZIP.')
    args=parser.parse_args()
    build(args.destination,args.local_firmware)
