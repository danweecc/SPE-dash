"""Offline SET target validation. No device access."""

import re

CONFIG = 'OTHER SETTINGS'
COMBINER = 'COMBINER MODE'
MODES = ('REMOTE ANTENNA SWITCH', 'SO2R MATRIX ANTENNA SWITCH', COMBINER)
SLOT = re.compile(r'SET (?:1st|2nd|3rd) ANTENNA ON (\d+m) BAND')


class Abort(Exception):
    pass


class Conflict(Abort):
    pass


def phase(page):
    if page == CONFIG:
        return 0
    if page.startswith(('TUNABLE','TUNEABLE')):
        return 2
    if page.startswith('RX-'):
        return 3
    if page.startswith('SET ANTENNA'):
        return 4
    return 1


def stop_key(help_line, label):
    h = ' '.join(help_line.split()).replace('TUNEABLE', 'TUNABLE')
    return h if h and 'SELECT' not in h else ' '.join(label.split())


def validate(lib, pages, *, complete=False):
    """Validate one proposed state, including all unchanged slots."""
    two = lib['model'] == '2K-FA'
    config = pages.get(CONFIG) or {}
    enabled = [k for k in MODES if config.get(k) == 'on']
    if len(enabled) > 1:
        raise Conflict('exclusive CONFIG modes: ' + ', '.join(enabled))
    ports = 6 if two or enabled else 4
    if complete and pages.keys() != set(lib['pages']) | {'MAIN'}:
        raise Conflict('incomplete SET snapshot')
    tun = next((v for p, v in pages.items() if phase(p) == 2), {}) or {}
    for page, values in pages.items():
        if page != 'MAIN' and page not in lib['pages']:
            raise Conflict('unknown page ' + page)
        stops = (lib['main'] if page == 'MAIN' else lib['pages'][page])['stops']
        allowed = {
            stop_key(st['help'], st['label']): set(st['values']) for st in stops if st['kind'] == 'cycle'
        }
        if phase(page) == 2:
            for port in range(5, ports + 1):
                allowed[f'SET ANTENNA {port} AS TUNABLE TYPE'] = {'Yes', 'No'}
        if phase(page) == 4 and not two and lib.get('power_slots') == 12:
            # First-series 1.3K exposes a fourth row in the rightmost column.
            for ordinal in ('1st', '2nd'):
                allowed[f'SET {ordinal} ANTENNA ON 4m BAND'] = set()
        expanded_rx = lib["build"] in (12,13,14,20,29,31,32,33,37) and enabled and phase(page)==3
        if expanded_rx:
            for port in (5,6):
                allowed[f'SET ANTENNA {port} AS RX-ONLY'] = {'Yes','No'}
        hidden = phase(page) == 3 and enabled and not two and not expanded_rx
        if complete:
            if hidden and values is not None:
                raise Conflict('RX ANT must be hidden')
            if not hidden and (values is None or values.keys() != allowed.keys()):
                raise Conflict('missing or unexpected fields on ' + page)
        if not values:
            continue
        for key, value in values.items():
            if key not in allowed:
                raise Conflict('unknown setting ' + key)
            if page == CONFIG:
                allowed[key] = {'on', 'off'}
            if phase(page) != 4 and value not in allowed[key]:
                raise Conflict(f'{value} unavailable for {key}')
        if phase(page) == 3:
            if hidden:
                raise Conflict('RX ANT is hidden by ' + enabled[0])
            if sum(v in ('Yes', 'RX Only') for v in values.values()) > 1:
                raise Conflict('only one RX-only port is allowed')
        if phase(page) != 4:
            continue
        used = set()
        for key, value in values.items():
            slot = SLOT.fullmatch(key)
            if not slot or not re.fullmatch('NO|[1-6]b?', value):
                raise Conflict(f'invalid assignment {key}: {value}')
            if value == 'NO':
                continue
            port = value[0]
            if int(port) > ports:
                raise Conflict(f'ANT{port} unavailable on {page}')
            band = slot[1]
            if (band, port) in used:
                raise Conflict(f'duplicate ANT{port} on {band}')
            used.add((band, port))
            if value.endswith('b') and tun.get(f'SET ANTENNA {port} AS TUNABLE TYPE') != 'No':
                raise Conflict(f'ANT{port} must be non-tunable for bypass')


def proposed(lib, current, changes):
    pages = {p: dict(v or {}) for p, v in current.items()}
    for (page, key), value in changes.items():
        if page not in pages:
            raise Conflict('unknown page ' + page)
        if key not in pages[page] and phase(page) not in (2, 3):
            raise Conflict('unknown setting ' + key)
        pages[page][key] = value
    config = pages.get(CONFIG, {})
    # Selecting a mode deselects an unrequested previous mode.
    if any(changes.get((CONFIG, k)) == 'on' for k in MODES):
        for k in MODES:
            if (CONFIG, k) not in changes:
                config[k] = 'off'
    if lib['model'] != '2K-FA':
        enabled = 'on' in config.values()
        for pg, vals in pages.items():
            if phase(pg) == 3 and enabled and lib["build"] not in (12,13,14,20,29,31,32,33,37) and not any(p == pg for p, k in changes):
                pages[pg] = {}
            if phase(pg) in (2,3) and not enabled:
                for key in list(vals):
                    if key.startswith(('SET ANTENNA 5 ', 'SET ANTENNA 6 ')) and (pg, key) not in changes:
                        del vals[key]
    validate(lib, pages)
