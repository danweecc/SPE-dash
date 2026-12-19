import sys, json, random, os, tempfile
sys.argv=[sys.argv[0]]+sys.argv[1:]
from lab import LabDevice; from engine import Engine, Abort
import test_lab_lib as T
b, trial = int(sys.argv[1]), int(sys.argv[2])
lib = json.load(open(f'lib/{b}.json')); opts = T.options(lib)
rnd = random.Random(b * 100 + trial)
path = os.path.join(tempfile.mkdtemp(), 'ee.json')
dev = LabDevice(b, path); eng = Engine(dev, lib, log=print)
base = eng.read()['pages']
cands = [(pg, k) for pg, d in base.items() if d for k in d if (pg, k) in opts and len(opts[(pg, k)]) > 1]
ch = {}
for pg, k in rnd.sample(cands, min(len(cands), rnd.randint(1, 6))):
    o = [v for v in opts[(pg, k)] if v != base[pg][k]]
    if o: ch[(pg, k)] = rnd.choice(o)
for k,v in ch.items(): print('CHANGE', k, base[k[0]][k[1]], '->', v)
try: eng.apply(ch)
except Abort as e: print('ABORT', e)
now = eng.read()['pages']
for pg in base:
    if base[pg] and now.get(pg):
        for k in base[pg]:
            if now[pg].get(k) != base[pg][k]: print('DIFF', pg, k, base[pg][k], '->', now[pg].get(k))
    elif base[pg] != now.get(pg): print('PAGE', pg, 'avail' if base[pg] else 'none', '->', 'avail' if now.get(pg) else 'none')
