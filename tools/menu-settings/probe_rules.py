"""Probe one build in the lab for setting dependencies and store them in lib/<b>.json under 'rules'.
Offline only (uses the emulator; nothing is saved: live edits are left in RAM and the device is discarded).
- modes: CONFIG checkboxes that replace each other (turning one on clears the others)
- hides: for each checkbox, the pages that cannot be opened while it is on
- single: pages where only one stop may hold a given value (e.g. one RX-only antenna)"""
import sys, json, os, tempfile
from lab import LabDevice
from engine import Engine, Unavailable, Abort, D, stop_key

def fresh(b, lib):
    d = LabDevice(b, os.path.join(tempfile.mkdtemp(), 'ee.json'))
    return Engine(d, lib, log=lambda *a: None)

def main(b):
    path = f'lib/{b}.json'; lib = json.load(open(path))
    rules = {'modes': [], 'hides': {}, 'single': []}
    e = fresh(b, lib); snap = e.read()['pages']
    cfg = next((n for n, p in lib['pages'].items() if p['mode'] == 'live' and snap.get(n) and
                all(v in ('on', 'off') for v in snap[n].values())), None)
    if cfg:
        opts = list(snap[cfg])
        for o in opts:
            e = fresh(b, lib); e.open_page(cfg); ring = e.walk()
            e.set_value(cfg, ring, o, 'on')
            _, vals = e.read_page(cfg)
            cleared = [k for k in opts if k != o and snap[cfg][k] == 'on' and vals[k] == 'off']
            others_on_before = [k for k in opts if k != o]
            # test exclusivity properly: turn another option on afterwards and see if o clears
            if others_on_before:
                e.set_value(cfg, ring, others_on_before[0], 'on'); _, v2 = e.read_page(cfg)
                if v2[o] == 'off': rules['modes'] = sorted(set(rules['modes']) | {o, others_on_before[0]})
                e.set_value(cfg, ring, others_on_before[0], 'off'); e.set_value(cfg, ring, o, 'on')
            e.key(D)
            hidden = []
            for n in lib['pages']:
                if n == cfg or snap.get(n) is None: continue
                try: e.open_page(n); e.key(D)
                except Unavailable: hidden.append(n); e.go_home()
            rules['hides'][o] = hidden
        rules['config_page'] = cfg
    for n, vals in snap.items():
        if not vals or n == cfg or lib['pages'].get(n, {}).get('mode') != 'scratch' or 'SET ANTENNA' in n: continue
        if len(vals) < 2: continue
        opt = [st for st in lib['pages'][n]['stops'] if st['kind'] == 'cycle']
        cands = sorted({v for st in opt for v in st.get('values', [])})
        for val in cands:
            keys = [stop_key(st['help'], st['label']) for st in opt if val in st.get('values', [])]
            keys = [k for k in keys if k in vals]
            if len(keys) < 2: continue
            e = fresh(b, lib)
            try:
                e.open_page(n); ring = e.walk()
                e.set_value(n, ring, keys[0], val); e.set_value(n, ring, keys[1], val)
                _, v = e.read_page(n)
                if v[keys[0]] != v[keys[1]]: rules['single'].append({'page': n, 'value': v[keys[1]]})
            except Abort: pass
    lib['rules'] = rules; json.dump(lib, open(path, 'w'), indent=1)
    print(b, json.dumps(rules))

if __name__ == '__main__':
    for b in [int(x) for x in sys.argv[1:]]: main(b)
