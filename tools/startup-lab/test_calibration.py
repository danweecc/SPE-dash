import unittest,tkinter as tk
from types import SimpleNamespace as NS
from calibration import profiles,inspect,window,records
class Tests(unittest.TestCase):
    def test_boundaries(self):
        for sha,p in profiles().items():
            ee=bytearray([255])*262144
            original=bytes(ee)
            raw=inspect(sha,ee)
            self.assertEqual(original,ee)
            self.assertEqual(len(raw['next_writes']),4 if p['t']['flags'][1][1] else 0)
            ee[0x80df:0x80e1]=bytes(2)
            ee[0x80dd:0x80df]=(800).to_bytes(2,'little')
            for r in p['t']['rows']:
                if r['field'].startswith('P0 MAX'):ee[r['ee']]=5
                if r['field']=='I gain':ee[r['ee']]=49
            rows={x['field']:x for x in inspect(sha,ee)['rows']}
            self.assertEqual(rows['I offset']['expected'],-1)
            self.assertIn('fallback',rows['I gain']['result'])
            if 'V gain' in rows:self.assertEqual(rows['V gain']['expected'],800)
            self.assertEqual('wrap' in rows['P0 MAX 0']['result'],p['cold']>5)
            for code,selectors in p['t']['selector_runs'].items():
                ram=bytearray(8192);ram[p['t']['selector']]=selectors[0]
                val=next(x for x in inspect(sha,ee,ram)['rows'] if x['field']=='P1 MAX')
                self.assertEqual(val['expected'],next(x['fallback'] for x in p['t']['rows'] if x['field']=='P1 MAX'))
        self.assertEqual(sum(len(p['names']) for p in profiles().values()),31)
        with self.assertRaises(ValueError):inspect(sha,b'')
    def test_ui(self):
        root=tk.Tk();root.withdraw()
        try:
            for sha in profiles():
                m=NS(ee=bytes(262144),spec={'sha':sha},changes=[],u=NS(mem_read=lambda a,n:bytes(n)))
                w=window(NS(root=root,r=NS(m=m,time=0)))
                w.withdraw();root.update_idletasks();w.destroy()
        finally:root.destroy()
    def test_cancellation(self):
        for row in records('cal-no'):
            last=row['states'][-1]
            self.assertEqual((last['gate'],last['marker'],last['writes']),(0,255,[]))
        for row in records('cal-zero'):
            self.assertIn('*',row['states'][0]['lcd'])
            self.assertEqual(row['states'][-1]['gate'],1)
if __name__=='__main__':unittest.main()
