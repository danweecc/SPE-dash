"""Offline ATU experiments. Only verified firmware SAVE writes reach the panel EEPROM."""
import csv
import json
import struct
from collections import deque
from functools import lru_cache
from pathlib import Path
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_V0,
                                UC_MIPS_REG_SP, UC_MIPS_REG_RA, UC_MIPS_REG_PC)
from emulator import base, builds, EEPROM, new

B = 0x9D000000
# Frequency routine, input state, input GP displacement, assignment table,
# working record, TX flag, SWR hundredths (absent on four profiles).
PROFILES = [
    (0x16ac0,0x161c,0x7cc8,0xef4,1936,927,818),
    (0x1707c,0x163e,0x7ca8,0xf14,1968,952,834),
    (0x16f78,0x1630,0x7cb4,0xf08,1956,948,830),
    (0x15040,0x15d4,0x7d04,0xeac,1864,897,790),
    (0x12404,0x14fc,0x7d5c,0xe00,1748,831,None),
    (0x1248c,0x150c,0x7d58,0xe04,1752,831,None),
    (0x176a0,0x1646,0x7ca0,0xf1c,1976,966,844),
    (0x1707c,0x163e,0x7ca8,0xf14,1968,952,834),
    (0x1707c,0x163e,0x7ca8,0xf14,1968,952,834),
    (0x128d8,0x1548,0x7d50,0xe2c,1776,841,None),
    (0x123dc,0x14fc,0x7d5c,0xe00,1748,831,None)]
BANDS = ('160','80','40','30','20','17','15','12','10','6','60')
STEPS = ({-10:28,-5:30,-1:5,1:6,5:31,10:29},
         {-50:24,-10:26,-1:7,1:8,10:27,50:25})
LIMIT = (127,1023,1)
WEIGHTS = (2.5,5,10,20,40,80,164,328,660,1320)


def encode(value):
    if len(value)!=3 or any(type(v)!=int or not 0<=v<=n for v,n in zip(value,LIMIT)):
        raise ValueError('Invalid L, C or capacitor side')
    l,c,h = value
    return bytes([l,c&255,(c>>8)|(h<<6)])


def decode(data):
    l,c,h = data
    if l>127 or h&0xbc:
        raise ValueError('Unknown record bits at '+data.hex(' '))
    return l,c+256*(h&3),h>>6


def describe(value):
    l,c,h = value
    pf = sum(w for j,w in enumerate(WEIGHTS) if c&(1<<j))
    return f"{l*.05:.2f} µH   {pf:.1f} pF   {('Lo','Hi')[h]}    L {l:07b} ({l.bit_count()})   C {c:010b} ({c.bit_count()})"


def address(slot):
    g,ant,s = slot
    return 0x10000+g*0x8000+(ant*1024+3*s if s<256 else 0x2000+ant*2048+3*(s-256))


def raw(cells,slot):
    return bytes(cells.get(address(slot)+j,0) for j in range(3))


@lru_cache(maxsize=256)
def tree(field,start):
    # Breadth-first search includes saturation at each endpoint.
    parents = {start:None}
    q = deque([start])
    while q:
        x = q.popleft()
        for step,key in STEPS[field].items():
            y = min(LIMIT[field],max(0,x+step))
            if y not in parents:
                parents[y] = x,key
                q.append(y)
    return parents


def plan(old,target):
    encode(old)
    encode(target)
    keys = []
    for field in (0,1):
        y = target[field]
        if old[field]==y:
            continue
        parents = tree(field,old[field])
        path = []
        while y!=old[field]:
            y,key = parents[y]
            path.append(key)
        keys.extend(reversed(path))
    if old[2]!=target[2]:
        keys.append(15+target[2])
    return keys


class Lab:
    def __init__(self,nv):
        self.nv = nv
        self.i = i = nv.i
        if i >= len(PROFILES):
            raise ValueError("ATU replay is available for builds 0–10 only")
        self.a = a = builds[i]
        self.two = 'bank' not in a
        self.scopes = ('Input 1','Input 2') if self.two else ('Bank A','Bank B')
        self.freq,self.ix,self.gp,self.at,self.buf,self.tx,self.ratio = PROFILES[i]
        self.ranges = {}
        with (base/'atu-bands.csv').open() as f:
            for r in csv.DictReader(f):
                if r['firmware']==a['file'] and r['status']=='regular':
                    self.ranges[int(r['selector'])] = tuple(int(r[k]) for k in
                        ('index','band_id','first_kHz','last_kHz'))
        if len(self.ranges)!=154:
            raise ValueError('Incomplete frequency table')
        self.slots = [(g,ant,s) for g in range(2) for ant in range(1,7) for s in self.ranges]
        self.scratch = EEPROM(i,a)
        self.scratch.cells = nv.cells.copy()
        self.cpu,press,_ = new(i,eeprom=self.scratch)
        # Manual replay needs the adjustment-enabled fixture on June 2026 Taurus.
        # Keep the menu identification seed and persistent EEPROM unchanged.
        if i == 6:
            self.cpu.mem_write(424, bytes([0]))
        press('s>>s' if i==9 else 's>>>s')
        self.state = self.cpu.context_save()
        self.ram = bytes(self.cpu.mem_read(0,65536))
        self.slot = None

    def run(self,start,end=0x2ff00):
        c = self.cpu
        c.reg_write(UC_MIPS_REG_SP,0xa000f000)
        c.reg_write(UC_MIPS_REG_RA,B+end)
        c.emu_start(B+start,B+end,count=500000)
        if c.reg_read(UC_MIPS_REG_PC) not in (B+end,B+self.a['end']-4):
            raise RuntimeError(hex(c.reg_read(UC_MIPS_REG_PC)))

    def event(self,code):
        self.cpu.reg_write(UC_MIPS_REG_V0,code)
        self.run(self.a['start'],self.a['end'])

    def working(self):
        b = self.buf
        return (self.cpu.mem_read(b+2,1)[0],
                *struct.unpack('<HB',self.cpu.mem_read(b+6,3)))

    def lookup(self,khz):
        for s,(_,_,lo,hi) in self.ranges.items():
            if lo<=khz<=hi:
                return s
        raise ValueError('Frequency outside the independent ATU ranges')

    def select(self,slot,khz=None):
        self.slot = None
        g,ant,s = slot
        idx,band,lo,hi = self.ranges[s]
        if khz is None:
            khz = (lo+hi)//2
        if g not in (0,1) or not 1<=ant<=6 or not lo<=khz<=hi:
            raise ValueError('Invalid selection')
        c = self.cpu
        c.context_restore(self.state)
        c.mem_write(0,self.ram)
        if self.two:
            c.mem_write(0x8170-(0x7d55 if self.i==5 else 0x7d59),b'\x3f')
        else:
            c.mem_write(self.a['bank'],bytes([g]))
        c.mem_write(0x8170-self.gp,bytes([g if self.two else 0]))
        ix = self.ix+(20*g if self.two else 0)
        c.mem_write(ix,b'\xff\xff')
        c.reg_write(UC_MIPS_REG_A0,khz)
        self.scratch.mark()
        self.scratch.run('frequency',lambda:self.run(self.freq))
        if struct.unpack('<H4xH',c.mem_read(ix,8))!=(idx,s):
            raise RuntimeError('Firmware selector mismatch')
        c.mem_write(self.at+2*(g*(11 if self.two else 12)+band),bytes([ant,0]))
        self.scratch.run('recall',lambda:self.event(4))
        if any(e['writes'] for e in self.scratch.history):
            raise RuntimeError('Unexpected writes during selection')
        if self.working()!=decode(raw(self.scratch.cells,slot)):
            raise RuntimeError(f'Recall mismatch for {slot}: {self.working()}')
        # Event 4 runs outside the usual menu loop. Restore the edit flag
        # from the MANUAL TUNE snapshot before dispatching subsequent keys.
        if not self.two:
            flag = {6:0x1a8,9:0x192}.get(self.i,0x1a4)
            c.mem_write(flag,self.ram[flag:flag+1])
        self.slot = slot
        self.khz = khz
        self.keys = []

    def adjust(self,key):
        if self.slot is None:
            raise ValueError('Select a valid record first')
        expected = list(self.working())
        if key in (15,16):
            expected[2] = key-15
        else:
            for field,steps in enumerate(STEPS):
                if key in steps.values():
                    delta = next(d for d,k in steps.items() if k==key)
                    expected[field] = min(LIMIT[field],max(0,expected[field]+delta))
                    break
            else:
                raise ValueError('Invalid key')
        self.scratch.run(f'key {key:02X}',lambda:self.event(256+key))
        if self.scratch.history[-1]['writes'] or self.working()!=tuple(expected):
            self.slot = None
            raise RuntimeError('Unexpected adjustment result')
        self.keys.append(key)

    def save(self,tx,ratio):
        if self.slot is None or not 0<=ratio<=65535:
            raise ValueError('Select a record and use SWR hundredths in 0–65535')
        slot = self.slot
        target = self.working()
        addr = address(slot)
        c = self.cpu
        if tx:
            c.mem_write(0x1f805a20,struct.pack('<I',0x40000001 + (slot[0] if self.two else 0)))
            c.reg_write(UC_MIPS_REG_A1,0xbf800000)
            end = 0x22b4 if self.i in (0,3) else 0x227c if self.i==9 else (0x21e4 if slot[0] else 0x21e8) if self.two else 0x2234
            self.scratch.run('virtual TX',lambda:self.run(0x2024,end))
            if self.scratch.history[-1]['writes']:
                raise RuntimeError('Unexpected TX writes')
        if c.mem_read(self.tx,1)[0]!=int(tx):
            raise RuntimeError('TX simulation mismatch')
        if self.ratio is not None:
            c.mem_write(self.ratio,struct.pack('<H',ratio))
        self.scratch.run('TUNE',lambda:self.event(0x109))
        writes = self.scratch.history[-1]['writes']
        keys = self.keys.copy()
        if writes:
            actual = {int(w['address'],16):w['new'] for w in writes}
            if not tx or len(writes)!=3 or actual!=dict(enumerate(encode(target),addr)):
                raise RuntimeError(f'Unexpected SAVE writes for {slot}: {actual}')
        self.select(slot,self.khz)
        if writes and self.working()!=target:
            raise RuntimeError('SAVE verification failed')
        return dict(event=f'ATU {addr:05X}',keys=keys,tx=tx,ratio=ratio,writes=writes,reads=[])

    def publish(self,events):
        # Check the entire staged image and persist once, even for a full restore.
        cells = self.nv.cells.copy()
        for e in events:
            for w in e['writes']:
                k = int(w['address'],16)
                if cells.get(k,0)!=w['old']:
                    raise RuntimeError('EEPROM changed during experiment')
                if w['new']:
                    cells[k] = w['new']
                else:
                    cells.pop(k,None)
        if cells!=self.scratch.cells:
            raise RuntimeError('Unexpected changes outside verified records')
        old = self.nv.cells
        self.nv.cells = cells
        try:
            self.nv.save()
        except Exception:
            self.nv.cells = old
            raise
        self.nv.history.extend(events)

    def export(self,path):
        doc = dict(format='SPE-ATU-1',profile=self.nv.meta,
                   records=[[*slot,*decode(raw(self.nv.cells,slot))] for slot in self.slots])
        with Path(path).open('x',encoding='utf8') as f:
            json.dump(doc,f)

    def load(self,path):
        doc = json.loads(Path(path).read_text(encoding='utf8'))
        if doc['format']!='SPE-ATU-1' or doc['profile']!=self.nv.meta:
            raise ValueError('Wrong ATU format or firmware profile')
        result = {}
        allowed = set(self.slots)
        for row in doc['records']:
            if not isinstance(row,list) or len(row)!=6 or any(type(x)!=int for x in row):
                raise ValueError('Invalid ATU row')
            slot = tuple(row[:3])
            if slot not in allowed or slot in result:
                raise ValueError('Unknown or duplicate ATU slot')
            encode(row[3:])
            result[slot] = tuple(row[3:])
        if not result:
            raise ValueError('Empty backup')
        return result

    def simulate(self,targets):
        """Yield verified changes on this isolated CPU. Caller may discard or publish."""
        for slot,target in targets.items():
            old = decode(raw(self.scratch.cells,slot))
            if old==target:
                continue
            self.select(slot)
            for key in plan(old,target):
                self.adjust(key)
            if self.working()!=target:
                raise RuntimeError('Adjustment plan missed target')
            event = self.save(True,0)
            if not event['writes']:
                raise RuntimeError('Firmware rejected simulated SAVE')
            yield event
