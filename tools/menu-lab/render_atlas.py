"""Refresh the local atlas and Markdown from the checked menu walks."""
import json
from emulator import builds, base
db=[]
def result(v):
 dest,f,w=v
 return dest+(' · '+f if f and dest=='Same page' else '')+(f' ({w} writer calls)' if w else '')
reference=base/'SPE-menu-reference.md'
old=reference.read_text(encoding='utf8')
guide=old[:old.index('### ',old.index('## Key-event replay by firmware package'))].rstrip()+'\n'
for i in sorted(range(len(builds)),key=lambda j:(builds[j]['model'],builds[j]['date'],builds[j]['file'])):
 a=builds[i];d=json.loads((base/f'graph{i}.json').read_text(encoding='utf8'))
 db.append(dict(id=i,file=a['file'],model=a['model'],pages=d))
 guide+=f"\n### {a['model']} · {a['file']}\n\n"
 guide+=f"Build {i} · {len(d)} page groups · {sum(len(p['frames']) for p in d.values())} frame examples\n\n"
 for title in ['SETUP OPTIONS vs. INPUT 1','SET CAT INTERFACE ON INPUT 1']:
  guide+=f'| {title} | SET on the highlighted entry |\n|---|---|\n'
  for name,ops in d[title]['actions'].items():guide+=f"| {name} | {result(ops['s'])} |\n"
  guide+='\n'
 for title in ['SET YAESU MODEL ON INPUT 1','SET TEN-TEC MODEL ON INPUT 1']:
  ops=d[title]['actions']
  guide+=f"**{title.split()[1]}** · "+', '.join(ops)+'\n\n'
  for route in sorted(set(result(o['s']) for o in ops.values())):
   names=[k for k,v in ops.items() if result(v['s'])==route]
   guide+=('- '+('All entries' if len(names)==len(ops) else ', '.join(names))+' → '+route+'\n')
  guide+='\n'
 guide+='| Local action | Result | DISPLAY from the same starting point |\n|---|---|---|\n'
 for title,p in d.items():
  if 'INPUT 2' in title or '"B"' in title:continue
  for label,ops in p['actions'].items():
   if label.startswith('SAVE') or label in ['Page','1200','NO [*]']:
    key='s' if 's'in ops else 'c'
    guide+='| '+title+' · '+label+(' · CAT' if key=='c' else ' · SET')+' | '+result(ops[key])+' | '+(result(ops['d']) if 'd'in ops else '—')+' |\n'
 guide+='\n'
guide+=old[old.index('## Sources and boundaries'):]
atlas=base/'SPE-menu-atlas.html'
html=atlas.read_text(encoding='utf8')
start=html.index('const catalog=')+len('const catalog=')
end=html.index(';\n',start)
data=json.dumps(db,separators=(',',':')).replace('<',r'\u003c')
atlas.write_bytes((html[:start]+data+html[end:]).encode())
reference.write_bytes(guide.encode())
