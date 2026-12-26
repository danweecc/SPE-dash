"""Verify a full pre-install checkpoint and bank separation offline."""
from tempfile import TemporaryDirectory
from pathlib import Path
from panel import Panel, tk
import sys
from unittest.mock import patch
from ee_audit import audit
from lab import IO, UC_MEM_WRITE, UC_MEM_READ

with TemporaryDirectory() as folder,patch.object(Path,'home',return_value=Path(folder)):
    root=tk.Tk()
    root.withdraw()
    app=Panel(root,sys.argv[1])
    app.setrun(False)
    m=app.r.m
    def address(bank):
        m.bus[1]=[]
        for v in (0xa0+2*bank,0,0xa3):
            m.io(m.u,UC_MEM_WRITE,IO+0x5250,4,v,None)
    for i in range(8):
        address(i)
        m.io(m.u,UC_MEM_WRITE,IO+0x5250,4,70+i,None)
    for i in range(8):
        address(i)
        m.bus[1]=[0xa1+2*i]
        m.io(m.u,UC_MEM_READ,IO+0x5260,4,0,None)
        assert m.c.get(IO+0x5260)==70+i
    from ee_edit import Edit, preference
    m.ee[1]=0x30
    with patch("panel.messagebox.askokcancel",return_value=True):
        app.pref.current(0)
        app.toggle_pref()
        assert m.ee[1]==0x32 and app.last_backup.read_bytes()[1]==0x30
        app.apply_edit(Edit(bytes(m.ee),0x3fffe,b"AB"),"test")
        assert m.ee[-2:]==b"AB"
    change=preference(m.ee,"START")
    m.ee[1]^=8
    try:
        change.commit(m.ee,Path(folder),"test")
    except ValueError:
        pass
    else:
        raise AssertionError('stale edit')
    original=bytes(m.ee)
    app.install(sys.argv[1],True)
    assert app.last_backup.read_bytes()==original==bytes(app.r.m.ee)
    app.r.m.ee[0x80a3]=0
    diff=audit(original,app.r.m.ee)
    assert diff['offsets']==['0x80a3'] and not diff['regions']['small_model_psu']['same']
    app.reset(original[:65536])
    assert len(app.r.m.ee)==262144 and app.r.m.ee[65536:]==bytes([255])*196608
    app.close()
print('PASS 8 banks, complete checkpoint, diff and legacy import')
