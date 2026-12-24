"""Desktop LCD and key panel for the offline menu emulator."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from emulator import builds, new, base, focus, EEPROM, VERSION, available
from eeprom import profile
import json
from one_k import Model,profiles as legacy
from one_grid import render
from status_1k import decode

font=(base/'spe-font.bin').read_bytes()
def picture(b):
    palette=[bytes.fromhex('cbe6c3'),bytes.fromhex('122f2a')]
    data=bytearray(b'P6\n240 64\n255\n')
    for y in range(64):
        row=y//8
        for col in range(40):
            ch=b[9+row*40+col]
            bits=font[ch*8+y%8]
            for x in range(5,-1,-1):
                data.extend(palette[((bits>>x)^(b[329+col]>>row))&1])
    return bytes(data)

class Panel:
    def __init__(self,root):
        root.title('SPE Menu Lab v'+VERSION+'  /  Offline emulator')
        main=ttk.Frame(root,padding=16)
        main.pack()
        self.pick=ttk.Combobox(main,state='readonly',width=56,
           values=['1K-FA   /   '+a['file']+'   (behavioral)' for a in legacy]+
                  [f"{i}    {a['model']}   /   {a['file']}" for i,a in enumerate(builds)])
        self.pick.grid(row=0,column=0,columnspan=4,sticky='ew')
        self.pick.current(7+len(legacy) if available(7) else 1)
        self.pick.bind('<<ComboboxSelected>>',self.reset)
        self.bank=tk.BooleanVar()
        self.b=ttk.Checkbutton(main,text='Seed bank B',variable=self.bank,command=self.reset)
        self.b.grid(row=0,column=4)
        ttk.Button(main,text='Reset',command=self.reset).grid(row=0,column=5)
        self.view=tk.Label(main,bg='#123441',bd=10)
        self.view.grid(row=1,column=0,columnspan=6,pady=12)
        self.status=ttk.Label(main,wraplength=710)
        self.status.grid(row=2,column=0,columnspan=6,sticky='w',pady=6)
        for j,(k,name) in enumerate([('c','CAT'),('s','SET'),('<','◀ Previous'),('>','Next ▶'),('d','DISPLAY'),('i','INPUT'),('l','L −'),('L','L +'),('k','C −'),('C','C +'),('t','TUNE'),('-','BAND −'),('+','BAND +'),('a','ANT'),('o','OPERATE'),('x','OFF (saves)')]):
            ttk.Button(main,text=name,command=lambda v=k:self.press(v)).grid(row=3+j//6,column=j%6,sticky='ew',padx=2,pady=3)
        self.output=ttk.Button(main,text='Export LCD',command=self.export)
        self.output.grid(row=5,column=5)
        self.mode=ttk.Button(main,text='MODE',command=lambda:self.press('m'))
        self.info=ttk.Label(main,wraplength=710)
        self.info.grid(row=6,column=0,columnspan=6,pady=8)
        self.page=ttk.Combobox(main,state='readonly',width=60)
        self.page.bind('<<ComboboxSelected>>',lambda e:self.show_page())
        self.main=main
        self.images={}
        self.series=ttk.Combobox(main,state='readonly')
        self.series.bind('<<ComboboxSelected>>',self.reset)
        self.series_build=None
        self.models={}
        self.tools=[]
        for j,(name,fn) in enumerate([('New EEPROM',self.create),('Open EEPROM',self.open),('Temporary',self.temporary),('Mark before',self.mark),('Compare',self.compare),('Export audit',self.audit)]):
            btn=ttk.Button(main,text=name,command=fn)
            btn.grid(row=8,column=j,sticky='ew',pady=6)
            self.tools.append((btn,name))
        self.log=tk.Text(main,height=6,width=84,wrap='word',font=('Consolas',10),state='disabled')
        self.log.grid(row=7,column=0,columnspan=6,sticky='ew')
        self.atu=ttk.Button(main,text='ATU memory…',command=self.open_atu)
        self.reset()
    def open_atu(self):
        from atu_panel import Browser
        return Browser(self)
    def write(self,s):
        self.log.config(state='normal')
        self.log.insert('end',s+'\n')
        self.log.see('end')
        self.log.config(state='disabled')
    def show_page(self,index=0):
        if self.page.current()==0:
            self.refresh()
            return
        self.output.configure(state='disabled')
        group=self.pages[self.page.get()]
        frames=group['frames']
        self.index=index%len(frames)
        label,grid=frames[self.index]
        self.img=tk.PhotoImage(data=picture(bytes(9)+bytes.fromhex(grid)),format='PPM').zoom(3)
        self.view.configure(image=self.img)
        self.status.config(text=f"Reconstruction   ·   {label}   ·   {self.index+1}/{len(frames)}   ·   "+group['help'])
    def reset(self,*args):
        i=self.pick.current()-len(legacy)
        if i>=0 and not available(i):
            self.pick.current(self.active)
            messagebox.showinfo('Firmware required',f"Place a matching copy of {builds[i]['file']} in {base/'firmware'} and retry. Check SPE-firmware-index.csv for the SHA-256.")
            return
        self.active=self.pick.current()
        from hardware import SERIES
        self.series.grid_remove()
        choices=tuple(range(1,len(SERIES[i])+1)) if i in SERIES else (2,3) if i==5 else ()
        if i!=self.series_build:
            self.series.configure(values=['Default hardware fixture']+
                                  [f'Simulated series {n}' for n in choices])
            self.series.current(0)
            self.series_build=i
        if choices:
            self.series.grid(row=9,column=0,columnspan=6,sticky='ew')
        series=choices[self.series.current()-1] if self.series.current()>0 else None
        self.image_key=(i,series)
        self.manual=i<0
        self.output.configure(text='Export STATUS' if self.manual else 'Export LCD',state='normal')
        for j,(btn,name) in enumerate(self.tools):
            btn.configure(text=['New model','Load model','Inspect','Mark before','Compare','Save model'][j] if self.manual else name)
        for btn in self.main.grid_slaves(row=5):
            if btn.cget('text') in ('OFF (saves)','OFF (unknown)'):
                btn.configure(text='OFF (unknown)' if self.manual else 'OFF (saves)',state='disabled' if self.manual else 'normal')
        self.atu.grid_remove()
        if self.manual:
            self.mode.grid(row=5,column=4,sticky='ew')
            self.bank.set(False)
            self.b.configure(state='disabled')
            self.pages=legacy[self.pick.current()]['pages']
            rev=self.pick.current()+1
            if rev not in self.models:self.models[rev]=Model(rev)
            self.model=self.models[rev]
            self.model.reset()
            self.page.configure(values=['Interactive model   /   select a reference page below']+list(self.pages))
            self.page.current(0)
            self.page.grid(row=9,column=0,columnspan=6,sticky='ew')
            self.info.config(text='1K-FA behavioral simulation · No firmware or EEPROM evidence. Select a static page below for reference.')
            self.write('1K-FA · Reset to simulated saved settings')
            self.show_page()
            return
        self.page.grid_remove()
        self.mode.grid_remove()
        if i<11:self.atu.grid(row=5,column=4,sticky="ew")
        if 'bank' not in builds[i]:self.bank.set(False)
        self.b.configure(state='normal' if 'bank' in builds[i] else 'disabled')
        if self.image_key not in self.images:self.images[self.image_key]=EEPROM(i,builds[i])
        self.nv=self.images[self.image_key]
        self.cpu,self.step,self.w=new(i,bank_b=self.bank.get(),eeprom=self.nv,series=series)
        self.info.config(text=profile(i)+'   ·   '+(self.nv.path.name if self.nv.path else 'Temporary EEPROM')+'   ·   Reset reloads saved bytes')
        self.write('Reset · '+builds[i]['file'])
        from hardware import compatibility
        self.write(compatibility(i,self.cpu)['note'])
        self.press('ccc','Standby via CAT cycle')
    def refresh(self):
        self.output.configure(state='normal')
        self.page.current(0)
        self.raw=self.model.packet()
        self.img=tk.PhotoImage(data=picture(render(self.model)),format='PPM').zoom(3)
        self.view.configure(image=self.img)
        self.status.config(text=f'IN {self.model.input}   {self.model.page} / {self.model.label()}   CTX {self.raw[6]:02X}   SETUP {self.raw[7:18].hex(" ").upper()}')
    def press(self,k,label=None):
        if self.manual:
            if self.page.current()!=0:
                if k in ('<','>'):self.show_page(self.index+(1 if k=='>' else -1))
                else:self.write('Select Interactive model to resume key input.')
                return
            self.model.press(k)
            self.refresh()
            self.write(k+' · '+self.model.label()+' '+self.model.note)
            return
        try:
            b=self.step(k)
        except Exception as e:
            self.status.config(text='Unresolved event. Restored the previous simulated state.')
            self.write(str(e))
            return
        self.raw=b
        self.img=tk.PhotoImage(data=picture(b),format='PPM').zoom(3)
        self.view.configure(image=self.img)
        writes=self.nv.history[-1]['writes']
        self.status.config(text=f'Focus   {focus(b) or "—"}      |      Byte requests   {len(writes)}      |      Since mark   {self.nv.report()["status"]}')
        self.write((label or k)+'  '+(focus(b) or '—')+'  ·  byte requests '+str(len(writes)))
        if k=='x':self.write('OFF can save pending settings. Use Reset to reload the virtual image.')
        if k=='d':self.write('DISPLAY can leave pending edits. See the DISPLAY tests in SPE-menu-reference.md.')
    def attach(self,path):
        i=self.pick.current()-len(legacy)
        try:image=EEPROM(i,builds[i],path)
        except Exception as e:
            messagebox.showerror('Cannot open EEPROM',str(e))
            return
        self.images[self.image_key]=image
        self.reset()
    def create(self):
        if self.manual:
            if messagebox.askyesno('New model','Replace this simulated session with initial settings?'):
                self.models[self.model.rev]=Model(self.model.rev)
                self.reset()
            return
        path=filedialog.asksaveasfilename(defaultextension='.json')
        if path:
            if Path(path).exists():return messagebox.showerror('New EEPROM','Choose a new filename.')
            self.attach(path)
    def open(self):
        path=filedialog.askopenfilename(filetypes=[('Model' if self.manual else 'EEPROM','*.json')])
        if self.manual and path:
            try:self.model.load(path);self.refresh()
            except Exception as e:messagebox.showerror('Cannot load model',str(e))
            return
        if path:self.attach(path)
    def temporary(self):
        if self.manual:
            from status_1k import inspect
            packets=[bytes.fromhex(e['status']) for e in self.model.events if 'status' in e]
            current=self.model.packet()
            if not packets or current!=packets[-1]:packets.append(current)
            report=inspect(packets)
            last={field:entries[-1] for field,entries in report['observations'].items()}
            window=tk.Toplevel(self.main)
            window.title('1K-FA • Simulated STATUS since baseline')
            view=tk.Text(window,width=82,height=32,wrap='word',font=('Consolas',10))
            scroll=ttk.Scrollbar(window,command=view.yview)
            view.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right',fill='y')
            view.pack(fill='both',expand=True)
            view.insert('end','Current packet (hex)\n'+current.hex(' ')+'\n\nCurrent fields\n'+
                json.dumps(decode(current),indent=2)+'\n\nLatest observations since mark. Earlier values may be stale.\n'+json.dumps(last,indent=2))
            view.configure(state='disabled')
        else:self.attach(None)
    def mark(self):
        if self.manual:self.model.mark()
        else:
            self.nv.mark()
            self.status.config(text='Baseline recorded')
        self.write('New baseline')
    def compare(self):
        if self.manual:
            r=self.model.report()
            self.write('Model commits '+str(sum(e.get('commit',False) for e in r['events'])))
            self.write('Saved changes '+json.dumps(r['changes'])+' · Pending '+json.dumps(r['pending']))
            return
        r=self.nv.report()
        self.write(f"{r['status']} · {r['byte_requests']} requests · {r['transitions']} transitions · {len(r['changes'])} net bytes")
        for addr,(a,b) in r['changes'].items():self.write(f'{addr}   {a:02X} → {b:02X}')
    def audit(self):
        path=filedialog.asksaveasfilename(defaultextension='.json')
        if path:
            try:(self.model if self.manual else self.nv).export(path)
            except Exception as e:messagebox.showerror('Cannot export',str(e))
    def export(self):
        name=filedialog.asksaveasfilename(defaultextension='.bin',filetypes=[('LCD packet','*.bin')])
        if name:Path(name).write_bytes(self.raw)

if __name__=='__main__':
    root=tk.Tk()
    Panel(root)
    root.mainloop()
