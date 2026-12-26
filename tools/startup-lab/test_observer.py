import unittest,tkinter as tk
from types import SimpleNamespace as NS
from observer import Observer,Inputs,Reference,Heat,profile,profiles
from observer_tab import ObserverTab
from test_pa_supply import fixture

class Tests(unittest.TestCase):
    def test_shadow(self):
        for sha,info in profiles().items():
            r=fixture(info,sha)
            o=Observer(r)
            x=profile(sha)
            def sample(t,ptt=True,drive=False,a=70,sw=False):
                return Inputs(t,ptt,drive,sw,(a,60,60,150,480,30))
            ref=Reference(x)
            ref.evaluate(sample(0,drive=True))
            self.assertFalse(ref.evaluate(sample(x['drive']-.5,drive=True))[0])
            self.assertIn('drive',ref.evaluate(sample(x['drive'],drive=True))[0])
            self.assertFalse(ref.evaluate(sample(1200,ptt=False,drive=True))[0])
            ref.evaluate(sample(1250,sw=True))
            self.assertIn('swr',ref.evaluate(sample(1250+x['swr'],sw=True))[0])
            self.assertIn('heat',ref.evaluate(sample(2400,a=400))[0])
            self.assertIn('heat',ref.evaluate(sample(2500,a=round((x['limits'][3]+1)/.322)))[0])
            self.assertFalse(ref.evaluate(sample(2600))[0])
            def tick(t,ptt=True,k7=True,bias=True,drive=False):
                o.observe(sample(t,ptt,drive),k7,bias,True,True,0,1)
            tick(0);tick(50)
            self.assertFalse(o.active)
            tick(51,k7=False)
            self.assertIn('bias without K7',o.active)
            tick(55,False);tick(90,False)
            self.assertIn('late TX release',o.active)
            tick(100,drive=True);tick(1800,drive=True)
            self.assertIn('drive OPERATE late',o.active)
            self.assertIn('drive bias late',o.active)
            o.reset()
            self.assertFalse(o.active)
    def test_heat_ui(self):
        root=tk.Tk()
        root.withdraw()
        try:
            for sha,p in profiles().items():
                r=fixture(p,sha)
                r.m.adc=[67]*16
                r.heat=r.observer=r.plant=None
                r.board.bad_temp=False
                r.board.faults=set()
                r.p.c=r.m.c
                f=tk.Frame(root)
                tab=ObserverTab(NS(r=r),f)
                tab.start();tab.observe()
                h=r.heat
                cool=Heat(r)
                for k in range(2000):
                    h.advance(.05,500,900,0)
                    cool.advance(.05,500,900,1)
                self.assertGreater(h.temp[0],cool.temp[0])
                self.assertGreater(h.temp[1],24)
                self.assertEqual(h.temp[2]>24,p['two'])
                self.assertGreater(h.temp[3],24)
                h.inject(r);tab.draw()
                self.assertNotEqual(r.m.adc[5],67)
                self.assertEqual(r.p.adc[8]!=17,p['two'])
                tab.release();tab.stop()
                self.assertEqual(r.p.adc,[17]*16)
                self.assertEqual(r.m.adc,[67]*16)
                f.destroy()
        finally:root.destroy()
if __name__=='__main__':unittest.main()
