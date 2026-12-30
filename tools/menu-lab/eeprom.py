"""Sparse synthetic EEPROM. Virtual addresses and bytes only."""
import json, os, tempfile
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_RA

LOADERS = ['8ff4 9318 a174','8ff4 9318 a1ac','9240 9564 a3b8','8994 8c88 9ab4',
           '83b0 8548 8fb8','82fc 8518 8f88','9114 9438 a2bc','8ff4 9318 a1ac',
           '8ff4 9318 a1ac','7c00 7d84 8ba8','83b0 8548 8fb8']

# Native table reader, indexed by the same firmware profile as LOADERS.
ANTENNA_LOADERS = (0xa5dc, 0xa614, 0xa820, 0x9f1c, 0xcd2c, 0xce74,
                   0xa724, 0xa614, 0xa614, 0x8f48, 0xcd2c)

def diff(old,new):
    return {f'{k:05X}':[old.get(k,0),new.get(k,0)] for k in sorted(old.keys()|new.keys())
            if old.get(k,0)!=new.get(k,0)}

class EEPROM:
    def __init__(self,i,build,path=None):
        self.guard_power=False
        self.i=i
        self.meta=dict(format='SPE-virtual-1',build=i,file=build['file'],sha256=build['sha256'],default=0)
        self.path=Path(path) if path else None
        self.cells={0x7fff:8,0x8000:110} if i==24 else {0x7fff:8,0x8000:110,0x8001:110,0x8002:8}
        if self.path:
            if self.path.exists():
                self.original=self.path.read_bytes()
                doc=json.loads(self.original)
                cells=doc.pop('cells')
                self.cells={}
                if doc!=self.meta: raise ValueError('Wrong image or virtual EEPROM format')
                for k,v in cells.items():
                    n=int(k,16)
                    if not (0<=n<0x40000 and k==f'{n:05X}' and type(v)==int and 0<=v<=255):
                        raise ValueError('Invalid EEPROM byte')
                    if v:self.cells[n]=v
            else:
                self.original=self.encode()
                with self.path.open('xb') as f:f.write(self.original)
        self.mark()

    def encode(self):
        return json.dumps(dict(self.meta,cells={f'{k:05X}':v for k,v in sorted(self.cells.items())}),indent=2).encode()

    def save(self):
        if not self.path:return
        payload=self.encode()
        if self.path.read_bytes()!=self.original:raise RuntimeError('EEPROM changed externally. Reopen it.')
        if payload==self.original:return
        with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(payload)
        try:
            os.replace(temp,self.path)
            self.original=payload
        finally:temp.unlink(missing_ok=True)

    def mark(self):
        self.before=self.cells.copy()
        self.history=[]

    def report(self):
        changes=diff(self.before,self.cells)
        writes=[w for e in self.history for w in e['writes']]
        transitions=sum(w['old']!=w['new'] for w in writes)
        status=('incomplete' if any('error' in e for e in self.history) else
                'net change' if changes else 'changed then restored' if transitions else
                'same-value writes' if writes else
                'unresolved storage screen' if any('STORING DATA' in str(e.get('lcd')) for e in self.history)
                else 'no writes observed')
        return dict(self.meta,status=status,byte_requests=len(writes),transitions=transitions,
                    before={f'{k:05X}':v for k,v in self.before.items()},changes=changes,
                    after={f'{k:05X}':v for k,v in self.cells.items()},events=self.history)

    def export(self,path):
        with Path(path).open('x') as f:json.dump(self.report(),f,indent=2)

    def run(self,label,fn):
        old=self.cells.copy()
        event=dict(event=label,writes=[],reads=[])
        self.event=event
        try:
            result=fn()
            if isinstance(result,bytes):
                from emulator import rows,focus
                event.update(lcd=rows(result),focus=focus(result))
            if self.guard_power:
                addresses = range(0x809d,0x80d9) if self.i==24 else range(0x8200,0x8248)
                touched = [k for k in addresses
                           if self.cells.get(k,0)!=old.get(k,0)]
                if touched:
                    raise RuntimeError('Power table changed outside CAT/SET scope at '+
                                       ', '.join(f'{k:04X}' for k in touched)+
                                       '. Virtual key rolled back. Check firmware and series.')
            if event['writes']:self.save()
        except Exception as exc:
            self.cells=old
            event['error']=str(exc)
            self.history.append(event)
            raise
        self.history.append(event)
        return result

    def hook(self,cpu,i,a,call):
        if i!=self.i or a['sha256']!=self.meta['sha256']:raise ValueError('EEPROM build mismatch')
        writer=0x9d000000+a['writer']
        fill=0x9d000000+a["fill"] if a.get("fill") else (None if "fill" in a else writer+0xfc)
        reader=0x9d000000+a.get("reader",a["writer"]+0x218)
        def access(c,pc,*args):
            addr=c.reg_read(UC_MIPS_REG_A0)
            val=c.reg_read(UC_MIPS_REG_A1)
            site=f'{c.reg_read(UC_MIPS_REG_RA)-8:08X}'
            if addr>=0x40000:raise ValueError('Unmodelled EEPROM address')
            if pc==reader:
                v=self.cells.get(addr,0)
                c.mem_write(val&0x1fffffff,bytes([v]))
                self.event['reads'].append(dict(address=f'{addr:05X}',value=v,site=site))
                return
            if pc==fill and addr%64:raise ValueError('Unaligned page fill')
            for k in range(addr,addr+(64 if pc==fill else 1)):
                v=val&255
                self.event['writes'].append(dict(address=f'{k:05X}',old=self.cells.get(k,0),new=v,
                                                  site=site,kind='fill' if pc==fill else 'byte'))
                if v:self.cells[k]=v
                else:self.cells.pop(k,None)
        for pc in (reader,writer,fill):
            if pc is None:continue
            cpu.mem_write(pc&0x1fffffff,bytes.fromhex('0800e00321100000'))
            cpu.hook_add(UC_HOOK_CODE,access,begin=pc,end=pc)
        def load():
            for h in a.get("loaders") or [int(t,16) for t in LOADERS[i].split()]:
                call(h)
            # Standalone startup omits the PWM initialization. Restore the working pair.
            for addr,v in a['ram'].items():
                if v in (8,110):
                    cpu.mem_write(int(addr),bytes([self.cells.get(0x7fff+(v==110),0)]))

            # Both tables are needed even when editing only one bank/input.
            # The firmware can save both from a single TUN ANT or RX ANT page.
            for table in (0, 1):
                cpu.reg_write(UC_MIPS_REG_A0, table)
                call(a.get("antenna") or ANTENNA_LOADERS[i])
        self.run('load',load)

def profile(i):
    if i in (0,15,22,23):return 'CI-V editor · before SPE two-way cutover'
    if i in (1,2,7,8,16,17,18,19,36):return 'CI-V editor · SPE two-way generation'
    if i in (6,25,28,34,35):return 'CI-V editor · Taurus, cable behavior unverified'
    return 'ICOM opens baud rate directly'
