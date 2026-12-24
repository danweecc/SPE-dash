"""Build a menu library for one firmware build by probing the lab emulator (offline only).
Usage: python buildlib.py BUILD [BUILD...]  -> lib/<build>.json"""
import sys, json, os
from lab import LabDevice, E
from screen import rows, focus, title
S, R, L, D = 0x11, 0x10, 0x0f, 0x0c
SKIP_MAIN = ('MANUAL TUNE', 'DISPLAY', 'ALARMS LOG', 'CAT', 'EXIT')

def dev_at(build, path):
    d = LabDevice(build)
    for k in path: d.press(k)
    return d

def ring(build, path):
    d = dev_at(build, path); f0 = focus(d.screen()); out = [f0 + (rows(d.screen())[6].strip(),)]
    for _ in range(60):
        fr = d.press(R); f = focus(fr)
        if f is None or f[0] == 'multi': raise RuntimeError('no single focus on ' + title(d.screen()))
        if f[:2] == f0[:2]: return out
        out.append(f + (rows(fr)[6].strip(),))
    raise RuntimeError('ring did not close')

def region_of(rows0, rows_list, r, c, limit=40):
    cols = set()
    for rr in rows_list:
        cols |= {j for j in range(40) if rr[r][j] != rows0[r][j]}
    if not cols: return None
    c0, c1 = min(cols), max(cols) + 1
    # extend to whole words on the right (labels may be longer on real amps)
    while c1 < limit and (rows0[r][c1] != ' ' or (c1 + 1 < 40 and rows0[r][c1 + 1] != ' ' and rows0[r][c1-1] != ' ')): c1 += 1
    while c0 > 0 and rows0[r][c0 - 1] != ' ': c0 -= 1
    return [r, c0, c1]

def probe_stop(build, path, k, stops):
    base = path + [R] * k
    d = dev_at(build, base); f0 = d.screen(); r0 = rows(f0); t0 = title(f0)
    w0 = len(d.writes())
    f1 = d.press(S)
    if title(f1) != t0:
        return {'kind': 'open', 'to': title(f1)}
    if d.nv.report()['byte_requests'] > 0:
        return {'kind': 'commit'}
    r1 = rows(f1)
    changed = [(i, j) for i in range(1, 6) for j in range(40) if r1[i][j] != r0[i][j]]
    if not changed: return {'kind': 'none'}
    me = stops[k]
    others = [s for s in range(len(stops)) if s != k and any(i == stops[s][0] and stops[s][1] <= j < stops[s][1] + max(1, len(stops[s][2])) for i, j in changed)]
    if others: return {'kind': 'radio', 'group': sorted(others + [k])}
    seq = [r1]
    for _ in range(14):
        rr = rows(d.press(S))
        if rr[me[0]] == r0[me[0]]: break
        seq.append(rr)
    else:
        return {'kind': 'unknown'}
    nxt = min([s[1] for s in stops if s[0] == me[0] and s[1] > me[1]] + [40])
    reg = region_of(r0, seq, me[0], me[1], nxt)
    vals = [r0[reg[0]][reg[1]:reg[2]].strip()] + [x[reg[0]][reg[1]:reg[2]].strip() for x in seq]
    return {'kind': 'cycle', 'region': reg, 'values': vals}

def scratch_or_live(build, path, k):
    d = dev_at(build, path + [R] * k + [S, D] + path)
    a = rows(dev_at(build, path).screen()); b = rows(d.screen())
    return 'live' if a[1:6] != b[1:6] else 'scratch'

def build_lib(build):
    b = E.builds[build]
    stem = b['file'].rsplit('.', 1)[0]
    reported = b.get('reported', '14_10_15_A' if stem == '14_10_15_A_15s' else stem)
    lib = {'build': build, 'model': b['model'], 'firmware': reported, 'pages': {}}
    main_stops = ring(build, [S])
    lib['main'] = {'stops': []}
    for k, (r, c, lab, hlp) in enumerate(main_stops):
        st = {'pos': [r, c], 'label': lab, 'help': hlp}
        name = ' '.join(lab.split())
        if any(name.startswith(x) for x in SKIP_MAIN) and not name.startswith('DISPLAY ') or name in SKIP_MAIN:
            st['kind'] = 'skip' if not name.startswith('EXIT') else 'commit'
        else:
            st.update(probe_stop(build, [S], k, main_stops))
            if st['kind'] == 'cycle': st['mode'] = scratch_or_live(build, [S], k)
        lib['main']['stops'].append(st)
    for k, st in enumerate(lib['main']['stops']):
        if st['kind'] != 'open': continue
        path = [S] + [R] * k + [S]
        ps = ring(build, path)
        page = {'from': k, 'stops': []}
        for j, (r, c, lab, hlp) in enumerate(ps):
            s2 = {'pos': [r, c], 'label': lab, 'help': hlp}
            s2.update(probe_stop(build, path, j, ps))
            if s2['kind'] == 'cycle': s2['mode'] = scratch_or_live(build, path, j)
            if s2['kind'] == 'commit' and 'SAVE' in lab: page['save'] = j
            page['stops'].append(s2)
        modes = {x.get('mode') for x in page['stops'] if x['kind'] == 'cycle'}
        page['mode'] = 'live' if 'live' in modes else 'scratch'
        lib['pages'][st['to']] = page
    return lib

if __name__ == '__main__':
    os.makedirs('lib', exist_ok=True)
    for a in sys.argv[1:]:
        lib = build_lib(int(a))
        json.dump(lib, open(f'lib/{a}.json', 'w'), indent=1, ensure_ascii=False)
        print(a, lib['model'], lib['firmware'], 'pages:', {t: (len(p['stops']), p['mode']) for t, p in lib['pages'].items()})
