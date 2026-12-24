"""Exercise active CAT profiles on both inputs, using native keys and disk reloads."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from engine import COMBINER, CONFIG, Conflict, Engine
from test_lab import CountDevice


def run(build):
    lib = json.loads(Path(f'lib/{build}.json').read_text(encoding='utf8'))
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'cat.json'

        def start():
            return Engine(CountDevice(build, path), lib)

        e = start()
        p = e.dev.cat_profile()
        original = e.read_cat()
        assert not e.dev.requests

        def radio(name, baud=9600, model='ALL', opt=0, civ='DISABLED'):
            x = {'interface': name}
            if name in ('NONE', 'BAND DATA'):
                return x
            x['model'] = model
            if model == 'BAND-DATA':
                return x
            x['baud'] = baud
            if name == 'ICOM' and p['civ_max']:
                x['civ'] = civ
            if p['option'] and name in ('YAESU', 'TEN-TEC', 'ELECRAFT', 'KENWOOD'):
                x[p['option']] = p['choices'][opt]
            return x

        def target(one, two):
            return dict(original, inputs={'1': one, '2': two})

        def verify(want):
            dev = start()
            got = dev.read_cat()
            assert got == want, (build, want, got)
            assert dev.dev.requests == 0

        def change(want):
            dev = start()
            try:
                dev.restore_cat(want)
            except Exception:
                print('ERROR', build, want, flush=True)
                raise
            verify(want)

        def reject(want):
            dev = start()
            raw = path.read_bytes()
            try:
                dev.restore_cat(want)
            except Conflict:
                pass
            else:
                raise AssertionError(('accepted', want))
            assert dev.dev.requests == 0 and path.read_bytes() == raw

        # Cover every model and interface on each input with different rates.
        # Check the active input on the live engine before a lab restart,
        # which intentionally resets the transient INPUT selector.
        other = dict(original, active_input='2')
        e.restore_cat(other)
        assert e.read_cat() == other and not e.dev.requests
        e.restore_cat(original)
        choices = []
        for name in p['interfaces']:
            for model in p['models'].get(name, ['ALL']):
                j = len(choices)
                choices.append(radio(name, p['rates'][j % len(p['rates'])], model, j % 2))
        for j, x in enumerate(choices):
            change(target(x, choices[j - 1]))
        assert {x['baud'] for x in choices if 'baud' in x} == set(p['rates'])
        icom = target(radio('ICOM', 19200, civ='94h'), radio('ICOM', 115200))
        change(icom)
        if p['civ_max']:
            reject(original)
            reject(target(radio('NONE'), radio('ICOM', civ=f'{p["civ_max"] + 1:02X}h')))
            change(target(radio('ICOM'), radio('ICOM', 2400, civ=f'{p["civ_max"]:02X}h')))
            change(target(radio('ICOM', 4800, civ='01h'), radio('ICOM', 38400, civ='A2h')))
        else:
            reject(target(radio('NONE'), dict(radio('ICOM'), civ='94h')))
        reject(target(radio('KENWOOD'), radio('YAESU', model='UNKNOWN')))
        reject(target(radio('KENWOOD'), radio('ICOM', 12345)))
        # Same interface, different models and options. Take a real backup.
        pair = target(radio('YAESU', 57600, 'FT1000 MP3', 1), radio('TEN-TEC', 4800, 'JUPITER'))
        change(pair)
        saved = start().read_cat()
        change(target(radio('YAESU', 1200, 'FT817/847'), radio('TEN-TEC', 2400, 'ORION I/II', 1)))
        change(saved)
        e = start()
        assert not e.restore_cat(saved)['changed'] and not e.dev.requests
        change(icom)
        # For a one-input change verify that the other input is skipped.
        one = target(pair['inputs']['1'], icom['inputs']['2'])
        assert start().restore_cat(one)['changed'] == ['1']
        verify(one)
        change(saved)
        if e.two and CONFIG in lib["pages"]:
            start().apply({(CONFIG, COMBINER): 'on'})
            reject(icom)
            start().restore_cat(icom, allow_unlock=True)
            assert start()._combiner()
            verify(icom)
        # Combined restore must recover CAT as well as SET with both selectors.
        baseline = start().read_all(allow_unlock=True)
        start().restore_cat(pair if e.two else icom, allow_unlock=True)
        start().apply({('MAIN', 'KEYBOARD BEEP On/Off'): 'On'})
        start().restore_all(baseline, allow_unlock=True)
        assert start().read_all(allow_unlock=True) == baseline
        print(build, lib['firmware'], len(choices), 'choices per input PASS', flush=True)


if __name__ == '__main__':
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(run, list(map(int, sys.argv[1:])) or sorted(int(p.stem) for p in Path('lib').glob('*.json'))))
