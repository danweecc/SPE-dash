"""No firmware required. Exercise PA plant dynamics and the bench tab."""
import unittest,math
from types import SimpleNamespace as NS
from pa_supply import profiles,configure,Settings

def fixture(info,sha):
    m=NS(spec={'sha':sha},pots=[0,175],lines={5:2},c=NS(get=lambda k:0))
    p=NS(adc=[17]*16,lines={5:int(info['two']),6:1})
    r=NS(m=m,p=p,delta=18000)
    b=r.board=NS(live=True,r=r,supply=False,pa_model=None,trip=set(),alarm=False,pa=True,
                 eff=.55,limit=25,rc=False,record=lambda s:None)
    return r

class Test(unittest.TestCase):
    def test_feedback(self):
        self.assertEqual(sum(len(p['files']) for p in profiles().values()),31)
        for sha,p in profiles().items():
            r=fixture(p,sha)
            b=r.board
            old=r.p.adc[:]
            configure(b,Settings(p['volts'],p['codes'],rise=0,fall=100))
            q=b.pa_model
            for j in range(3):
                if p['two']:r.p.lines[6]=[3,1,0][j]
                else:r.m.pots[1]=p['codes'][j]
                q.step(b); q.inject(b)
                self.assertEqual(b.vout,p['volts'][j])
                self.assertEqual(r.p.adc[2],512 if p['taurus'] else 0)
                r.m.lines[5]=0
                q.step(b)
                self.assertAlmostEqual(q.draw(b,200),200)
                self.assertAlmostEqual((b.amps-.5)*b.vout*b.eff,200)
                self.assertLess(b.vout,p['volts'][j])
                self.assertLess(q.draw(b,2000),2000)
                self.assertLessEqual(b.amps,25)
                r.m.lines[5]=2
            b.pa=False
            q.step(b)
            self.assertAlmostEqual(q.rail,48*math.exp(-.005))
            self.assertEqual(q.draw(b,40),0)
            configure(b)
            self.assertEqual(r.p.adc,old)
    def test_inputs(self):
        for v in [(32,31,45),(1,2,math.nan),(0,1,3)]:
            with self.assertRaises(ValueError):Settings(v,())
        with self.assertRaises(ValueError):Settings((1,2,3),(1,1,5))
    def test_panel(self):
        import tkinter as tk
        from pa_tab import PATab
        root=tk.Tk()
        root.withdraw()
        try:
            ui=NS()
            for sha,p in profiles().items():
                ui.r=fixture(p,sha)
                frame=tk.Frame(root)
                tab=PATab(ui,frame)
                tab.apply()
                ui.r.board.pa_model.step(ui.r.board)
                tab.draw()
                self.assertIn('AN1',tab.live.cget('text'))
                frame.destroy()
        finally:root.destroy()
if __name__=='__main__':unittest.main()
