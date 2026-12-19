"""Re-run Daniel's 66 recorded targets (SPE-prototype-66-trials.csv) with full-grid scoring:
forward change checked after a fresh reload, then restore to the backup checked after another reload.
Nothing is skipped; hidden pages are counted separately as unverifiable."""
import sys, csv, json, os, tempfile
from lab import LabDevice
from engine import Engine, Abort, Conflict, same

def E(b, lib, p): return Engine(LabDevice(b, p), lib, log=lambda *a: None)
def diff(exp, got):
    bad, hidden = [], []
    for pg, vals in exp.items():
        if not vals: continue
        if got.get(pg) is None: hidden.append(pg); continue
        for k, v in vals.items():
            if k not in got[pg] or not same(v, got[pg][k]): bad.append(f'{pg}/{k}: want {v} got {got[pg].get(k)}')
    return bad, hidden

rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')))
builds = [int(x) for x in sys.argv[2:]] or range(11)
out = []
for r in rows:
    b = int(r['build'])
    if b not in builds: continue
    lib = json.load(open(f'lib/{b}.json'))
    p = os.path.join(tempfile.mkdtemp(), 'ee.json')
    base = E(b, lib, p).read()['pages']
    ch = {(pg, k): v for pg, k, v in json.loads(r['targets'])}
    rec = {'build': b, 'trial': int(r['trial'])}
    try:
        E(b, lib, p).apply(ch, base); rec['apply'] = 'ok'
        exp = json.loads(json.dumps(base))
        for (pg, k), v in ch.items(): exp.setdefault(pg, {})[k] = v
        bad, hid = diff(exp, E(b, lib, p).read()['pages'])
        rec['forward'] = bad[:4] or True; rec['forward_hidden'] = hid
    except Conflict as e: rec['apply'] = 'CONFLICT: ' + str(e)[:200]
    except Abort as e: rec['apply'] = 'ABORT: ' + str(e)[:200]
    try:
        res = E(b, lib, p).restore({'pages': base})
        bad, hid = diff(base, E(b, lib, p).read()['pages'])
        rec['restored'] = bad[:4] or True; rec['restore_hidden'] = hid
    except Abort as e: rec['restored'] = 'ABORT: ' + str(e)[:200]
    out.append(rec); print(json.dumps(rec), flush=True)
