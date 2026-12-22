"""Tk smoke tests with local firmware and temporary files only."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import panel


def test():
    root = panel.tk.Tk()
    root.withdraw()
    try:
        p = panel.Panel(root)
        for i in range(11):
            if not panel.available(i):
                continue
            p.pick.current(i+len(panel.legacy))
            p.reset()
            b = p.open_atu()
            root.update()
            assert len(b.view.get_children())==154
            b.scope.current(1)
            b.ant.current(5)
            b.hz.set('5487')
            b.tune()
            root.update()
            assert b.lab.slot==(1,6,275)
            b.mark()
            for key in (29,31,25,27,16):
                b.press(key)
            assert b.lab.working()==(15,60,1)
            b.save()
            assert not p.nv.report()['byte_requests']
            b.tx.set(True)
            b.press(6)
            b.save()
            assert p.nv.cells[0x1d039]==1
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/'backup.json'
                with patch('atu_panel.filedialog.asksaveasfilename',return_value=str(path)):
                    b.export()
                b.press(8)
                b.save()
                before = p.nv.cells.copy()
                with patch('atu_panel.filedialog.askopenfilename',return_value=str(path)), \
                     patch.object(b,'report') as preview, \
                     patch('atu_panel.messagebox.askyesno',side_effect=[False,True]):
                    b.restore()
                    assert p.nv.cells==before
                    b.restore()
                    assert preview.call_count==2
                    assert p.nv.cells.get(0x1d03a,0)==0
                    b.compare()
                    assert '1D039' in preview.call_args.args[1][0]
            b.win.destroy()
            print('PASS',i)
    finally:
        root.destroy()


if __name__=='__main__':
    with patch('atu_panel.messagebox.showerror',side_effect=AssertionError):
        test()
