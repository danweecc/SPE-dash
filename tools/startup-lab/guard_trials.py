"""Offline CPU-pair single-fault and recovery runs. Time in lab ticks."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,sys,json
from pathlib import Path
import csv

cases=['drive','swrpin','both','AL','hot','peer0','peer8','loweff','reflected','overdrive','forward','link','nominal']
def trial(job):
    name,a,b,test=job
    r=Rig((a,b))
    m,p=r.m,r.p
    tau=name.endswith('pk4')
    if tau:m.ee[156]=61
    m.adc[5]=75
    p.adc[1:3]=[500,512 if tau else 0]
    from lab import PC
    advance=r.advance
    def guarded(t):
        try:advance(t)
        except Exception as e:
            raise RuntimeError(str((r.time,hex(m.u.reg_read(PC)),hex(p.u.reg_read(PC)),str(e),screens,changes))) from None
    screens={};changes=[]
    r.advance=guarded
    r.advance(1950)
    r.press(13)
    r.advance(2500)
    r.setptt(1)
    def state():
        w=next((v for _,t,v,*_ in reversed(r.trace) if v>>26==35),0)
        return [m.lines.get(5,0)>>1&1,m.lines.get(6,0)&3,p.lines.get(5,0)&1,m.pm>>2&1,w>>6&1,w>>4&3,m.led,m.lines.get(0,0)>>6&1]
    changes=[]
    screens={}
    def sample(t,key=''):
        r.advance(t)
        s=state()
        if not changes or changes[-1][1:]!=s:changes.append([t]+s)
        if key:screens[key]='|'.join(x.strip(' ~') for x in m.screen())
    sample(2650,'tx')
    if test in ['drive','both']:r.board.faults.add('Drive trip')
    if test in ['swrpin','both']:r.board.faults.add('SWR trip')
    if test=='rd9':r.board.faults.add('RD9 low')
    if test=='AL':r.board.faults.add('AL high')
    if test=='hotter':m.adc[5]=400
    if test=='hot':m.adc[5]=310
    if test=='peer0':p.adc[0]=310
    if test=='peer8':p.adc[8]=310
    if test=='loweff':p.adc[2]=651 if tau else 149
    if test in ['reflected','swrpin']:m.adc[:4]=[350,190 if test=='reflected' else 0,350,0]
    if test=='forward':m.adc[0]=1023
    if test=='overdrive':m.adc[2]=1023
    if test=='link':r.link=False
    end=2650+dict(rd9=4900,loweff=3700,reflected=6100,hotter=4000,hot=4000,peer0=2700,peer8=2700).get(test,1800)
    for t in range(2651,2681):sample(t)
    for t in range(2700,end,50):sample(t,'early' if t==3250 else '')
    sample(end,'held')
    m.adc[:4]=[0]*4
    m.adc[5]=75
    p.adc[0]=p.adc[8]=0
    p.adc[2]=512 if tau else 0
    r.board.faults.clear()
    r.link=True
    sample(end+300,'clear')
    r.setptt(0)
    sample(end+950,'rx')
    r.setptt(1)
    sample(end+1200,'retry')
    return dict(file=name,test=test,end=end,changes=changes,screens=screens,final=state())
def safe(job):
    try:return trial(job)
    except Exception as e:return dict(file=job[0],test=job[-1],error=str(e))
if __name__=='__main__':
    builds=[(n,group(p,0),group(p,1)) for _,n,p in images(sys.argv[1])]
    jobs=[(*b,c) for c in cases for b in builds]
    dest=Path('guard-trials.jsonl')
    done={(x['file'],x['test']) for x in map(json.loads,dest.read_text().splitlines())} if dest.exists() else set()
    jobs=[j for j in jobs if (j[0],j[-1]) not in done]
    with ProcessPoolExecutor(10) as pool,open(dest,'a') as f:
        for j,x in enumerate(pool.map(safe,jobs)):
            f.write(json.dumps(x)+'\n')
            f.flush()
            if j%25==7:print(j,x['test'],x.get('screens',{}).get('held','error'),flush=True)
