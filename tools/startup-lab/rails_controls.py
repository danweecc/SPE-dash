"""Isolate power selection from PSU code. Compare discharge gates in virtual shutdown."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,sys,json
from rails_map import fields,dis
from unicorn.mips_const import UC_MIPS_REG_GP


def probe(job):
    name,a,b,kind=job
    r=Rig((a,b))
    m,p=r.m,r.p
    if name.endswith('pk4'):
        m.ee[156]=61
    if kind=='flat':
        m.ee[0x80a3:0x80a6]=bytes([160]*3)
    p.port[6]=32768
    r.advance(1950)
    f=fields(dis(a))
    gp=m.u.reg_read(UC_MIPS_REG_GP)&65535
    data=[]
    def take(t):
        r.advance(t)
        data.append(dict(t=t,V=int.from_bytes(m.u.mem_read(gp+f['V'],2),'little'),
                 level=r.board.power_index,ra6=m.lines.get(0,0)>>6&1,sel=p.lines.get(6,0)&3,pm2=m.pm>>2&1,
                 pots=m.pots.copy(),lcd=m.screen()))
    if kind=='flat':
        r.press(13)
        take(2500)
        for i in range(4):
            r.press(11)
            take(r.time+600)
    else:
        p.adc[1]=39
        take(2450)
        r.press(10)
        take(7300)
        p.adc[1]=37
        take(8000)
        take(9600)
    return dict(file=name,kind=kind,data=data)


if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1),kind) for i,n,p in images(sys.argv[1])
          for kind in ['flat','off'] if (kind=='flat' and i in [6,7]) or (kind=='off' and i in [5,7])]
    with ProcessPoolExecutor(4) as pool,open('rails-controls.json','w') as f:
        json.dump(list(pool.map(probe,jobs)),f,indent=1)
