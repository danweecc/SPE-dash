"""Read-only snapshot analysis. No dependency on emulation, serial or programming APIs."""
from pathlib import Path
from functools import lru_cache
import json,hashlib
ROOT=Path(__file__).resolve().parent
def records(name):
    with (ROOT/(name+'.jsonl')).open(encoding='utf-8-sig') as f:
        return list(map(json.loads,f))
@lru_cache(None)
def profiles():
    out={}
    timers={r['file']:r['timer_gate'] for r in records('cal-timer')}
    drive={r['file']:r for r in records('cal-drive')}
    for g,t,a in zip(records('guard-map'),records('cal-trace'),records('cal-accept'),strict=True):
        if not g['file']==t['file']==a['file']:raise ValueError('Mismatched calibration maps')
        sha=g['main_sha256']
        if sha in out:
            out[sha]['names'].append(t['file'])
            continue
        marker=a['marker']
        out[sha]=dict(names=[t['file']],t=t,timer_gate=timers[t['file']],cold=120-min(drive[t['file']]['values']['120']),gate=a['gate'] if a['gate'] is not None else 0x2c2,
          marker=int(marker,16) if marker else None,mirror=a['reads'][marker][0] if marker else None)
    for sha,row in json.loads((ROOT/'extra-profiles.json').read_text()).items():
        out[sha]=row['calibration']
    return out

def limits(field):
    return {'I offset':(-99,99),'I gain':(50,150),'Timer trim':(-20,20),'V gain':(800,1200)}.get(
        field,(0,{'P0':250,'P1':254,'RF':200}.get(field.split()[0],255)))

def inspect(sha,ee,ram=None,changes=()):
    ee=bytes(ee)
    if len(ee) not in (65536,262144):raise ValueError('Expected 64 or 256 KiB virtual EEPROM')
    if ram is not None:
        ram=bytes(ram)
        if len(ram)<0x2000:raise ValueError('Incomplete CPU1 RAM snapshot')
    if sha not in profiles():
        raise ValueError('Calibration map unavailable for this firmware')
    p=profiles()[sha];t=p['t'];two=t['file'].endswith('pk1')
    rows=[];planned={};notes=[]
    init=t['flags'][1][1]
    if init:
        for flag,idx in [(0x80e0,0),(0x80df,2)]:
            if ee[flag]:
                for k,v,_ in init[idx:idx+2]:planned[k]=v
    def live(addr,w=1,signed=False):
        if ram is not None and addr is not None:return int.from_bytes(ram[addr:addr+w],'little',signed=signed)
    def add(k,key,dest,raw,expected,reason,rule,w=1,signed=False,pc=None):
        current=live(dest,w,signed)
        if current is not None and expected is not None and current!=expected:
            reason+=' / RAM differs'
        rows.append(dict(field=key,ee=f'{k:04X}',raw=ee[k:k+w].hex(' ').upper(),stored=raw,
          expected=expected,live=current,rule=rule,result=reason,ram=f'{dest:04X}' if dest is not None else '',
          read_pc=f'{pc:05X}' if pc is not None else ''))
    low={}
    for x in t['rows']:
        k=x['ee'];key=x['field'];dest=x['ram']
        w=2 if key=='V gain' else 1
        lo,hi=limits(key)
        raw=int.from_bytes(ee[k:k+w],'little',signed=lo<0)
        v=raw;reason='accepted';rule=f'{lo} to {hi}'
        if k in planned:
            v=int.from_bytes(bytes([planned[k]]),'little',signed=lo<0)
            reason='startup overwrite'
        elif not lo<=raw<=hi:
            v=x['fallback'];reason='RAM fallback'
            if key=='P1 MAX':
                choices=t['selector_runs']
                selector=live(t['selector'])
                if selector is None and len(choices)>1:
                    reason='needs hardware selector';v=None
                    rule+=' / defaults '+', '.join(choices)
                else:v=next(int(d) for d,ids in choices.items() if selector is None or selector in ids)
        if key.startswith('P0 MAX') and v<p['cold'] and not (two and key.endswith(' 10')):
            reason+=' / review cold wrap'
        if key.startswith('P0 LOW'):low[int(key.split()[-1])]=v
        if two and key.endswith(' 10'):
            reason='extra alias / review';v=None
        elif not two and key.endswith(' 10') and t['file'].endswith(('pk4','pk5')):
            reason+=' / check active band count'
        if lo<0 and raw==-1 and reason=='accepted':reason='FF accepted as -1'
        add(k,key,dest,raw,v,reason,rule,w,lo<0,x['site'])
    for k,dest,pc in t['margin']:
        idx=k-0x80a6
        limit=low[idx]
        val=ee[k] if ee[k]<=limit else 0
        add(k,'LOW reduction '+str(idx),dest,ee[k],val,'accepted' if val==ee[k] else 'RAM fallback','0 to LOW '+str(limit),pc=pc)
    for k in (0x80df,0x80e0) if init else ():
        add(k,'Init timer' if k==0x80df else 'Init current',None,ee[k],0,'clears on boot' if ee[k] else 'clear','nonzero arms')
    marker=p['marker']
    if marker is not None:
        val=ee[marker]
        reason={255:'unmarked',1:'acceptance recorded'}.get(val,'nonstandard marker / review')
        add(marker,'Hidden settings',p['mirror'],val,val,reason,'FF or 01')
    gate=live(p['gate'])
    wanted={int(x['ee'],16)+i for x in rows for i in range(len(x['raw'].split()))}
    events=[(time,k,old,new) for time,k,old,new in changes if int(k,16) in wanted]
    codes=[x['expected'] for x in rows if x['field'].startswith('P1')]
    if codes and None not in codes and not codes[0]<codes[1]<codes[2]:
        notes.append('Review P1 order. The loader accepts unordered codes.')
    if any('cold wrap' in x['result'] for x in rows):notes.append('Low MAX code can wrap during cold compensation.')
    if planned:notes.append('Startup writes predicted with the current EEPROM contents.')
    if any('differs' in x['result'] for x in rows):notes.append('Check startup progress, active hardware and later edits before interpreting RAM differences.')
    if two and init:notes.append('Six extra index-10 reads share EEPROM addresses with other fields. No stable fallback assumed.')
    if not init:notes.append('Legacy fixed voltage scaling. No matching initialization writes.')
    if ram is None:notes.append('EEPROM only. No live edit state or RAM comparison.')
    return dict(builds=p['names'],main_sha256=sha,eeprom_sha256=hashlib.sha256(ee).hexdigest(),
        timer_gate=live(p['timer_gate']),timer_gate_address=f"{p['timer_gate']:04X}",gate=gate,gate_address=f"{p['gate']:04X}",marker=ee[marker] if marker else None,
        selector=live(t['selector']),selector_address=hex(t['selector']) if t['selector'] else None,
        next_writes={f'{k:04X}':v for k,v in planned.items()},notes=notes,rows=rows,events=events)

def snapshot(r):
    return inspect(r.m.spec['sha'],bytes(r.m.ee),bytes(r.m.u.mem_read(0,0x2000)),tuple(r.m.changes))

def window(ui):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    if ui.r.m.spec['sha'] not in profiles():
        return messagebox.showinfo('Calibration inspector','No verified calibration map for this firmware.',parent=ui.root)
    w=tk.Toplevel(ui.root);w.title('Calibration inspector   /   read only')
    w.geometry('1110x620')
    head=ttk.Frame(w,padding=8);head.pack(fill='x')
    status=tk.StringVar();detail=tk.StringVar()
    ttk.Label(w,textvariable=status,padding=(10,4),justify='left').pack(fill='x')
    frame=ttk.Frame(w);frame.pack(fill='both',expand=True)
    fields='field ee raw stored expected live rule result ram read_pc'.split()
    tree=ttk.Treeview(frame,columns=fields,show='headings')
    for k,title,size in zip(fields,['Field','EE','Hex','Stored','Boot¹','RAM','Loader rule','Observation','RAM @','Read +'],[150,60,60,60,55,55,156,230,65,65]):
        tree.heading(k,text=title);tree.column(k,width=size,minwidth=48)
    tree.tag_configure('review',background='#ffe5b6',foreground='#422400')
    tree.tag_configure('fallback',background='#dcecff',foreground='#173962')
    bar=ttk.Scrollbar(frame,command=tree.yview);tree.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    ttk.Label(w,textvariable=detail,wraplength=1050,padding=10).pack(fill='x')
    report={}
    def render(data,source):
        report.clear();report.update(data)
        tree.delete(*tree.get_children())
        for x in data['rows']:
            result=x['result']
            tag='review' if any(v in result for v in ('review','differs','overwrite','clears','needs')) else 'fallback' if 'fallback' in result else ''
            tree.insert('','end',values=['-' if x[k] is None else x[k] for k in fields],tags=(tag,))
        mark=data['marker']
        state={None:'unavailable',0:'off',1:'on'}.get(data['gate'],'unknown')
        writes=', '.join(f'{a}={v:02X}' for a,v in data['next_writes'].items()) or 'none'
        timer={None:'unavailable',0:'off',1:'on'}.get(data['timer_gate'],'unknown')
        status.set(source+'    |    '+' / '.join(data['builds'])+'\nPA gate '+state+'   |   timer gate '+timer+'   |   marker '+('n/a' if mark is None else f'{mark:02X}')+'    |    predicted trim writes '+writes+'    |    recorded stores '+str(len(data['events'])))
        detail.set('¹ Predicted loader value using available selector data. Snapshot only. Accepted values may still be miscalibrated. '+' '.join(data['notes']))
    def refresh():
        try:render(snapshot(ui.r),f'Virtual board at tick {ui.r.time:.1f}')
        except ValueError as e:messagebox.showinfo('Calibration inspector',str(e),parent=w)
    def open_copy():
        path=filedialog.askopenfilename(parent=w,title='Read EEPROM copy using currently loaded firmware profile')
        if path:
            try:render(inspect(ui.r.m.spec['sha'],Path(path).read_bytes()),Path(path).name)
            except (ValueError,OSError) as e:messagebox.showerror('Cannot read copy',str(e),parent=w)
    def export():
        path=filedialog.asksaveasfilename(parent=w,title='New report file',defaultextension='.json')
        if path:
            try:
                with open(path,'x',encoding='utf8') as f:json.dump(report,f,indent=2)
            except OSError as e:messagebox.showerror('Choose a new filename',str(e),parent=w)
    for name,cmd in [('Refresh live snapshot',refresh),('Inspect EEPROM copy',open_copy),('Export new JSON report',export),('Close',w.destroy)]:
        ttk.Button(head,text=name,command=cmd).pack(side='left',padx=4)
    refresh()
    return w
