"""Targeted lab checks per build: an occupied swap [2,1] -> [1,2] and a bypass-only change 1 -> 1b,
each verified after a fresh reload from the saved virtual EEPROM."""
import sys, json, os, tempfile
from lab import LabDevice
from engine import Engine, Abort, same, BAND

def eng(b, lib, path): return Engine(LabDevice(b, path), lib, log=lambda *a: None)

def run(b):
    lib = json.load(open(f'lib/{b}.json')); out = {}
    path = os.path.join(tempfile.mkdtemp(), 'ee.json')
    snap = eng(b, lib, path).read()['pages']
    grid = next(n for n, v in snap.items() if v and any(BAND.search(k) for k in v))
    tun = next((n for n, v in snap.items() if v and 'TUNABLE' in n), None)
    keys = [k for k in snap[grid] if BAND.search(k)]
    band = BAND.search(keys[0]).group(2); slots = [k for k in keys if BAND.search(k).group(2) == band]
    k1, k2 = slots[0], slots[1]
    # make ANT1 and ANT2 plain (not tunable) so bypass is possible and suffixes are simple
    pre = {}
    if tun:
        for k in snap[tun]:
            if k.endswith('1 AS TUNABLE TYPE') or k.endswith('2 AS TUNABLE TYPE'): pre[(tun, k)] = 'No'
    pre[(grid, k1)] = '2'; pre[(grid, k2)] = '1'
    try:
        eng(b, lib, path).apply(pre)
        e = eng(b, lib, path); before = e.read()['pages']
        e.apply({(grid, k1): '1', (grid, k2): '2'}, before)
        got = eng(b, lib, path).read()['pages'][grid]
        out['swap'] = 'ok' if same('1', got[k1]) and same('2', got[k2]) else f'got {got[k1]},{got[k2]}'
    except Abort as x: out['swap'] = 'ABORT ' + str(x)[:120]
    try:
        e = eng(b, lib, path); before = e.read()['pages']
        e.apply({(grid, k1): '1b'}, before)
        got = eng(b, lib, path).read()['pages'][grid]
        out['bypass'] = 'ok' if same('1b', got[k1]) else f'got {got[k1]}'
        e = eng(b, lib, path); before = e.read()['pages']
        e.apply({(grid, k1): '1'}, before)
        got = eng(b, lib, path).read()['pages'][grid]
        out['bypass_off'] = 'ok' if same('1', got[k1]) else f'got {got[k1]}'
    except Abort as x: out['bypass'] = 'ABORT ' + str(x)[:120]
    print(b, json.dumps(out))

for b in [int(x) for x in sys.argv[1:]] or range(11): run(b)
