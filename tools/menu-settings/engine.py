"""Read and change amp settings by driving the menus, checking the screen after every key.

Nothing about a page is assumed from a table: on every visit the engine walks the page's cursor ring
with the arrows (which never change a value) and identifies each stop by its help line. The library
only says what kind each stop is (value / opens a page / saves) and whether a page is scratch or live.
Works on any device with press(code)->frame, screen(), after_store() (see lab.py)."""

import copy
import re

from cat_settings import Cat
from planner import (
    COMBINER,
    CONFIG,
    Abort,
    Conflict,
    phase,
    proposed,
    stop_key,
    validate,
)
from screen import focus, rows, rows_g, title

S, R, L, D, CAT = 0x11, 0x10, 0x0F, 0x0C, 0x0E


def canon(v):
    """Keep local bypass, derive t/r from policies: antenna '1t'/'1r'/'1' -> '1', 'N'/'NO' -> 'NO'."""
    v = ' '.join(v.split())
    m = re.fullmatch(r'(\d)[a-z]?', v)
    if m:
        return v if v.endswith('b') else m.group(1)
    return 'NO' if v in ('N', 'NO') else v


class NotOffered(Abort):
    pass


class Unavailable(Abort):
    """SET on the menu item did nothing: the page is switched off by another setting."""


def value_of(segment, label):
    """The setting's value inside a stop's text: '[*] COMBINER' -> on, 'ANT1: Yes' -> Yes,
    'TEMPERATURE SCALE CELSIUS' (label TEMPERATURE SCALE) -> CELSIUS, 'BEEP Off' -> Off, '1t' -> 1."""
    seg = ' '.join(segment.split())
    lab = ' '.join(label.split())
    if re.fullmatch(r'[1-6][brt]?|N|NO', seg):
        return canon(seg)
    if seg.startswith('['):
        return 'on' if seg[1:2] not in (' ', ']') else 'off'
    if ':' in seg:
        return canon(seg.rsplit(':', 1)[1])
    if lab and seg.startswith(lab) and len(seg) > len(lab):
        return canon(seg[len(lab) :])
    return canon(seg.split(' ')[-1])


class Engine:
    def __init__(self, dev, lib, log=print):
        self.dev, self.lib, self.log = dev, lib, log
        self.two = lib['model'] == '2K-FA'
        profile = self._profile()
        if profile:
            self.lib = dict(lib, power_slots=profile['slots'])
        self.scope = None
        self.kinds = {}  # (page, key) -> kind, from the library
        for st in lib['main']['stops']:
            self.kinds[('MAIN', stop_key(st['help'], st['label']))] = st
        for name, p in lib['pages'].items():
            for st in p['stops']:
                self.kinds[(name, stop_key(st['help'], st['label']))] = st

    def _profile(self):
        info = getattr(self.dev, 'firmware_profile', lambda: None)()
        if info:
            return {k: info[k] for k in ('sha256', 'series', 'slots')}

    def _check_profile(self, snap):
        saved = snap.get('firmware_profile')
        if saved is not None and saved != self._profile():
            raise Conflict('different firmware hash, series or band layout')

    # ---------- primitives ----------
    def scr(self):
        return self.dev.screen()

    def key(self, code):
        return self.dev.press(code)

    def go_home(self):
        for _ in range(5):
            f = self.scr()
            if title(f) == 'HOME':
                return f
            if 'STORING DATA' in '\n'.join(rows(f)):
                self.dev.after_store()
                continue
            self.key(CAT if title(f) in ('CAT SETTING REPORT', 'CAT SETTINGS REPORT', 'SYSTEM INFO') else D)
        raise Abort('cannot reach the home screen: ' + title(self.scr()))

    def here(self):
        f = self.scr()
        fo = focus(f)
        if not fo or fo[0] == 'multi':
            raise Abort('no single highlight on ' + title(f))
        return fo, stop_key(rows(f)[6], fo[2])

    def segment(self, frame, pos, ring):
        r, c = pos
        nxt = min([p[1] for p in ring if p[0] == r and p[1] > c] + [40])
        return ' '.join(rows_g(frame)[r][c:nxt].split('|')[0].split())

    def walk(self):
        """One lap with RIGHT, from the current stop. Returns [(key, pos, label)] in ring order."""
        fo, k = self.here()
        start = [fo[0], fo[1]]
        ring = [(k, start, fo[2])]
        for _ in range(80):
            self.key(R)
            fo, k = self.here()
            if [fo[0], fo[1]] == start:
                return ring
            ring.append((k, [fo[0], fo[1]], fo[2]))
        raise Abort('cursor ring did not close')

    def move_to(self, ring, key):
        """Arrow the short way round to the stop with this key; confirmed by the help line on screen."""
        keys = [x[0] for x in ring]
        if key not in keys:
            raise NotOffered(f'{key} is not on this page now')
        _, cur = self.here()
        i = keys.index(cur) if cur in keys else 0
        j = keys.index(key)
        n = len(keys)
        code = R if (j - i) % n <= (i - j) % n else L
        for _ in range(n + 4):
            if self.here()[1] == key:
                return
            self.key(code)
        raise Abort(f'{key} not reached')

    def open_main(self):
        self.go_home()
        self.key(S)
        if not title(self.scr()).startswith('SETUP OPTIONS'):
            raise Abort('SET did not open the main menu')
        if self.two:
            active = title(self.scr()).split()[-1]
            if active not in ('1', '2'):
                raise Abort('unknown input')
            if self.scope is None:
                self.scope = active
            if active != self.scope:
                self.key(D)
                if title(self.scr()) != 'HOME':
                    raise Abort('expected home before INPUT')
                self.key(0x01)
                self.key(S)
                if title(self.scr()) != 'SETUP OPTIONS vs. INPUT ' + self.scope:
                    self.key(D)
                    raise Unavailable('INPUT ' + self.scope + ' blocked')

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
        if t.startswith('SETUP OPTIONS'):
            raise Unavailable(name)
        if not self.two and self.scope is None and phase(name) == 4:
            self.scope = 'B' if t.endswith('BANK "B"') else 'A'
        expected = name
        if self.scope == 'B':
            expected = name.replace('BANK "A"', 'BANK "B"')
        if self.scope == '2':
            expected = name.replace('INPUT 1', 'INPUT 2')
        if t != expected:
            raise Abort(f'expected page {expected}, got {t}')
        return p

    def kind(self, page, key, label):
        if (self.lib.get('power_slots') == 12 and phase(page) == 4
                and key in ('SET 1st ANTENNA ON 4m BAND','SET 2nd ANTENNA ON 4m BAND')):
            return 'cycle'
        st = self.kinds.get((page, key))
        if st:
            return st['kind']
        # a stop the library has not seen (layout changed by another setting): only treat it as a value
        # if it looks like one of its siblings, e.g. 'ANT5: Yes' next to 'ANT1: Yes'
        pat = re.sub(r'\d', '#', label.split(':')[0])
        for (pg, k), s2 in self.kinds.items():
            if pg == page and s2['kind'] == 'cycle' and re.sub(r'\d', '#', s2['label'].split(':')[0]) == pat:
                return 'cycle'
        return 'unknown'

    # ---------- read ----------
    def read_page(self, page):
        ring = self.walk()
        f = self.scr()
        pos = [x[1] for x in ring]
        vals = {}
        for k, p, lab in ring:
            if self.kind(page, k, lab) == 'cycle':
                vals[k] = value_of(self.segment(f, p, pos), lab)
        return ring, vals

    def check_page(self, page, ring, wanted):
        """After setting values, read the page again from the current frame (no key presses).
        Some pages allow only one choice (one RX-only antenna; SO2R or COMBINER), so a later SET
        can clear an earlier one. Raise Conflict rather than save a result nobody asked for."""
        f = self.scr()
        pos = [x[1] for x in ring]
        bad = []
        for k, p, lab in ring:
            if k in wanted and value_of(self.segment(f, p, pos), lab) != wanted[k]:
                bad.append(f'{k}: wanted {wanted[k]}, amp shows {value_of(self.segment(f, p, pos), lab)}')
        if bad:
            raise Conflict(f'{page}: ' + '; '.join(bad))

    def read(self):
        snap = {'model': self.lib['model'], 'firmware': self.lib['firmware'], 'pages': {},
                'firmware_profile': self._profile()}
        self.go_home()
        self.key(CAT)
        snap['cat_report'] = [x.rstrip() for x in rows(self.scr())[:6]]
        self.key(CAT)
        snap['system_info'] = [x.rstrip() for x in rows(self.scr())[:6]]
        self.key(CAT)
        self.open_main()
        self.__dict__.pop('_main', None)
        _, snap['pages']['MAIN'] = self.read_page('MAIN')
        self._main = _
        for name in self.lib['pages']:
            try:
                self.open_page(name)
            except Unavailable:
                snap['pages'][name] = None
                self.key(D)
                continue
            _, snap['pages'][name] = self.read_page(name)
            self.key(D)
        self.go_home()
        snap['scope'] = self.scope
        return snap

    # ---------- change ----------
    def set_value(self, page, ring, key, target):
        self.move_to(ring, key)
        pos = [x[1] for x in ring]
        _, p, lab = ring[[x[0] for x in ring].index(key)]
        val = lambda: value_of(self.segment(self.scr(), p, pos), lab)
        start = val()
        for _ in range(12):
            if val() == canon(target):
                return start
            before = val()
            t0 = title(self.scr())
            self.key(S)
            if title(self.scr()) != t0:
                raise Abort(f'SET on {key} left the page')
            now = val()
            if now == before:
                raise Abort(f'SET did not change {key}')
            if now == start:
                raise NotOffered(f'{target!r} not offered for {key}')
        raise Abort('value not reached')

    def set_page(self, page, ring, wanted):
        """Set several values on one page. A value can be blocked by another stop on the same page
        (1st and 2nd antenna on a band cannot be the same), so blocked ones are retried after the rest."""
        if phase(page) == 4:
            return self.set_grid(page, ring, wanted)
        todo, done = dict(wanted), []
        while todo:
            blocked = {}
            for k, v in todo.items():
                try:
                    done.append((page, k, self.set_value(page, ring, k, v)))
                except NotOffered as e:
                    blocked[k] = (v, e)
            if len(blocked) == len(todo):
                raise next(iter(blocked.values()))[1]
            todo = {k: v for k, (v, _) in blocked.items()}
        self.check_page(page, ring, wanted)
        return done

    def set_grid(self, page, ring, wanted):
        # Clear only moving, occupied slots. Cyclic swaps then have no blockers.
        pos = [p for _, p, _ in ring]
        goal = {
            k: value_of(self.segment(self.scr(), p, pos), lab)
            for k, p, lab in ring
            if self.kind(page, k, lab) == 'cycle'
        }
        if wanted.keys() - goal.keys():
            raise Conflict('unknown antenna slot')
        moving = [k for k, v in wanted.items() if goal[k][0] != v[0]]
        for k in moving:
            if goal[k] != 'NO':
                self.set_value(page, ring, k, 'NO')
        goal.update(wanted)
        for k, v in wanted.items():
            if v == 'NO':
                continue
            if k in moving:
                self.set_value(page, ring, k, v[0])
            self.move_to(ring, k)
            raw = self.here()[0][2]
            if raw[:1] != v[0]:
                raise Abort('unexpected port at ' + k)
            if raw.endswith('b') != v.endswith('b'):
                if raw not in (v[0], v[0] + 'b'):
                    raise Conflict('bypass unavailable at ' + k)
                self.key(0x09)
                if self.here()[1] != k or self.here()[0][2] != v:
                    raise Abort('TUNE did not confirm bypass at ' + k)
        self.check_page(page, ring, goal)
        return []

    def save_here(self, ring):
        save = [x for x in ring if x[2].strip() in ('SAVE', 'EXIT')]
        if len(save) != 1:
            raise Abort('no single SAVE/EXIT stop on this page')
        self.move_to(ring, save[0][0])
        if self.here()[0][2].strip() not in ('SAVE', 'EXIT'):
            raise Abort('save stop not confirmed on screen')
        self.key(S)
        self.go_home()

    def mode(self, page):
        return 'live' if page == 'MAIN' else self.lib['pages'][page]['mode']

    def apply(self, changes):
        if not changes:
            return
        current = self.read()['pages']
        if self.scope == '2' and changes.get((CONFIG, COMBINER)) == 'on':
            raise Conflict('finish INPUT 2 and enable COMBINER from INPUT 1')
        proposed(self.lib, current, changes)
        self._apply(changes)

    def _apply(self, changes):
        """changes: {(page, key): target}. Scratch pages: change, check, SAVE, one page at a time.
        Live changes (main menu toggles, live pages) are grouped and saved once at the end.
        A page that is switched off, or a stop/value that is not offered yet, is retried after the
        other changes, because one setting can change another page (REMOTE ANT SWITCH adds ANT5/6)."""
        pending = {}
        for pg, k in sorted(changes, key=lambda item: phase(item[0])):
            pending.setdefault(pg, {})[k] = changes[pg, k]
        why = {}
        for _ in range(3):
            progress = False
            # Live changes first: CONFIG options decide which antenna pages exist (and on the smaller
            # units enabling one resets RX to RTX), so antenna pages are written after them.
            live = {p: v for p, v in pending.items() if self.mode(p) == 'live'}
            if live:
                self.apply_live(live)
                for p in live:
                    del pending[p]
                progress = True
            for name in [p for p in pending if self.mode(p) == 'scratch']:
                try:
                    self.open_page(name)
                    ring = self.walk()
                    try:
                        self.set_page(name, ring, pending[name])
                    except Abort:
                        self.key(D)
                        raise  # DISPLAY discards a scratch page
                    self.save_here(ring)
                    del pending[name]
                    progress = True
                except (Unavailable, NotOffered) as e:
                    why[name] = e
                    self.log(f'deferred {name}: {e}')
                    self.go_home()
            if not pending:
                return
            if not progress:
                break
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
        if any(snap.get(k, self.lib[k]) != self.lib[k] for k in ('model', 'firmware')):
            raise Conflict('firmware mismatch')
        self._check_profile(snap)
        validate(self.lib, snap['pages'], complete=True)
        if self.two and snap.get('scope') == '2' and snap['pages'][CONFIG][COMBINER] == 'on':
            raise Conflict('incompatible INPUT 2 and COMBINER')
        if snap.get('scope'):
            self.select_scope(snap['scope'])
        seen = set()
        for _ in range(rounds):
            now = self.read()['pages']
            diff = {
                (pg, k): v
                for pg, vals in snap['pages'].items()
                if vals and now.get(pg) and not skip(pg)
                for k, v in vals.items()
                if k in now[pg] and now[pg][k] != v
            }
            hidden = sorted(
                pg for pg, vals in snap['pages'].items() if vals and now.get(pg) is None and not skip(pg)
            )
            if not diff:
                missing = [
                    (p, k)
                    for p, vals in snap['pages'].items()
                    if vals and now.get(p) is not None and not skip(p)
                    for k in vals
                    if k not in now[p]
                ]
                if missing:
                    raise Conflict(f'unavailable settings: {missing}')
                return {'pages': now, 'unverifiable': hidden}
            sig = tuple(sorted(diff.items()))
            if sig in seen:
                raise Conflict(
                    'restore keeps finding the same differences: ' + ', '.join(f'{p}/{k}' for p, k in diff)
                )
            seen.add(sig)
            self.log(f'restore: {len(diff)} differences')
            # CONFIG can expose new controls. Refresh before computing policy edits.
            first = {pk: v for pk, v in diff.items() if pk[0] == CONFIG}
            self._apply(first or diff)
        raise Abort('restore did not converge')

    def apply_live(self, bypage):
        done = []
        try:
            pages = [p for p in bypage if p != 'MAIN']
            for n, name in enumerate(pages):
                self.open_page(name)
                ring = self.walk()
                done += self.set_page(name, ring, bypage[name])
                if n == len(pages) - 1 and 'MAIN' not in bypage:
                    self.save_here(ring)
                    return
                self.key(D)
            self.open_main()
            ring = self.main_ring()
            done += self.set_page('MAIN', ring, bypage['MAIN'])
            self.save_here(ring)
        except Abort as e:
            self.log(f'abort: {e}; putting live values back')
            self.rollback(done)
            raise

    def rollback(self, done):
        for name, k, orig in reversed(done):
            if name == 'MAIN':
                self.open_main()
                ring = self.main_ring()
            else:
                self.open_page(name)
                ring = self.walk()
            self.set_value(name, ring, k, orig)
            self.key(D)
        self.go_home()

    def current_scope(self):
        self.go_home()
        if self.two:
            self.scope = None
            self.open_main()
            self.key(D)
        else:
            self.open_page(CONFIG if CONFIG in self.lib['pages'] else 'STORAGE MANAGEMENT')
            selected = re.findall(r'\[\*\] BA?NK ([AB])', ' '.join(rows(self.scr())))
            if len(selected) != 1:
                raise Abort('cannot identify selected bank')
            self.scope = selected[0]
            self.key(D)
        return self.scope

    def select_scope(self, scope):
        """Bank switches SAVE via the native menu. INPUT selection is volatile."""
        if scope not in self.scopes:
            raise Conflict('invalid scope')
        if self.current_scope() == scope:
            return
        if self.two:
            self.scope = scope
            try:
                self.open_main()
            except Unavailable:
                self.scope = None
                raise
            self.key(D)
        else:
            self.open_page(CONFIG if CONFIG in self.lib['pages'] else 'STORAGE MANAGEMENT')
            ring = self.walk()
            # The two bank stops have identical help text. Check the label.
            for _ in ring:
                if self.here()[0][2].replace("BANK ", "BNK ").endswith('BNK ' + scope):
                    break
                self.key(R)
            else:
                raise Abort('bank selector not found')
            self.key(S)
            if self.here()[0][2].replace('BANK ', 'BNK ') != '[*] BNK ' + scope:
                raise Abort('bank selection failed')
            self.save_here(ring)
        if self.current_scope() != scope:
            raise Abort('wrong scope after selection')

    @property
    def scopes(self):
        return ('1', '2') if self.two else ('A', 'B')

    def _combiner(self):
        if CONFIG not in self.lib["pages"]: return False
        self.open_page(CONFIG)
        _, vals = self.read_page(CONFIG)
        self.key(D)
        return vals[COMBINER] == 'on'

    def read_cat(self):
        return Cat(self).read()

    def restore_cat(self, snap, *, allow_unlock=False):
        return Cat(self).restore(snap, allow_unlock)

    def read_all(self, *, allow_unlock=False):
        """Explicit multi-scope backup. Switching banks writes persistent state."""
        active = self.current_scope()
        locked = self.two and self._combiner()
        if locked and not allow_unlock:
            raise Unavailable('INPUT 2 requires temporarily disabling COMBINER')
        result = {
            'model': self.lib['model'],
            'firmware': self.lib['firmware'],
            'active': active,
            'cat': self.read_cat(),
            'scopes': {},
            'firmware_profile': self._profile(),
        }
        if locked:
            self._apply({(CONFIG, COMBINER): 'off'})
            if self._combiner():
                raise Abort('COMBINER still active')
        try:
            for side in self.scopes:
                self.select_scope(side)
                pages = self.read()['pages']
                validate(self.lib, pages, complete=True)
                if locked:
                    pages[CONFIG][COMBINER] = 'on'
                result['scopes'][side] = pages
        finally:
            if locked:
                self.select_scope('1')
                self._apply({(CONFIG, COMBINER): 'on'})
                if not self._combiner():
                    raise Abort('COMBINER not restored')
            self.select_scope(active)
            if not self.two:
                Cat(self).select(result['cat']['active_input'])
        return result

    def _read_values(self, page):
        if page == 'MAIN':
            self.open_main()
        else:
            self.open_page(page)
        ring, values = self.read_page(page)
        if page == 'MAIN':
            self._main = ring
        self.key(D)
        return values

    def restore_all(self, snap, *, allow_unlock=False, rounds=4):
        """Restore in phases across scopes. Defer the 2K lock until both grids verify."""
        if any(snap.get(k) != self.lib[k] for k in ('model', 'firmware')):
            raise Conflict('wrong model or firmware')
        self._check_profile(snap)
        goals = copy.deepcopy(snap['scopes'])
        if set(goals) != set(self.scopes) or snap['active'] not in self.scopes:
            raise Conflict('invalid scopes')
        first, second = self.scopes
        for pages in goals.values():
            validate(self.lib, pages, complete=True)
        for p in goals[first]:
            shared = phase(p) == 1 or (self.two and phase(p) != 4)
            if shared and goals[first][p] != goals[second][p]:
                raise Conflict('inconsistent shared page ' + p)
        lock = self.two and CONFIG in self.lib["pages"] and goals[first][CONFIG][COMBINER] == 'on'
        if lock:
            if snap['active'] == '2':
                raise Conflict('INPUT 2 blocked by target COMBINER')
            for pages in goals.values():
                pages[CONFIG][COMBINER] = 'off'
        cat = snap.get('cat')
        if 'cat' in snap:
            Cat(self).preflight(cat)
            if self.two and cat['active_input'] != snap['active']:
                raise Conflict('CAT and SET inputs disagree')
        original = self.current_scope()
        was_locked = self.two and self._combiner()
        if was_locked:
            if not allow_unlock:
                raise Unavailable('INPUT 2 needs COMBINER off')
            self._apply({(CONFIG, COMBINER): 'off'})
            if self._combiner():
                raise Abort('COMBINER still active')
        try:
            seen = []
            for attempt in range(rounds):
                for n in range(5):
                    if n == 1 and cat:
                        self.restore_cat(cat)
                    for side in self.scopes:
                        if side == second and (n == 1 or (self.two and n != 4)):
                            continue
                        pages = goals[side]
                        jobs = [p for p in pages if phase(p) == n and pages[p]]
                        if not jobs:
                            continue
                        self.select_scope(side)
                        changes = {}
                        for p in jobs:
                            now = self._read_values(p)
                            if now.keys() != pages[p].keys():
                                raise Conflict('different controls on ' + side + ' ' + p)
                            for k, v in pages[p].items():
                                if now[k] != v:
                                    changes[p, k] = v
                        if changes:
                            self._apply(changes)
                # Recheck both grids after the last policy save and before any lock.
                checked = self.read_all()
                if cat and checked['cat']['inputs'] != cat['inputs']:
                    raise Abort('CAT changed during SET restoration')
                observed = checked['scopes']
                if observed == goals:
                    break
                if observed in seen:
                    raise Conflict('repeated cross-scope differences')
                seen.append(observed)
            else:
                raise Abort('cross-scope restore did not converge')
        except Abort:
            if was_locked:
                self.select_scope('1')
                self._apply({(CONFIG, COMBINER): 'on'})
            self.select_scope(original)
            raise
        if lock:
            self.select_scope('1')
            self._apply({(CONFIG, COMBINER): 'on'})
            if not self._combiner():
                raise Abort('COMBINER not enabled')
        self.select_scope(snap['active'])
        if cat:
            Cat(self).select(cat['active_input'])
            checked_cat = self.read_cat()
            if 'firmware_profile' not in cat:
                checked_cat.pop('firmware_profile', None)
            if checked_cat != cat:
                raise Abort('final CAT mismatch')
        return {'verified': list(self.scopes), 'verified_before_lock': ['2'] if lock else []}
