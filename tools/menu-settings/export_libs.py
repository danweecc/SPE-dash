"""Copy the per-firmware menu libraries into core/menu-libs/ for the Rust engine, adding each
build's CAT choices (interfaces, models, rates, mode/cable option, CI-V range) so the amp side
needs no Menu Lab files. Run from tools/menu-settings with SPE_LAB set (only the lab's graph
files are read, no firmware)."""
import json
from pathlib import Path

import lab

out = Path(__file__).resolve().parents[2] / 'core' / 'menu-libs'
out.mkdir(exist_ok=True)
index = []
for f in sorted(Path('lib').glob('*.json'), key=lambda p: int(p.stem)):
    lib = json.loads(f.read_text(encoding='utf8'))
    lib['cat'] = lab.profile(lib['build'])
    name = f"{lib['build']}.json"
    (out / name).write_text(json.dumps(lib, indent=1) + '\n', encoding='utf8', newline='\n')
    index.append({'build': lib['build'], 'model': lib['model'], 'firmware': lib['firmware'], 'file': name})
# Hand-verified from full Startup Lab LCD traces, outside Menu Lab's export set.
if not any(r["build"] == 44 for r in index):
    early = json.loads((out / "44.json").read_text(encoding="utf8"))
    index.append({k: early[k] for k in ("build", "model", "firmware")} | {"file": "44.json"})
(out / 'index.json').write_text(json.dumps(index, indent=1) + '\n', encoding='utf8', newline='\n')
print(len(index), 'libraries written to', out)
