"""Random change/restore tests against the lab on every build, with a persistent virtual EEPROM."""

import json
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from engine import Conflict, Engine
from lab import LabDevice
from test_lab_lib import compare, options


class CountDevice(LabDevice):
    requests = 0

    def press(self, code):
        frame = super().press(code)
        self.requests += len(self.nv.history[-1]['writes'])
        return frame


def run(b):
    lib = json.loads(Path(f'lib/{b}.json').read_text(encoding='utf8'))
    cases = json.loads(Path('original_trials.json').read_text(encoding='utf8'))
    opts = options(lib)
    results = []
    for case in cases[b * 6 : b * 6 + 6]:
        seed = case['seed']
        rnd = random.Random(seed)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'ee.json'

            def engine(path=path):
                return Engine(CountDevice(b, path), lib, log=lambda *a: None)

            eng = engine()
            snap = eng.read()
            base = snap['pages']
            raw = path.read_bytes()
            ch = {(p, k): v for p, k, v in case['targets']}
            if '--random' in sys.argv:
                cands = [(p, k) for p, d in base.items() if d for k in d if len(opts.get((p, k), ())) > 1]
                ch = {}
                for p, k in rnd.sample(cands, min(len(cands), rnd.randint(1, 6))):
                    ch[p, k] = rnd.choice([v for v in opts[p, k] if v != base[p][k]])
            try:
                eng.apply(ch)
            except Conflict as exc:
                assert not eng.dev.requests and raw == path.read_bytes(), (seed, exc)
                result = 'Conflict'
            else:
                result = 'ok'
                for now in (eng.read()['pages'], engine().read()['pages']):
                    for (p, k), v in ch.items():
                        assert (now.get(p) or {}).get(k) == v, (seed, p, k, v, now.get(p))
            if '--random' not in sys.argv:
                assert result == case['expected'], (seed, result, case)
            assert not engine().restore(snap)['unverifiable']
            final = engine().read()['pages']
            assert base == final, (seed, compare(base, final))
            results.append(result)
    print(
        b,
        lib['firmware'],
        results.count('ok'),
        'applied',
        results.count('Conflict'),
        'refused',
        len(results),
        'verified',
        flush=True,
    )
    return results


if __name__ == '__main__':
    builds = [int(x) for x in sys.argv[1:] if x.isdigit()] or range(11)
    with ProcessPoolExecutor(5) as pool:
        results = [x for group in pool.map(run, builds) for x in group]
    print(len(results), 'verified,', results.count('Conflict'), 'zero-write conflicts')
