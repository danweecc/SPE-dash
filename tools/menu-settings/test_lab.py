"""Random change/restore tests against the lab on every build, with a persistent virtual EEPROM."""
import json, random, sys, os, tempfile
from lab import LabDevice
from engine import Engine, Abort, Conflict, value_of, stop_key, canon, num, same, BAND
def pages(s): return {k: v for k, v in s['pages'].items()}
def options(lib):
    """(page, key) -> possible values, from the library's emulated cycles."""
    out = {}
    for pg, stops in [('MAIN', lib['main']['stops'])] + [(n, p['stops']) for n, p in lib['pages'].items()]:
        for st in stops:
            if st['kind'] == 'cycle':
                out[(pg, stop_key(st['help'], st['label']))] = sorted({('on' if v[1:2] not in (' ', ']') else 'off') if v.startswith('[') else canon(v) for v in st['values']})
                if BAND.search(out_key := stop_key(st['help'], st['label'])):
                    nums = sorted({num(canon(v)) for v in st['values']})
                    out[(pg, out_key)] = nums + [n + 'b' for n in nums if n != 'NO']
    return out
def compare(exp, got):
    bad = []
    for pg, vals in exp.items():
        if vals is None or got.get(pg) is None: continue
        for k, v in vals.items():
            if got[pg].get(k) is None or not same(v, got[pg].get(k)): bad.append(f'{pg}/{k}: want {v} got {got[pg].get(k)}')
    return bad
results = []; sides = []
for b in [int(x) for x in sys.argv[1:]] or range(11):
    lib = json.load(open(f'lib/{b}.json')); opts = options(lib)
    for trial in range(6):
        rnd = random.Random(b * 100 + trial)
        path = os.path.join(tempfile.mkdtemp(), 'ee.json')
        dev = LabDevice(b, path); eng = Engine(dev, lib, log=lambda *a: None)
        base = pages(eng.read()); k0 = dev.keys
        cands = [(pg, k) for pg, d in base.items() if d for k in d if (pg, k) in opts and len(opts[(pg, k)]) > 1]
        ch = {}
        for pg, k in rnd.sample(cands, min(len(cands), rnd.randint(1, 6))):
            o = [v for v in opts[(pg, k)] if v != base[pg][k]]
            if o: ch[(pg, k)] = rnd.choice(o)
        exp = json.loads(json.dumps(base))
        for (pg, k), v in ch.items(): exp[pg][k] = v
        try: eng.apply(ch, base)
        except Conflict as e:
            # an impossible combination: the amp must hold, for every key, either its old or its new value
            now = pages(Engine(LabDevice(b, path), lib).read())
            odd = [f'{pg}/{k}: {now[pg][k]}' for pg in base if base[pg] and now.get(pg) for k in base[pg]
                   if now[pg].get(k) not in (base[pg][k], ch.get((pg, k), base[pg][k]))]
            Engine(LabDevice(b, path), lib, log=lambda *a: None).restore({'pages': base})
            results.append((b, trial, 'CONFLICT' if not odd else 'MISMATCH', {'why': str(e)[:150], 'odd': odd[:3], 'restored': True})); continue
        except Abort as e: results.append((b, trial, 'ABORT', str(e)[:150], ch)); continue
        keys = dev.keys - k0
        d1 = compare(exp, pages(eng.read()))
        d2 = compare(exp, pages(Engine(LabDevice(b, path), lib).read()))
        now = pages(Engine(LabDevice(b, path), lib).read())
        side = [f'{pg}/{k}: {base[pg][k]} -> {now[pg][k]}' for pg in base if base[pg] and now.get(pg) for k in base[pg]
                if k in now[pg] and now[pg][k] != base[pg][k] and (pg, k) not in ch]
        if side: sides.append((b, trial, side[:4]))
        try:
            Engine(LabDevice(b, path), lib, log=lambda *a: None).restore({'pages': base})
            restored = compare(base, pages(Engine(LabDevice(b, path), lib).read())) or True
        except Abort as e: restored = 'ABORT ' + str(e)[:100]
        results.append((b, trial, 'ok' if not d1 and not d2 else 'MISMATCH', {'changes': len(ch), 'keys': keys, 'after': d1[:3], 'reboot': d2[:3], 'restored': restored}))
for r in results:
    if r[2] not in ('ok',) or r[3]['restored'] is not True: print(*r)
for s in sides: print('side effect', *s)
print('summary:', {s: sum(1 for r in results if r[2] == s) for s in ('ok', 'CONFLICT', 'MISMATCH', 'ABORT')}, 'restored:', sum(1 for r in results if r[2] == 'ok' and r[3]['restored'] is True), 'of', len(results))
