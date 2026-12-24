"""Device adapter: drives Daniel's SPE menu lab emulator like a real amp (press key -> LCD frame)."""

import json
import os
import sys
from functools import lru_cache

from screen import rows

LAB = os.environ.get('SPE_LAB', '/home/user/lab2')
sys.path.insert(0, LAB)
import emulator as E
from eeprom import EEPROM

KEYCH = {
    0x11: 's',
    0x10: '>',
    0x0F: '<',
    0x0C: 'd',
    0x0E: 'c',
    0x01: 'i',
    0x0A: 'x',
    0x02: '-',
    0x03: '+',
    0x09: 't',
    0x0D: 'o',
}


class LabDevice:
    def __init__(self, build, eeprom_path=None, *, series=None):
        self.series = series
        self.build = build
        self.path = eeprom_path
        self.nv = EEPROM(build, E.builds[build], eeprom_path)
        self.nv.guard_power = True
        options = {} if series is None else {'series': series}
        self.cpu, self.step, self.w = E.new(build, eeprom=self.nv, **options)
        self.frame = self.step('c')
        self.frame = self.step('c')
        self.frame = self.step('c')  # back home via CAT cycle
        self.nv.mark()
        self.keys = 0

    def press(self, code):
        self.frame = self.step(KEYCH[code])
        self.keys += 1
        return self.frame

    def after_store(self):
        """The lab has no timers, so STORING DATA never clears: restart from the saved virtual EEPROM."""
        assert self.path, 'after_store needs a persistent EEPROM file'
        keys = self.keys
        self.__init__(self.build, self.path, series=self.series)
        self.keys = keys
        return self.frame

    def firmware_profile(self):
        if hasattr(E, 'compatibility'):
            return E.compatibility(self.build, self.cpu)
        return None

    def cat_profile(self):
        return profile(self.build)

    def screen(self):
        return self.frame

    def writes(self):
        return self.nv.report()['changes']


def models():
    return [(i, b['model'], b['file']) for i, b in enumerate(E.builds)]


@lru_cache(None)
def profile(build):
    """Use this build's recorded choices for preflight. Recheck the live LCD at execution."""
    graph = json.loads((E.base / f'graph{build}.json').read_text(encoding='utf8'))

    def labels(name):
        return list(dict.fromkeys(frame[2] for frame in graph[name + ' INPUT 1']['frames']))

    option = None
    choices = []
    for heading, key in [('CAT MODE ON INPUT 1', 'mode'), ('CAT CABLE TYPE INPUT 1', 'cable')]:
        if heading in graph:
            option = key
            for _, raw, _ in graph[heading]['frames']:
                for line in rows(bytes.fromhex(raw)):
                    if line.strip().startswith('CAT ' + key.upper() + ':'):
                        value = line.split(':', 1)[1].strip()
                        if value not in choices:
                            choices.append(value)
    civ = 'SET CIV ADDRESS ON INPUT 1' in graph
    return {
        'interfaces': [x for x in labels('SET CAT INTERFACE ON') if x != 'EXIT'],
        'models': {name: labels(f'SET {name} MODEL ON') for name in ('YAESU', 'TEN-TEC')},
        'rates': list(map(int, labels('SET CAT BAUD-RATE ON'))),
        'option': option,
        'choices': choices,
        'confirm_none': 'Confirm NONE' in graph,
        'civ_max': (0xBF if E.builds[build]['model'].endswith('Taurus') else 0xAF) if civ else 0,
    }
