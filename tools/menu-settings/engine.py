"""Read and change amp settings by driving the menus, checking the screen after every key.

Nothing about a page is assumed from a table: on every visit the engine walks the page's cursor ring
with the arrows (which never change a value) and identifies each stop by its help line. The library
only says what kind each stop is (value / opens a page / saves) and whether a page is scratch or live.
Works on any device with press(code)->frame, screen(), after_store() (see lab.py)."""
import re
from screen import rows, rows_g, focus, title
S, R, L, D, CAT = 0x11, 0x10, 0x0f, 0x0c, 0x0e

def canon(v):
    """Normalise display spacing and 'N'/'NO'. Antenna suffixes are kept: 1t (tunable), 1b (ATU
    bypass), 1r (receive) carry settings of their own, so '1b' and '1' are different values."""
    v = ' '.join(v.split())
    return 'NO' if v in ('N', 'NO') else v

ANT = re.compile(r'(\d)([a-z]*)')
def num(v):
    """Antenna number without its suffix ('1b' -> '1'); other values unchanged."""
    m = ANT.fullmatch(v); return m.group(1) if m else v
def bypass(v): m = ANT.fullmatch(v); return bool(m and 'b' in m.group(2))
def same(want, have):
    """Antenna slots: same port and same ATU bypass ('t' and 'r' follow the TUN/RX pages)."""
    want, have = canon(want), canon(have)
    if ANT.fullmatch(want) or ANT.fullmatch(have): return num(want) == num(have) and bypass(want) == bypass(have)
    return want == have
BAND = re.compile(r'SET (\w+) ANTENNA ON (\S+) BAND')
TUNE = 0x09

class Abort(Exception): pass
class NotOffered(Abort): pass
class Conflict(Abort): pass   # the firmware refused a combination (one value cleared another)
class Unavailable(Abort):
    """SET on the menu item did nothing: the page is switched off by another setting."""

def value_of(segment, label):
    """The setting's value inside a stop's text: '[*] COMBINER' -> on, 'ANT1: Yes' -> Yes,
    'TEMPERATURE SCALE CELSIUS' (label TEMPERATURE SCALE) -> CELSIUS, 'BEEP Off' -> Off, '1t' -> 1."""
    seg = ' '.join(segment.split()); lab = ' '.join(label.split())
    if seg.startswith('['): return 'on' if seg[1:2] not in (' ', ']') else 'off'
    if re.fullmatch(r'\d[a-z]*|N|NO', seg): return canon(seg)    # an antenna slot: the whole text is the value
    if ':' in seg: return canon(seg.rsplit(':', 1)[1])
    if lab and seg.startswith(lab) and len(seg) > len(lab): return canon(seg[len(lab):])
    return canon(seg.split(' ')[-1])

def stop_key(help_line, label):
    h = ' '.join(help_line.split()).replace('TUNEABLE', 'TUNABLE')   # firmware spells it both ways
    return h if h and 'SELECT' not in h else ' '.join(label.split())

class Engine:
    def __init__(self, dev, lib, log=print):
        self.dev, self.lib, self.log = dev, lib, log
        self.kinds = {}   # (page, key) -> kind, from the library
        for st in lib['main']['stops']: self.kinds[('MAIN', stop_key(st['help'], st['label']))] = st
        for name, p in lib['pages'].items():
            for st in p['stops']: self.kinds[(name, stop_key(st['help'], st['label']))] = st
    # ---------- primitives ----------
    def scr(self): return self.dev.screen()
    def key(self, code): return self.dev.press(code)
    def go_home(self):
        for _ in range(5):
            f = self.scr()
            if title(f) == 'HOME': return f
            if 'STORING DATA' in '\n'.join(rows(f)): self.dev.after_store(); continue
            self.key(CAT if title(f) in ('CAT SETTING REPORT', 'SYSTEM INFO') else D)
        raise Abort('cannot reach the home screen: ' + title(self.scr()))
    def here(self):
        f = self.scr(); fo = focus(f)
        if not fo or fo[0] == 'multi': raise Abort('no single highlight on ' + title(f))
        return fo, stop_key(rows(f)[6], fo[2])
    def segment(self, frame, pos, ring):
        r, c = pos
        nxt = min([p[1] for p in ring if p[0] == r and p[1] > c] + [40])
        return ' '.join(rows_g(frame)[r][c:nxt].split('|')[0].split())
    def walk(self):
        """One lap with RIGHT, from the current stop. Returns [(key, pos, label)] in ring order."""
        fo, k = self.here(); start = [fo[0], fo[1]]; ring = [(k, start, fo[2])]
        for _ in range(80):
            self.key(R); fo, k = self.here()
            if [fo[0], fo[1]] == start: return ring
            ring.append((k, [fo[0], fo[1]], fo[2]))
        raise Abort('cursor ring did not close')
    def move_to(self, ring, key):
        """Arrow the short way round to the stop with this key; confirmed by the help line on screen."""
        keys = [x[0] for x in ring]
        if key not in keys: raise NotOffered(f'{key} is not on this page now')
        _, cur = self.here()
        i = keys.index(cur) if cur in keys else 0
        j = keys.index(key); n = len(keys)
        code = R if (j - i) % n <= (i - j) % n else L
        for _ in range(n + 4):
            if self.here()[1] == key: return
            self.key(code)
        raise Abort(f'{key} not reached')
    def open_main(self):
        self.go_home(); self.key(S)
        if not title(self.scr()).startswith('SETUP OPTIONS'): raise Abort('SET did not open the main menu')
    def main_ring(self):
        if not hasattr(self, '_main'):
            self._main = self.walk()
        return self._main
    def open_page(self, name):
        p = self.lib['pages'][name]
        self.open_main()
        mstop = self.lib['main']['stops'][p['from']]
        self.move_to(self.main_ring(), stop_key(mstop['help'], mstop['label']))
        self.key(S)
        t = title(self.scr())
        if t.startswith('SETUP OPTIONS'): raise Unavailable(name)
        if t != name: raise Abort(f'expected page {name}, got {t}')
        return p
    def kind(self, page, key, label):
        st = self.kinds.get((page, key))
        if st: return st['kind']
        # a stop the library has not seen (layout changed by another setting): only treat it as a value
        # if it looks like one of its siblings, e.g. 'ANT5: Yes' next to 'ANT1: Yes'
        pat = re.sub(r'\d', '#', label.split(':')[0])
        for (pg, k), s2 in self.kinds.items():
            if pg == page and s2['kind'] == 'cycle' and re.sub(r'\d', '#', s2['label'].split(':')[0]) == pat: return 'cycle'
        return 'unknown'
    # ---------- read ----------
    def read_page(self, page):
        ring = self.walk(); f = self.scr(); pos = [x[1] for x in ring]
        vals = {}
        for k, p, lab in ring:
            if self.kind(page, k, lab) == 'cycle': vals[k] = value_of(self.segment(f, p, pos), lab)
        return ring, vals
    def check_page(self, page, ring, wanted):
        """After setting values, read the page again from the current frame (no key presses).
        Some pages allow only one choice (one RX-only antenna; SO2R or COMBINER), so a later SET
        can clear an earlier one. Raise Conflict rather than save a result nobody asked for."""
        f = self.scr(); pos = [x[1] for x in ring]; bad = []
        for k, p, lab in ring:
            if k in wanted and not same(wanted[k], value_of(self.segment(f, p, pos), lab)):
                bad.append(f'{k}: wanted {wanted[k]}, amp shows {value_of(self.segment(f, p, pos), lab)}')
        if bad: raise Conflict(f'{page}: ' + '; '.join(bad))
    def read(self):
        snap = {'model': self.lib['model'], 'firmware': self.lib['firmware'], 'pages': {}}
        self.go_home()
        self.key(CAT); snap['cat_report'] = [x.rstrip() for x in rows(self.scr())[:6]]
        self.key(CAT); snap['system_info'] = [x.rstrip() for x in rows(self.scr())[:6]]
        self.key(CAT)
        self.open_main()
        self.__dict__.pop('_main', None)
        _, snap['pages']['MAIN'] = self.read_page('MAIN'); self._main = _
        for name in self.lib['pages']:
            try: self.open_page(name)
            except Unavailable:
                snap['pages'][name] = None; self.key(D); continue
            _, snap['pages'][name] = self.read_page(name)
            self.key(D)
        self.go_home()
        return snap
    # ---------- change ----------
    def set_value(self, page, ring, key, target):
        """Press SET until the value matches. Antenna slots match by number first; an ATU bypass
        ('b') is then toggled with TUNE, which is only pressed where the screen offers it."""
        target = canon(target)
        self.move_to(ring, key)
        pos = [x[1] for x in ring]; _, p, lab = ring[[x[0] for x in ring].index(key)]
        val = lambda: value_of(self.segment(self.scr(), p, pos), lab)
        start = val()
        for _ in range(12):
            if num(val()) == num(target): break
            before = val(); t0 = title(self.scr())
            self.key(S)
            if title(self.scr()) != t0: raise Abort(f'SET on {key} left the page')
            now = val()
            if now == before: raise Abort(f'SET did not change {key}')
            if num(now) == num(start): raise NotOffered(f'{target!r} not offered for {key}')
        else: raise Abort('value not reached')
        if ANT.fullmatch(target) and bypass(val()) != bypass(target):
            if 'TUNE]:ATU' not in ''.join(rows(self.scr())).replace(' ', ''):
                raise NotOffered(f'ATU bypass not offered for {key}')
            self.key(TUNE)
            if bypass(val()) != bypass(target): raise NotOffered(f'ATU bypass {target!r} not accepted for {key}')
        return start
    def current(self, ring, keys):
        f = self.scr(); pos = [x[1] for x in ring]
        return {k: value_of(self.segment(f, p, pos), lab) for k, p, lab in ring if k in keys}
    def set_page(self, page, ring, wanted):
        """Set several values on one page, verify the whole page, and return [(page, key, old)].
        Antenna grids: SET skips ports already used on the same band, so slots whose port changes
        are first freed to NO, then filled in slot order (this also handles swaps such as [1,2]->[2,1])."""
        done = []
        grid = {k: v for k, v in wanted.items() if BAND.search(k)}
        if grid:
            cur = self.current(ring, grid)
            moving = [k for k in grid if num(cur[k]) != num(canon(grid[k]))]
            for k in moving:
                if cur[k] != 'NO': done.append((page, k, self.set_value(page, ring, k, 'NO')))
            for k, _, _ in ring:            # ring order = slot order on screen
                if k in grid and canon(grid[k]) != 'NO' and (k in moving or not same(grid[k], self.current(ring, [k])[k])):
                    done.append((page, k, self.set_value(page, ring, k, grid[k])))
        for k, v in wanted.items():
            if k not in grid: done.append((page, k, self.set_value(page, ring, k, v)))
        self.check_page(page, ring, wanted)
        return done
    # ---------- checks before the first key ----------
    def validate(self, changes, snap):
        """Refuse a target the amp cannot hold, before any key is sent (rules come from the library,
        probed per firmware): two exclusive modes on, duplicate ports on one band, more than one
        stop with a single-use value, or values on a page that the target's mode hides."""
        rules = self.lib.get('rules', {})
        final = {pg: dict(v) for pg, v in snap.items() if v}
        for (pg, k), v in changes.items(): final.setdefault(pg, {})[k] = canon(v)
        bad = []
        cfg = rules.get('config_page')
        if cfg and cfg in final:
            on = [k for k in rules.get('modes', []) if final[cfg].get(k) == 'on']
            if len(on) > 1: bad.append('only one of ' + ', '.join(on) + ' can be on')
            for k, v in final[cfg].items():
                if v == 'on':
                    for hp in rules.get('hides', {}).get(k, []):
                        if any(pg == hp for pg, _ in changes):
                            bad.append(f'{hp} is hidden while {k} is on, so its values cannot be set or checked')
        for r in rules.get('single', []):
            vals = final.get(r['page'], {})
            hits = [k for k, v in vals.items() if v == r['value']]
            if len(hits) > 1: bad.append(f"only one antenna can be {r['value']} ({len(hits)} asked)")
        for pg, vals in final.items():
            bands = {}
            for k, v in vals.items():
                m = BAND.search(k)
                if m and num(v) != 'NO': bands.setdefault(m.group(2), []).append(num(v))
            for band, ports in bands.items():
                if len(ports) != len(set(ports)): bad.append(f'{pg}: {band} uses the same antenna twice')
        if bad: raise Conflict('; '.join(sorted(set(bad))))
    def save_here(self, ring):
        save = [x for x in ring if x[2].strip() in ('SAVE', 'EXIT')]
        if len(save) != 1: raise Abort('no single SAVE/EXIT stop on this page')
        self.move_to(ring, save[0][0])
        if self.here()[0][2].strip() not in ('SAVE', 'EXIT'): raise Abort('save stop not confirmed on screen')
        self.key(S)
        self.go_home()
    def mode(self, page):
        return 'live' if page == 'MAIN' else self.lib['pages'][page]['mode']
    def apply(self, changes, snap=None):
        """changes: {(page, key): target}. Scratch pages: change, check, SAVE, one page at a time.
        Live changes (main menu toggles, live pages) are grouped and saved once at the end.
        A page that is switched off, or a stop/value that is not offered yet, is retried after the
        other changes, because one setting can change another page (REMOTE ANT SWITCH adds ANT5/6)."""
        if snap is not None: self.validate(changes, snap)
        pending = {}
        for (pg, k), v in changes.items(): pending.setdefault(pg, {})[k] = v
        why = {}
        for _ in range(3):
            progress = False
            # Live changes first: CONFIG options decide which antenna pages exist (and on the smaller
            # units enabling one resets RX to RTX), so antenna pages are written after them.
            live = {p: v for p, v in pending.items() if self.mode(p) == 'live'}
            if live:
                self.apply_live(live)
                for p in live: del pending[p]
                progress = True
            # then tunability, receive policy, and the antenna grids last (tunability clears a bypass,
            # and the grid check at the end sees the effect of the policy pages)
            order = lambda n: 0 if 'TUNABLE' in n else 2 if BAND.search(n) or 'SET ANTENNA' in n else 1
            for name in sorted([p for p in pending if self.mode(p) == 'scratch'], key=order):
                try:
                    self.open_page(name); ring = self.walk()
                    try:
                        self.set_page(name, ring, pending[name])
                    except Abort:
                        self.key(D); raise          # DISPLAY discards a scratch page
                    self.save_here(ring)
                    del pending[name]; progress = True
                except (Unavailable, NotOffered) as e:
                    why[name] = e; self.log(f'deferred {name}: {e}'); self.go_home()
            if not pending: return
            if not progress: break
        if all(isinstance(why.get(p), (NotOffered, Unavailable)) for p in pending):
            # e.g. a target that enables REMOTE ANT SWITCH / SO2R / COMBINER and also sets RX:
            # on the smaller units that option hides the RX page, so those values cannot be written
            raise Conflict('not possible on this amp: ' + '; '.join(f'{p}: {why[p]}' for p in pending))
        raise Abort('could not apply: ' + ', '.join(pending))
    def restore(self, snap, skip=lambda pg: False, rounds=4):
        """Bring the amp to a saved snapshot. Some pages only appear, or are reset, after another
        setting changes, so diff, apply, read again, until nothing differs. A page the amp hides
        is reported as unverifiable, never as a match. If the same differences come back, stop
        with a conflict instead of saving again."""
        seen = set()
        for _ in range(rounds):
            now = self.read()['pages']
            diff = {(pg, k): v for pg, vals in snap['pages'].items() if vals and now.get(pg) and not skip(pg)
                    for k, v in vals.items() if k in now[pg] and not same(v, now[pg][k])}
            hidden = sorted(pg for pg, vals in snap['pages'].items() if vals and now.get(pg) is None and not skip(pg))
            if not diff: return {'pages': now, 'unverifiable': hidden}
            sig = tuple(sorted(diff.items()))
            if sig in seen: raise Conflict('restore keeps finding the same differences: ' + ', '.join(f'{p}/{k}' for p, k in diff))
            seen.add(sig)
            self.log(f'restore: {len(diff)} differences')
            self.apply(diff, now)
        raise Abort('restore did not converge')
    def apply_live(self, bypage):
        done = []
        try:
            pages = [p for p in bypage if p != 'MAIN']
            for n, name in enumerate(pages):
                self.open_page(name); ring = self.walk()
                done += self.set_page(name, ring, bypage[name])
                if n == len(pages) - 1 and 'MAIN' not in bypage:
                    self.save_here(ring); return
                self.key(D)
            self.open_main(); ring = self.main_ring()
            done += self.set_page('MAIN', ring, bypage['MAIN'])
            self.save_here(ring)
        except Abort as e:
            self.log(f'abort: {e}; putting live values back')
            self.rollback(done); raise
    def rollback(self, done):
        for name, k, orig in reversed(done):
            if name == 'MAIN': self.open_main(); ring = self.main_ring()
            else: self.open_page(name); ring = self.walk()
            self.set_value(name, ring, k, orig)
            self.key(D)
        self.go_home()
