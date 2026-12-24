"""Active CAT settings for both inputs. Only the LCD and front-panel keys are used."""

import re

from planner import COMBINER, CONFIG, Abort, Conflict
from screen import rows, title

SET, RIGHT, LEFT, DISPLAY, CAT, INPUT = 0x11, 0x10, 0x0F, 0x0C, 0x0E, 0x01
SIDES = ('1', '2')
MODE_RADIOS = {'KENWOOD', 'YAESU', 'TEN-TEC', 'ELECRAFT'}


def parse_report(frame, profile):
    if title(frame) not in ('CAT SETTING REPORT', 'CAT SETTINGS REPORT'):
        raise Abort('expected CAT report')
    lines = rows(frame)
    inputs = {}
    for n, side in enumerate(SIDES):
        heading, cat, model, rate = [line[20 * n : 20 * (n + 1)].strip() for line in lines[1:5]]
        if heading != 'INPUT ' + side or not cat.startswith('CAT : '):
            raise Abort('invalid CAT report column ' + side)
        radio = cat[6:].strip()
        if not rate:
            if radio == 'NONE' and not model:
                inputs[side] = {'interface': 'NONE'}
            elif radio == 'YAESU' and model == 'TYPE:' and 'BAND DATA' in profile['interfaces']:
                inputs[side] = {'interface': 'BAND DATA'}
            elif radio == 'YAESU' and model == 'TYPE: BAND-DATA':
                inputs[side] = {'interface': 'YAESU', 'model': 'BAND-DATA'}
            else:
                raise Abort(f'unknown nonserial CAT report: {cat} {model}')
            continue
        if not model.startswith('TYPE: ') or not re.fullmatch(r'RATE: \d+', rate):
            raise Abort('missing CAT model or baud rate on INPUT ' + side)
        inputs[side] = {'interface': radio, 'model': model[6:].strip(), 'baud': int(rate[6:])}
    return inputs


def validate_cat(lib, profile, snap):
    if not isinstance(snap, dict) or any(snap.get(k) != lib[k] for k in ('model', 'firmware')):
        raise Conflict('wrong CAT model or firmware')
    if (
        snap.get('active_input') not in SIDES
        or not isinstance(snap.get('inputs'), dict)
        or set(snap['inputs']) != set(SIDES)
    ):
        raise Conflict('expected CAT settings for both inputs')
    for side, x in snap['inputs'].items():
        radio = x.get('interface') if isinstance(x, dict) else None
        if radio not in profile['interfaces']:
            raise Conflict(f'unknown interface on INPUT {side}: {radio}')
        fields = {'interface'}
        if radio not in ('NONE', 'BAND DATA'):
            fields.add('model')
            model = x.get('model')
            if model not in profile['models'].get(radio, ('ALL',)):
                raise Conflict(f'invalid {radio} model {model}')
            if model != 'BAND-DATA':
                fields.add('baud')
                if type(x.get('baud')) is not int or x['baud'] not in profile['rates']:
                    raise Conflict('invalid CAT baud on INPUT ' + side)
                if radio in MODE_RADIOS and profile['option']:
                    option = profile['option']
                    fields.add(option)
                    if x.get(option) not in profile['choices']:
                        raise Conflict('invalid CAT ' + option + ' on INPUT ' + side)
            if radio == 'ICOM' and profile['civ_max']:
                fields.add('civ')
                val = x.get('civ')
                if val != 'DISABLED' and not (
                    isinstance(val, str)
                    and re.fullmatch('[0-9A-F]{2}h', val)
                    and int(val[:2], 16) <= profile['civ_max']
                ):
                    raise Conflict('invalid CI-V address on INPUT ' + side)
        if set(x) != fields:
            raise Conflict(f'wrong CAT fields on INPUT {side}: {set(x) ^ fields}')


class Cat:
    def __init__(self, engine):
        self.e = engine
        if engine.dev.build != engine.lib['build']:
            raise Conflict('wrong Menu Lab profile for CAT settings')
        self.profile = engine.dev.cat_profile()
        self.key = engine.key
        self.scr = engine.scr

    def expect(self, heading):
        if title(self.scr()) != heading:
            raise Abort(f'expected {heading}, got {title(self.scr())}')

    def select(self, side=None, stay=False):
        """Bank and INPUT are independent. Read the SET title after every switch."""
        self.e.go_home()
        self.key(SET)
        match = re.fullmatch(r'SETUP OPTIONS vs. INPUT ([12])', title(self.scr()))
        if not match:
            raise Abort('cannot identify INPUT')
        actual = match[1]
        if side and actual != side:
            self.key(DISPLAY)
            self.expect('HOME')
            self.key(INPUT)
            self.key(SET)
            self.expect('SETUP OPTIONS vs. INPUT ' + side)
            actual = side
        if self.e.two:
            self.e.scope = actual
        if not stay:
            self.key(DISPLAY)
            self.expect('HOME')
        return actual

    def choose(self, heading, label):
        seen = set()
        for _ in range(40):
            self.expect(heading)
            current = self.e.here()[0][2]
            if current == label:
                self.key(SET)
                return
            if current in seen:
                break
            seen.add(current)
            self.key(RIGHT)
        raise Abort(f'{label} missing from {heading}')

    def enter(self, side, x):
        self.select(side, stay=True)
        self.choose('SETUP OPTIONS vs. INPUT ' + side, 'CAT')
        radio = x['interface']
        self.choose('SET CAT INTERFACE ON INPUT ' + side, radio)
        if radio in self.profile['models']:
            self.choose(f'SET {radio} MODEL ON INPUT {side}', x['model'])

    def address(self, side):
        self.expect('SET CIV ADDRESS ON INPUT ' + side)
        m = re.fullmatch(r'CI-V ADDRESS:\s*([0-9A-F]{2}h|DISABLED)', rows(self.scr())[3].strip())
        if not m:
            raise Abort('unexpected CI-V display')
        return m[1]

    def option(self, side):
        name = self.profile['option']
        self.expect(('CAT MODE ON INPUT ' if name == 'mode' else 'CAT CABLE TYPE INPUT ') + side)
        prefix = 'CAT ' + name.upper() + ':'
        for line in rows(self.scr())[1:5]:
            if line.strip().startswith(prefix):
                value = line.split(':', 1)[1].strip()
                if value in self.profile['choices']:
                    return value
        raise Abort('unrecognized CAT option')

    def read(self):
        active = self.select()
        inputs = parse_report(self.key(CAT), self.profile)
        self.key(CAT)
        self.key(CAT)
        self.expect('HOME')
        for side, x in inputs.items():
            radio = x['interface']
            civ = radio == 'ICOM' and self.profile['civ_max']
            opt = self.profile['option'] if radio in MODE_RADIOS and 'baud' in x else None
            if not (civ or opt):
                continue
            # Only enter branches whose next screen is a preview, never NONE
            # or BAND DATA. SET in the address editor commits immediately.
            self.enter(side, x)
            if civ:
                x['civ'] = self.address(side)
            if opt:
                x[opt] = self.option(side)
            self.key(DISPLAY)
            self.expect('HOME')
        self.select(active)
        snap = {
            'model': self.e.lib['model'],
            'firmware_profile': self.e._profile(),
            'firmware': self.e.lib['firmware'],
            'active_input': active,
            'inputs': inputs,
        }
        validate_cat(self.e.lib, self.profile, snap)
        return snap

    def preflight(self, snap):
        validate_cat(self.e.lib, self.profile, snap)
        self.e._check_profile(snap)
        # The lab's uninitialized 00h cannot be dialled back from a real address.
        zeros = [side for side, x in snap['inputs'].items() if x.get('civ') == '00h']
        if zeros:
            active = self.select()
            for side in zeros:
                self.enter(side, {'interface': 'ICOM'})
                observed = self.address(side)
                self.key(DISPLAY)
                if observed != '00h':
                    self.select(active)
                    raise Conflict(f'INPUT {side}: 00h cannot be restored from {observed}')
            self.select(active)

    def set_address(self, side, target):
        current = self.address(side)
        if current != target:
            if target == '00h':
                raise Conflict('00h is not selectable')
            self.key(INPUT)
            if self.address(side) != 'DISABLED':
                raise Abort('INPUT did not disable CI-V')
            if target != 'DISABLED':
                limit = self.profile['civ_max']
                number = int(target[:2], 16)
                backwards = number > limit + 1 - number
                for j in range(1, (limit + 1 - number if backwards else number) + 1):
                    self.key(LEFT if backwards else RIGHT)
                    if self.address(side) != f'{limit + 1 - j if backwards else j:02X}h':
                        raise Abort('CI-V step failed')
        if self.address(side) != target:
            raise Abort('wrong CI-V preview')
        self.key(SET)

    def write(self, side, x):
        self.enter(side, x)
        if x['interface'] == 'NONE' and self.profile['confirm_none']:
            if "'NONE' IS SELECTED" not in title(self.scr()) or self.e.here()[0][2] != 'NO [*]':
                raise Abort('unexpected NONE confirmation')
            self.key(RIGHT)
            if self.e.here()[0][2] != 'YES [ ]':
                raise Abort('expected YES')
            self.key(SET)
            if self.e.here()[0][2] != 'YES [*]':
                raise Abort('YES not selected')
            self.key(RIGHT)
            if self.e.here()[0][2] != 'SAVE':
                raise Abort('expected SAVE')
            self.key(SET)
        if 'civ' in x:
            self.set_address(side, x['civ'])
        opt = self.profile['option']
        if opt and opt in x:
            if self.option(side) != x[opt]:
                self.key(RIGHT)
                if self.e.here()[0][2] != 'CAT ' + opt.upper() + ':':
                    raise Abort('wrong mode focus')
                self.key(SET)
                if self.option(side) != x[opt]:
                    raise Abort('mode change failed')
                self.key(RIGHT)
            if self.e.here()[0][2] != 'SAVE':
                raise Abort('mode SAVE not selected')
            self.key(SET)
        if 'baud' in x:
            self.expect('SET CAT BAUD-RATE ON INPUT ' + side)
            screen = rows(self.scr())
            if screen[1][:20].strip() != 'CAT : ' + x['interface']:
                raise Abort('different interface on the CAT rate page')
            if 'civ' in x and screen[3][:20].strip() != 'ADDRESS: ' + x['civ']:
                raise Abort('CI-V confirmation mismatch before baud save')
            self.choose('SET CAT BAUD-RATE ON INPUT ' + side, str(x['baud']))
        if 'STORING DATA' in ''.join(rows(self.scr())):
            self.e.go_home()
        elif x['interface'] == 'NONE' and self.profile['confirm_none'] and title(self.scr()) == 'HOME':
            # Confirm NONE returns directly home. In the Taurus emulator the
            # next report can show stale menu labels until the saved image reloads.
            self.e.dev.after_store()
            self.expect('HOME')
        else:
            raise Abort('CAT save did not finish')

    def restore(self, snap, allow_unlock=False):
        self.preflight(snap)
        current = self.read()
        changed = [s for s in SIDES if snap['inputs'][s] != current['inputs'][s]]
        locked = self.e.two and self.e._combiner()
        if locked and snap['active_input'] == '2':
            raise Conflict('INPUT 2 cannot remain active with COMBINER')
        unlock = locked and '2' in changed
        if unlock:
            if not allow_unlock:
                raise Conflict('temporarily disabling COMBINER requires allow_unlock')
            self.e._apply({(CONFIG, COMBINER): 'off'})
            if self.e._combiner():
                raise Abort('COMBINER still active')
        try:
            for side in changed:
                self.write(side, snap['inputs'][side])
                if self.read()['inputs'][side] != snap['inputs'][side]:
                    raise Abort('CAT readback failed on INPUT ' + side)
            self.select(snap['active_input'])
            checked = self.read()
            if 'firmware_profile' not in snap:
                checked.pop('firmware_profile', None)
            if checked != snap:
                raise Abort('CAT verification failed after restore')
        finally:
            if unlock:
                self.e.select_scope('1')
                self.e._apply({(CONFIG, COMBINER): 'on'})
                if not self.e._combiner():
                    raise Abort('COMBINER failed to relock')
        return {'changed': changed, 'verified': list(SIDES)}
