"""Sustained single-channel tests. Deliberately no RF ADC stimulus."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,sys,json
from unicorn.mips_const import UC_MIPS_REG_GP
from rails_map import fields
from fw import dis


def test(job):
    name,a,b,v,i,rf=job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith('pk4'):
        m.ee[156]=61
    f=fields(dis(a))
    r.advance(1950)
    r.press(13)
    r.advance(2500)
    r.setptt(1)
    m.adc[0]=rf
    p.adc[1]=v
    p.adc[2]=i
    gp=m.u.reg_read(UC_MIPS_REG_GP)&65535
    def word(off):
        return int.from_bytes(m.u.mem_read((gp+off)&65535,2),'little')
    rows=[]
    for t in range(2600,7601,100):
        r.advance(t)
        rows.append([t,word(f['V']),word(f['I']),m.lines[5]>>1&1,p.lines[5]&1,m.led,
                     '|'.join(x.strip(' ~') for x in m.screen()[:5])])
    return dict(name=name,v=v,i=i,rf=rf,rows=rows)


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),v,i,rf) for j,n,p in images(sys.argv[1]) if j in [5,6,7,8]
          for v,i,rf in ([(500,650 if j==6 else 149,0),(500,651 if j==6 else 149,100)] if '--boundary' in sys.argv else [(500,651 if j==6 else 148,0),(1023,512 if j==6 else 0,0)])]
    with ProcessPoolExecutor(4) as pool, open("rails-boundary.jsonl" if "--boundary" in sys.argv else "rails-hold.jsonl","w") as f:
        for d in pool.map(test,jobs):
            f.write(json.dumps(d)+'\n')
            f.flush()
            print(d['name'],d['rows'][-1],flush=True)
