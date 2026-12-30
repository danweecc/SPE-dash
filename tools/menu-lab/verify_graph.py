from emulator import *
def check(archive=None):
 for i,a in enumerate(builds):
  d=json.loads((base/f'graph{i}.json').read_text())
  records={path:bytes.fromhex(raw)for p in d.values()for path,raw,f in p['frames']}
  errors=[];count=0
  for bank in [False,True]:
   if bank and 'bank'not in a:continue
   nv=EEPROM(i,a);c,key,w=new(i,archive,bank,nv)
   tree={}
   for path in records:
    if path.startswith('B')!=bank:continue
    branch=tree
    for ch in path.lstrip('B'):branch=branch.setdefault(ch,{})
   def walk(branch,path):
    cells=nv.cells.copy();state=c.context_save();ram=bytes(c.mem_read(0,65536))
    for ch,child in branch.items():
     nv.cells=cells.copy();nv.mark();c.context_restore(state);c.mem_write(0,ram)
     b=key(ch);route=path+ch
     if route in records and records[route]!=b:errors.append(route)
     if child:walk(child,route)
   walk(tree,'B' if bank else '')
  assert len(records)==sum(len(p['frames'])for p in d.values())
  assert not errors,(i,errors[:5])
  print('PASS',a['file'],len(records),'frames',flush=True)
if __name__=='__main__':check()
