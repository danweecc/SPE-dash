"""Device adapter: drives Daniel's SPE menu lab emulator like a real amp (press key -> LCD frame)."""
import sys, os
LAB = os.environ.get('SPE_LAB', '/home/user/lab3')
sys.path.insert(0, LAB)
import emulator as E
from eeprom import EEPROM

KEYCH = {0x11: 's', 0x10: '>', 0x0f: '<', 0x0c: 'd', 0x0e: 'c', 0x01: 'i', 0x0a: 'x', 0x02: '-', 0x03: '+', 0x09: 't', 0x0d: 'o'}

class LabDevice:
    def __init__(self, build, eeprom_path=None):
        self.build = build; self.path = eeprom_path
        self.nv = EEPROM(build, E.builds[build], eeprom_path)
        self.cpu, self.step, self.w = E.new(build, eeprom=self.nv)
        self.frame = self.step('c'); self.frame = self.step('c'); self.frame = self.step('c')  # back home via CAT cycle
        self.nv.mark()
        self.keys = 0
    def press(self, code):
        self.frame = self.step(KEYCH[code]); self.keys += 1
        return self.frame
    def after_store(self):
        """The lab has no timers, so STORING DATA never clears: restart from the saved virtual EEPROM."""
        assert self.path, 'after_store needs a persistent EEPROM file'
        keys = self.keys
        self.__init__(self.build, self.path); self.keys = keys
        return self.frame
    def screen(self):
        return self.frame
    def writes(self):
        return self.nv.report()['changes']

def models():
    return [(i, b['model'], b['file']) for i, b in enumerate(E.builds)]
