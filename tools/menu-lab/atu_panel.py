"""Modal ATU memory browser for the firmware-backed panel."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from atu import Lab, BANDS, STEPS, address, raw, decode, describe, encode


class Browser:
    def __init__(self,panel):
        self.panel = panel
        self.nv = panel.nv
        self.lab = Lab(self.nv)
        self.win = w = tk.Toplevel(panel.main)
        w.title('ATU memory  /  Offline only  /  '+self.lab.a['file'])
        w.transient(panel.main.winfo_toplevel())
        w.grab_set()
        frame = ttk.Frame(w,padding=12)
        frame.pack(fill='both',expand=True)
        def row():
            bar = ttk.Frame(frame)
            bar.pack(fill='x',pady=3)
            return bar

        def choice(bar,items,width):
            box = ttk.Combobox(bar,state='readonly',values=items,width=width)
            box.current(0)
            box.pack(side='left',padx=3)
            box.bind('<<ComboboxSelected>>',lambda e:self.populate())
            return box

        def button(bar,text,fn):
            ttk.Button(bar,text=text,command=lambda:self.guard(fn)).pack(side='left',padx=2)

        bar = row()
        self.scope = choice(bar,self.lab.scopes,9)
        self.scope.current(int(panel.bank.get() and not self.lab.two))
        self.ant = choice(bar,[f'ANT{n}' for n in range(1,7)],6)
        self.band = choice(bar,['All bands']+[b+' m' for b in BANDS],10)
        ttk.Label(bar,text='Simulated CAT · kHz').pack(side='left',padx=8)
        self.hz = tk.StringVar()
        entry = ttk.Entry(bar,width=9,textvariable=self.hz)
        entry.pack(side='left')
        entry.bind('<Return>',lambda e:self.guard(self.tune))
        button(bar,'Select',self.tune)
        button(bar,'Recall',lambda:self.choose(self.lab.slot))
        ttk.Label(frame,text='Synthetic antenna assignments · Selecting another slot or recalling discards unsaved adjustments.').pack(anchor='w')
        table = row()
        table.pack_configure(expand=True)
        cols = ('Band','Index','kHz range','Selector','Address','Stored hex','L','C','Side','Changed')
        self.view = v = ttk.Treeview(table,columns=cols,show='headings',height=11,selectmode='browse')
        scroll = ttk.Scrollbar(table,command=v.yview)
        scroll.pack(side='right',fill='y')
        v.configure(yscrollcommand=scroll.set)
        v.pack(fill='both',expand=True)
        for col,width in zip(cols,(60,55,132,70,80,90,48,50,50,70)):
            v.heading(col,text=col)
            v.column(col,width=width,anchor='center')
        v.tag_configure('edited',background='#d5eee4')
        v.bind('<<TreeviewSelect>>',lambda e:self.guard(self.clicked))
        self.summary = tk.StringVar()
        self.details = tk.StringVar()
        ttk.Label(frame,textvariable=self.summary,font='TkFixedFont').pack(anchor='w',pady=3)
        ttk.Label(frame,textvariable=self.details,font='TkFixedFont').pack(anchor='w',pady=3)
        for field,steps in enumerate(STEPS):
            bar = row()
            for delta,key in steps.items():
                button(bar,f"{'LC'[field]} {delta:+}",lambda k=key:self.press(k))
            button(bar,('Lo','Hi')[field],lambda k=15+field:self.press(k))
        bar = row()
        self.tx = tk.BooleanVar()
        ttk.Checkbutton(bar,text='Virtual TX',variable=self.tx).pack(side='left')
        ttk.Label(bar,text='Simulated SWR × 100').pack(side='left',padx=5)
        self.ratio = tk.StringVar(value='0')
        box = ttk.Entry(bar,textvariable=self.ratio,width=7)
        box.pack(side='left')
        if self.lab.ratio is None:
            box.configure(state='disabled')
            ttk.Label(bar,text='No ratio gate').pack(side='left')
        button(bar,'TUNE / SAVE',self.save)
        button(bar,'Mark before',self.mark)
        button(bar,'Compare',self.compare)
        bar = row()
        button(bar,'Export ATU',self.export)
        button(bar,'Import & simulate',self.restore)
        button(bar,'Close',w.destroy)
        self.status = tk.StringVar(value='Working values are unsaved until the firmware accepts TUNE / SAVE.')
        ttk.Label(frame,textvariable=self.status,wraplength=750).pack(anchor='w',pady=4)
        self.populate()

    def guard(self,fn):
        try:
            fn()
        except Exception as e:
            self.status.set(str(e))
            messagebox.showerror('ATU experiment',str(e),parent=self.win)

    def slot(self,s):
        return self.scope.current(),self.ant.current()+1,s

    def populate(self,s=None,khz=None):
        v = self.view
        v.delete(*v.get_children())
        for selector,(idx,band,lo,hi) in self.lab.ranges.items():
            if self.band.current() not in (0,band+1):
                continue
            slot = self.slot(selector)
            data = raw(self.nv.cells,slot)
            changed = raw(self.nv.before,slot)!=data
            try:
                l,c,side = decode(data)
                label = ('Lo','Hi')[side]
            except ValueError:
                l,c,label = '?','?','?'
            v.insert('','end',iid=str(selector),values=(BANDS[band]+' m',idx,f'{lo}–{hi}',
                     selector,f'{address(slot):05X}',data.hex(' ').upper(),l,c,label,
                     'Yes' if changed else ''),tags=('edited',) if changed else ())
        if s is None:
            s = int(v.get_children()[0])
        v.selection_set(str(s))
        v.see(str(s))
        self.guard(lambda:self.choose(self.slot(s),khz))

    def clicked(self):
        items = self.view.selection()
        if items:
            slot = self.slot(int(items[0]))
            if slot!=self.lab.slot:
                self.choose(slot)

    def tune(self):
        hz = int(self.hz.get())
        s = self.lab.lookup(hz)
        self.band.current(0)
        self.populate(s,hz)

    def choose(self,slot,khz=None):
        self.summary.set('Unavailable')
        self.hz.set('')
        self.details.set('')
        self.lab.select(slot,khz)
        self.hz.set(str(self.lab.khz))
        self.display()

    def display(self):
        v = self.lab.working()
        self.summary.set(f'Working   L {v[0]:3d}   C {v[1]:4d}   '+describe(v))
        slot = self.lab.slot
        self.details.set(f'EEPROM 0x{address(slot):05X}   Before {raw(self.nv.before,slot).hex(" ")}   '
                         f'Saved {raw(self.nv.cells,slot).hex(" ")}   Adjustments {len(self.lab.keys)}')

    def press(self,key):
        self.lab.adjust(key)
        self.display()

    def save(self):
        lab = self.lab
        slot,hz = lab.slot,lab.khz
        try:
            event = lab.save(self.tx.get(),int(self.ratio.get()))
            lab.publish([event])
        finally:
            self.lab = Lab(self.nv)
            self.populate(slot[2] if slot else None,hz if slot else None)
        self.status.set('SAVE verified by recall.' if event['writes'] else 'No writes. Firmware declined SAVE. Recalled stored values.')

    def mark(self):
        self.panel.mark()
        self.populate(self.lab.slot[2] if self.lab.slot else None)
        self.status.set('New EEPROM baseline recorded. Unsaved edits cleared.')

    def report(self,title,lines):
        w = tk.Toplevel(self.win)
        w.title(title)
        text = tk.Text(w,width=105,height=22,wrap='none',font='TkFixedFont')
        scroll = ttk.Scrollbar(w,command=text.yview)
        scroll.pack(side='right',fill='y')
        text.configure(yscrollcommand=scroll.set)
        text.pack(fill='both',expand=True)
        text.insert('end','\n'.join(lines))
        text.configure(state='disabled')
        w.transient(self.win)
        w.grab_set()
        ttk.Button(w,text='Close',command=w.destroy).pack()
        self.win.wait_window(w)
        self.win.grab_set()

    def compare(self):
        changes = []
        for slot in self.lab.slots:
            a,b = raw(self.nv.before,slot),raw(self.nv.cells,slot)
            if a!=b:
                changes.append(self.line(slot,a,b))
        self.report(f'{len(changes)} changed ATU records',changes or ['No ATU changes since baseline.'])

    def line(self,slot,a,b):
        g,ant,s = slot
        def fmt(data):
            try:
                l,c,h = decode(data)
                return f'{data.hex(" ")}  L{l:3} C{c:4} {("Lo","Hi")[h]}'
            except ValueError:
                return data.hex(' ')+' unknown'
        return f'{self.lab.scopes[g]} ANT{ant} sel {s:3} 0x{address(slot):05X}   {fmt(a)}  →  {fmt(b)}'

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.win,defaultextension='.json',initialfile='atu-backup.json')
        if path:
            self.lab.export(path)
            self.status.set('Exported 1,848 stored records. Working edits excluded.')

    def restore(self):
        path = filedialog.askopenfilename(parent=self.win,filetypes=[('ATU backup','*.json')])
        if not path:
            return
        test = Lab(self.nv)
        targets = test.load(path)
        events = []
        progress = tk.Toplevel(self.win)
        progress.transient(self.win)
        progress.title('Isolated restore · virtual TX, zero reading')
        progress.grab_set()
        bar = ttk.Progressbar(progress,length=405,mode='determinate',maximum=max(1,sum(raw(self.nv.cells,s)!=encode(v) for s,v in targets.items())))
        bar.pack(padx=18,pady=10)
        ttk.Button(progress,text='Cancel simulation',command=progress.destroy).pack(pady=6)
        try:
            for n,event in enumerate(test.simulate(targets)):
                events.append(event)
                if n%12==0:
                    bar['value']=n+1
                    progress.update()
                    if not progress.winfo_exists():
                        self.status.set('Simulation discarded.')
                        return
        finally:
            if progress.winfo_exists():
                progress.destroy()
            self.win.grab_set()
        if not events:
            self.status.set('All imported records already match. No writes.')
            return
        lines = [self.line(s,raw(self.nv.cells,s),raw(test.scratch.cells,s)) for s in targets
                 if raw(self.nv.cells,s)!=raw(test.scratch.cells,s)]
        summary = f'{len(events)} records · {sum(len(e["keys"]) for e in events)} adjustments · {3*len(events)} verified byte writes'
        self.report('Simulation only · '+summary,lines)
        self.status.set('Simulation only · '+summary)
        if messagebox.askyesno('Apply simulated changes?',summary+'\nApply to the current virtual EEPROM and discard working edits?',
                               parent=self.win,default='no'):
            test.publish(events)
            self.lab = test
            self.populate()
            self.status.set('Applied · '+summary)
