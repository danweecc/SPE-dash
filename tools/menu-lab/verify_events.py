from emulator import *
import sys,os
from pathlib import Path
def verify(archive=None):
 for i,a in enumerate(builds):
  def replay(path):
   c,step,w=new(i,archive)
   return [(step(ch),len(w))for ch in path]
  cat=replay('ccc')
  assert 'CAT SETTING' in rows(cat[0][0])[0] and 'Standby' in str(rows(cat[2][0]))
  assert 'INPUT 2' in rows(replay('is')[-1][0])[0]
  prefix='s'+'>'*(4 if i in (9,11,24,26,27) else 5)
  b=replay(prefix+'sds')[-1][0]
  assert 'BEEP    On' in str(rows(b))
  b=replay(prefix+'ssds')[-1][0]
  assert 'BEEP    Off' in str(rows(b))
  b,w=replay('s<s')[-1]
  assert 'STORING DATA' in str(rows(b))
  if 'bank'in a:
   c,step,w=new(i,archive,True)
   assert '"B"'in rows(step('ss' if i in (9,11,24,26,27) else 's>s'))[0]
  if i in [0,1,2,6,7,8,15,16,17,18,19,22,23,25,28,34,35,36]:
   untouched=replay('s>>ss>ds>>ss')
   confirmed=replay('s>>ss>sds>>ss')
   assert '00h' in rows(untouched[-1][0])[3] and '01h' in rows(confirmed[-1][0])[3]
   assert confirmed[6][1]>0
   for prefix in ('','i'):
    n=EEPROM(i,a)
    k=new(i,eeprom=n)[1]
    cap='BFh' if i in (6,25) else 'AFh'
    assert cap in rows(k(prefix+'s>>ss<<'))[3], (i,prefix)
    assert not n.report()['byte_requests']
  print('PASS',a['file'])
if __name__=='__main__':verify(sys.argv[1]if len(sys.argv)>1 else None)
