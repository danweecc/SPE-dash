"""Native menu regressions against Menu Lab 1.0.1. No EEPROM patching."""

import copy
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from engine import COMBINER, CONFIG, Conflict, Engine, Unavailable, phase
from lab import E, LabDevice
from planner import MODES


def run(build):
    lib = json.loads(Path(f'lib/{build}.json').read_text(encoding='utf8'))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'image.json'

        def restart():
            return Engine(LabDevice(build, path), lib, log=lambda *args: None)

        e = restart()
        a, b = e.scopes
        wide = not e.two and CONFIG in lib['pages']
        grid = next(p for p in lib['pages'] if phase(p) == 4)
        tun = next(p for p in lib['pages'] if phase(p) == 2)
        rx = next(p for p in lib['pages'] if phase(p) == 3)
        pages = e.read()['pages']
        keys = list(pages[grid])
        assert len(keys) == (30 if build == 24 else 33 if e.two else 24 if build in (9,11) else 22)
        slots = sorted(k for k in keys if ' ON 160m BAND' in k)
        t1 = next(iter(pages[tun]))
        r2 = next(k for k in pages[rx] if ' 2 ' in k)

        def assign(*ports):
            assert len(ports) == len(slots)
            e.apply({(grid, k): v for k, v in zip(slots, ports)})

        def row(side):
            e.select_scope(side)
            e.open_page(grid)
            label = E.rows(e.scr())[1].split('30 m:')[0]
            e.go_home()
            return label

        # Test an occupied cycle, then a bypass-only difference.
        normal = ('1', '2', '3') if e.two else ('1', '2')
        rotated = normal[1:] + normal[:1]
        assign(*normal)
        goal = e.read()
        original = row(a)
        assign(*rotated)
        assert row(a) != original
        e.restore(goal)
        e = restart()
        assert row(a) == original
        e.apply({(tun, t1): 'No', (grid, slots[0]): '1b'})
        goal = e.read()
        assert '1b' in row(a)
        e.apply({(grid, slots[0]): '1'})
        assert '1b' not in row(a)
        e.restore(goal)
        e = restart()
        assert '1b' in row(a)

        # Build distinct targets through the same public SET API.
        if wide:
            e.apply({(CONFIG, MODES[0]): 'on'})
            assign('5', '6')
        e.select_scope(b)
        policy = {(tun, t1): 'No', (rx, r2): 'Yes' if pages[rx][r2] == 'No' else 'RX Only'}
        if pages[rx][r2] != 'No':
            policy[rx, 'SET ANT 1 AS RX'] = 'RTX'
        e.apply(policy)
        assign(*(['2', '1b', '3'] if e.two else ['2', '1b']))
        expected = [row(a), row(b)]
        assert expected[0] != expected[1] and '1b' in expected[1]
        if e.two and CONFIG in lib["pages"]:
            e.select_scope(a)
            e.apply({(CONFIG, COMBINER): 'on'})
            try:
                e.read_all()
            except Unavailable:
                pass
            else:
                raise AssertionError('locked input accepted')
        target = e.read_all(allow_unlock=True)
        assert e.current_scope() == target['active']
        # A corrupted second scope must be refused before any bank or lock change.
        invalid = copy.deepcopy(target)
        del invalid['scopes'][b][grid][slots[0]]
        device = e.dev
        prior = path.read_bytes()
        count = device.keys
        try:
            e.restore_all(invalid, allow_unlock=True)
        except Conflict:
            pass
        else:
            raise AssertionError('incomplete scope accepted')
        assert count == device.keys and prior == path.read_bytes()
        if e.two and CONFIG in lib["pages"]:
            assert e._combiner()
            e.apply({(CONFIG, COMBINER): 'off'})
        e.select_scope(a)
        if wide:
            # Simulate an external menu change which normal preflight rejects.
            e.open_page(CONFIG)
            ring = e.walk()
            e.set_page(CONFIG, ring, {MODES[0]: 'off'})
            e.save_here(ring)
        else:
            assign(*rotated)
        e.select_scope(b)
        assign(*normal)
        e.apply({(tun, t1): 'Yes'})
        if wide:
            # This policy save in B must have erased hidden 5/6 in A.
            assert '5' not in row(a)
        if e.two and CONFIG in lib["pages"]:
            e.select_scope(a)
            e.apply({(CONFIG, COMBINER): 'on'})
        e = restart()
        result = e.restore_all(target, allow_unlock=True)
        assert result['verified_before_lock'] == (['2'] if e.two and CONFIG in lib['pages'] else [])
        assert e.current_scope() == target['active']
        e = restart()
        # These early 2K profiles start on input 1 after a cold boot. Re-select the
        # previously verified volatile input before comparing persistent data.
        if build in (24,26,27):
            e.select_scope(target['active'])
        assert e.read_all(allow_unlock=True) == target
        if e.two and CONFIG in lib["pages"]:
            assert e._combiner()
            e.apply({(CONFIG, COMBINER): 'off'})
        assert [row(a), row(b)] == expected
        if e.two and CONFIG in lib["pages"]:
            # With COMBINER off, also round-trip a backup starting on INPUT 2.
            open_target = e.read_all()
            assert open_target['active'] == '2'
            assign('3', '2', '1')
            e = restart()
            e.restore_all(open_target)
            assert e.current_scope() == '2'
            assert e.read_all() == open_target
        print(build, 'PASS', a, b, expected, flush=True)


if __name__ == '__main__':
    builds = list(map(int, sys.argv[1:])) or sorted(int(p.stem) for p in Path('lib').glob('*.json'))
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(run, builds))
