"""Random change/restore tests against the lab on every build, with a persistent virtual EEPROM."""
import json, random, sys, os, tempfile
from lab import LabDevice
from engine import Engine, Abort, Conflict, value_of, stop_key, canon
def pages(s): return {k: v for k, v in s['pages'].items()}
def options(lib):
    """(page, key) -> possible values, from the library's emulated cycles."""
    out = {}
    for pg, stops in [('MAIN', lib['main']['stops'])] + [(n, p['stops']) for n, p in lib['pages'].items()]:
        for st in stops:
            if st['kind'] == 'cycle':
                out[(pg, stop_key(st['help'], st['label']))] = sorted({('on' if v[1:2] not in (' ', ']') else 'off') if v.startswith('[') else canon(v) for v in st['values']})
    return out
def compare(exp, got):
    bad = []
    for pg, vals in exp.items():
        if vals is None or got.get(pg) is None: continue
        if 'SET ANTENNA' in pg: continue   # the lab does not reload the antenna table at boot
        for k, v in vals.items():
            if got[pg].get(k) != v: bad.append(f'{pg}/{k}: want {v} got {got[pg].get(k)}')
    return bad
