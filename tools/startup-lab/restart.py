from continuous import run, result
from pathlib import Path
import json, sys

path = sys.argv[1]
m, p = run(path, 100, "idle")
seed = bytes(m.ee)
assert m.changes and seed.count(255) < len(seed)
m, p = run(path, 6000, "menu", seed)
r = result(m, p)
Path("restart.json").write_text(json.dumps(r, indent=2))
print(m.changes, m.screen(), m.sent[-1]["valid"], m.sent[-1]["match"])
assert all(a["valid"] and a.get("match", True) for a in m.sent)
assert "SETUP OPTIONS" in m.screen()[0]
