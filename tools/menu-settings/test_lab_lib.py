"""Shared test helpers for the offline SET prototype."""

from engine import canon, stop_key


def options(lib):
    """(page, key) -> possible values, from the library's emulated cycles."""
    out = {}
    for pg, stops in [('MAIN', lib['main']['stops'])] + [(n, p['stops']) for n, p in lib['pages'].items()]:
        for st in stops:
            if st['kind'] == 'cycle':
                out[(pg, stop_key(st['help'], st['label']))] = sorted(
                    {
                        ('on' if v[1:2] not in (' ', ']') else 'off') if v.startswith('[') else canon(v)
                        for v in st['values']
                    }
                )
    return out


def compare(exp, got):
    bad = []
    for pg, vals in exp.items():
        if vals is None:
            continue
        if got.get(pg) is None:
            bad.append(f'{pg} hidden')
            continue
        for k, v in vals.items():
            if got[pg].get(k) != v:
                bad.append(f'{pg}/{k}: want {v} got {got[pg].get(k)}')
    return bad
