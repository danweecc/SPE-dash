from emulator import *
import collections
def build(i):
 a=builds[i];nv=EEPROM(i,a);c,key,w=new(i,eeprom=nv)
 pages={};examples={};errors=collections.Counter();vis=set()
 def snapshot():return c.context_save(),bytes(c.mem_read(0,65536)),nv.cells.copy()
 def restore(st):c.context_restore(st[0]);c.mem_write(0,st[1]);nv.cells=st[2].copy();nv.mark()
 def title(b):
  r=rows(b)
  if 'STORING DATA' in str(r):return 'STORING DATA'
  if 'Standby' in str(r):return 'STANDBY'
  if 'OP Time:' in str(r):return 'Operating time'
  if "IF 'NONE'" in str(r):return 'Confirm NONE'
  if 'Calibration Invalidated' in r[0]:return 'System info (simulated calibration flag)'
  return r[0].strip() or r[1].strip() or 'No title'
 def add(t,b,path):
  z=pages.setdefault(t,dict(frames=[],actions={}))
  ex=examples.setdefault(t,set())
  if b[9:369] not in ex:
   ex.add(b[9:369]);z['frames'].append([path,b.hex(),focus(b)])
  return z
 def explore(b,path,depth=0):
  t=title(b);r=rows(b);z=add(t,b,path)
  if depth>7 or t in ['STORING DATA','STANDBY','No title'] or 'WARNING' in t:return
  marker=(t,tuple(r[1:4]) if 'BAUD-RATE' in t else path if t.startswith(('CAT MODE','CAT CABLE')) else '')
  if marker in vis:return
  vis.add(marker)
  orig=snapshot();seen=set()
  for turn in range(40):
   h=b[9:369]
   if h in seen:break
   seen.add(h);state=snapshot();foc=focus(b);r=rows(b);z=add(t,b,path)
   label=foc or 'Page'
   if t.startswith('SET ANTENNA '):label=r[6].strip() or label
   ops='s>d<'
   if t.startswith(('CAT SETTING','SYSTEM INFO','System info')):ops='cd'
   elif t.startswith('SET CIV'):ops='s><id'
   elif t=='DISPLAY SETTINGS':ops='slLkCid'
   elif t.startswith('MANUAL TUNE'):ops='sld'
   elif t.startswith('SET ANTENNA ') and foc!='SAVE':ops+='t'
   for op in ops:
    restore(state)
    try:
     out=key(op);wr=len(w)
    except Exception as e:
     errors[(t,op,str(e))]+=1
     z['actions'].setdefault(label,{})[op]=['Unresolved','',None];continue
    dest=title(out)
    z['actions'].setdefault(label,{})[op]=[dest if dest!=t else ('No visible change' if out[9:369]==h else 'Same page'),focus(out),wr]
    if dest!=t:
     if dest in ['STANDBY','STORING DATA']:add(dest,out,path+op)
     elif op in 'scd':explore(out,path+op,depth+1)
    elif op!='>' and op!='<':
     add(t,out,path+op)
     if op=='s' and t.startswith(('CAT MODE','CAT CABLE')) and foc!='SAVE':
      alt=key('>');add(t,alt,path+op+'>')
      if focus(alt)=='SAVE':
       alt=key('s');add(title(alt),alt,path+op+'>s')
     if op=='s' and t=='Confirm NONE' and foc.startswith('YES'):
      try:
       alt=key('>');add(t,alt,path+op+'>')
       if focus(alt)=='SAVE':
        alt=key('s');z['actions']['SAVE with YES checked']={'s':[title(alt),focus(alt),len(w)]}
      except:pass
   if '>' not in ops or t.startswith('SET CIV'):
    if t.startswith('SET CIV'):
     for ch in '<>':
      restore(state);add(t,key(ch),path+ch)
    break
   restore(state);b=key('>');path+='>'
   if title(b)!=t:break
  restore(orig)
 init=snapshot()
 for ch in ['c','s','is']:
  restore(init);explore(key(ch),ch)
 for path in ['ic','is','is'+('>' if i in (9,11,24,26,27) else '>>')+'s','is'+('' if i in (9,11,24,26,27) else '>')+'s','d','dd','ddd','dddd']:
  restore(init)
  try:
   b=key(path)
   if not path.startswith('d') or 'Standby' in str(rows(b)):add(title(b),b,path)
  except:pass
 if 'bank' in a:
  restore(init);c.mem_write(a['bank'],bytes([1]))
  initB=snapshot()
  for j in ([0,2,8,9] if i in (9,11,24,26,27) else [1,3,9,10]):
   restore(initB)
   path='s'+'>'*j+'s';explore(key(path),'B'+path)
 print(i,len(pages),sum(len(p['frames'])for p in pages.values()),list(errors)[:7],flush=True)
 if errors:raise RuntimeError((i, errors))
 (base/f'graph{i}.json').write_text(json.dumps(pages))
if __name__=='__main__':
 import sys
 for i in map(int,sys.argv[1:]):build(i)
