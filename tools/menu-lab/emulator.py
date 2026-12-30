"""Offline SPE menu emulator with optional virtual EEPROM."""
from eeprom import EEPROM
from hardware import apply_series, compatibility
import os, argparse, hashlib, json, zipfile
from pathlib import Path
from unicorn import Uc,UC_ARCH_MIPS,UC_MODE_MIPS32,UC_HOOK_CODE
from unicorn.mips_const import UC_MIPS_REG_S2,UC_MIPS_REG_GP,UC_MIPS_REG_RA,UC_MIPS_REG_SP,UC_MIPS_REG_PC,UC_MIPS_REG_V0,UC_MIPS_REG_A0
base=Path(__file__).resolve().parent
VERSION=(base/'VERSION').read_text().strip()
builds=json.loads((base/'builds.json').read_text())
def firmware(a,archive=None):
 if archive is None:
  local=base/'firmware'/a['file']
  if local.is_file():return local.read_bytes()
  folder=os.environ.get('SPE_MENU_FIRMWARE')
  if folder:
   for candidate in Path(folder).rglob(a['file']):
    if candidate.is_file() and candidate.name==a['file']:
     data=candidate.read_bytes()
     if hashlib.sha256(data).hexdigest()==a['sha256']:return data
  archive=base/'SPE-firmware-reference.zip'
  if not archive.is_file():raise FileNotFoundError(f"Place {a['file']} in {base/'firmware'} or select a 1K-FA behavioral profile.")
 with zipfile.ZipFile(archive) as z:return z.read(a['path'])

def available(i):
 try:return hashlib.sha256(firmware(builds[i])).hexdigest()==builds[i]['sha256']
 except (OSError,KeyError,zipfile.BadZipFile):return False
events={'s':17,'>':16,'<':15,'d':12,'c':14,'i':1,'l':5,'L':6,'t':9,'C':8,'k':7}
events.update({'-':2,'+':3,'a':4,'x':10,'o':13})
def new(i,archive=None,bank_b=False,eeprom=None,*,series=None):
 a=builds[i]
 b=firmware(a,archive)
 if hashlib.sha256(b).hexdigest()!=a['sha256']:raise ValueError('Unrecognized image')
 cpu=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32)
 cpu.mem_map(0x1d000000,0x30000)
 for j in range(4,len(b)-6,4101):
  page=int.from_bytes(b[j:j+2],'big');block=b[j+2:j+4098]
  if sum(block)!=int.from_bytes(b[j+4098:j+4101],'little'):raise ValueError('Bad page sum')
  if page<48:cpu.mem_write(0x1d000000+4096*page,block)
 cpu.mem_map(0,65536);cpu.mem_map(0x1f800000,0x100000)
 cpu.reg_write(UC_MIPS_REG_GP,0xa0008170)
 for addr,value in a['ram'].items():cpu.mem_write(int(addr),bytes([value]))
 if series is not None:apply_series(cpu,i,series)
 if bank_b:
  if 'bank' not in a:raise ValueError('No bank selector')
  cpu.mem_write(a['bank'],bytes([1]))
 for addr in a['stubs']:cpu.mem_write(0x1d000000+addr,bytes.fromhex('0800e00321100000'))
 w=[]
 def log(c,*args):w.append(c.reg_read(UC_MIPS_REG_A0))
 cpu.hook_add(UC_HOOK_CODE,log,begin=0x9d000000+a['writer'],end=0x9d000000+a['writer'])
 boundary=0x9d000000+a['end']-4
 cpu.hook_add(UC_HOOK_CODE,lambda c,*args:c.emu_stop(),begin=boundary,end=boundary)
 def call(start,end=0x2ff00):
  cpu.reg_write(UC_MIPS_REG_RA,0x9d000000+end);cpu.reg_write(UC_MIPS_REG_SP,0xa000f000)
  cpu.emu_start(0x9d000000+start,0x9d000000+end,count=350000)
  if cpu.reg_read(UC_MIPS_REG_PC) not in (0x9d000000+end,boundary):raise RuntimeError('Peripheral or unmodelled state at '+hex(cpu.reg_read(UC_MIPS_REG_PC)))
 def keys(seq):
  w.clear()
  for s in seq:
   # February 2019 prepares this bank pointer at 0x15974 before polling keys.
   if i==37:cpu.reg_write(UC_MIPS_REG_S2,cpu.reg_read(UC_MIPS_REG_GP)-0x7e14)
   cpu.reg_write(UC_MIPS_REG_V0,0x100+events[s]);call(a['start'],a['end'])
  call(a['lcd'])
  raw=bytes(cpu.mem_read(a['output'],371))
  if raw[:8]!=bytes.fromhex('aaaaaa6a0195fe01') or sum(raw[7:369])%65536!=int.from_bytes(raw[-2:],'little'):raise ValueError('Bad LCD packet')
  return raw
 if eeprom is None:return cpu,keys,w
 eeprom.hook(cpu,i,a,call)
 if bank_b:cpu.mem_write(a['bank'],bytes([1]))
 def step(seq):
  if not seq:raise ValueError('Missing event')
  for ch in seq:
   state=cpu.context_save()
   ram=bytes(cpu.mem_read(0,65536))
   io=bytes(cpu.mem_read(0x1f800000,0x100000))
   try:b=eeprom.run(ch,lambda:keys(ch))
   except Exception:
    cpu.context_restore(state)
    cpu.mem_write(0,ram)
    cpu.mem_write(0x1f800000,io)
    raise
  return b
 return cpu,step,w
def rows(b):return [''.join(chr(c+32)if c<95 else {174:'*',170:'°'}.get(c,' ')for c in b[j:j+40]).rstrip()for j in range(9,329,40)]
def focus(b):return '/'.join(''.join(c for j,c in enumerate(r) if b[329+j]&1<<i).strip()for i,r in enumerate(rows(b))if any(t&1<<i for t in b[329:369])).strip('/')
def desc(b):
 r=rows(b);return (r[0].strip() or r[1].strip() or r[2].strip())+'|'+focus(b)
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--version',action='version',version='SPE Menu Lab '+VERSION)
 ap.add_argument('--archive',type=Path)
 ap.add_argument('--build',type=int,choices=range(len(builds)),default=7)
 ap.add_argument('--bank-b',action='store_true')
 ap.add_argument('--series',type=int,choices=[1,2,3],help='Synthetic hardware series for supported V3 or June 2K profiles')
 ap.add_argument('--list',action='store_true')
 ap.add_argument('--eeprom',type=Path,help='Open or create a build-specific virtual image')
 ap.add_argument('--report',type=Path,help='New JSON audit file (enables virtual EEPROM)')
 ap.add_argument('--keys',help='Sequence of offline button events')
 ap.add_argument('--out',type=Path,help='New directory to receive LCD packets')
 args=ap.parse_args()
 if args.list:
  for i,d in enumerate(builds):print(i,d['model'],d['file'])
  raise SystemExit
 if args.out:args.out.mkdir(parents=True,exist_ok=False)
 print(builds[args.build]['file'],'OFFLINE   s SET, < > arrows, c CAT, d DISPLAY, i INPUT, l L inductance -/+, k C capacitance -/+, t TUNE, - + BAND, a ANT, o OPERATE, x OFF (saves), r reset, q quit')
 nv=EEPROM(args.build,builds[args.build],args.eeprom) if args.eeprom or args.report else None
 if args.report and args.report.exists():raise FileExistsError(args.report)
 def reboot():return new(args.build,args.archive,args.bank_b,nv,series=args.series)
 cpu,press,w=reboot()
 print(compatibility(args.build,cpu))
 if nv:
  import atexit
  if args.report:atexit.register(nv.export,args.report)
  def summary():
   r=nv.report()
   print(r['status'],r['byte_requests'],'byte requests, before/after',r['changes'])
  atexit.register(summary)
 count=0
 while True:
  seq=args.keys if args.keys is not None else input('keys> ')
  for ch in seq:
   if ch=='q':raise SystemExit
   if ch=='r':cpu,press,w=reboot();print('Reset');continue
   if nv and ch=='m':nv.mark();print('New baseline');continue
   if nv and ch=='?':summary();continue
   if ch not in events:print('Unknown key',ch);continue
   b=press(ch);count+=1
   print('---',ch,'| focus',focus(b),'| storage calls',len(w))
   print(*rows(b),sep='\n')
   if args.out:(args.out/f'{count:04d}.bin').write_bytes(b)
  if args.keys is not None:break
