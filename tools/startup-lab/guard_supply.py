"""Full paired startup, RF0, three PTT levels and release with PA ADC feedback."""
from pa_matrix import Rig,images,group,ProcessPoolExecutor,sys,json
from pa_supply import profiles,configure,Settings
from rails_map import fields,dis
from unicorn.mips_const import UC_MIPS_REG_GP

def run(job):
    name,a,b=job
    r=Rig((a,b))
    m,p=r.m,r.p
    info=profiles()[m.spec['sha']]
    assert name in info['files']
    f=fields(dis(a))
    if info['taurus']:m.ee[156]=100 if name.endswith('pk5') else 61
    old=list(p.adc)
    board=r.board
    cfg=Settings(info['volts'],info['codes'],rise=35,fall=90,bias=.5,load=3)
    configure(board,cfg)
    q=board.pa_model
    rows=[]
    def sample(tag,dt):
        r.advance(r.time+dt)
        gp=m.u.reg_read(UC_MIPS_REG_GP)&65535
        def value(k):return int.from_bytes(m.u.mem_read(gp+f[k],2),'little')
        rows.append(dict(tag=tag,t=r.time,level=board.power_index,cmd=q.command,enabled=q.enabled,
                     target=q.target,volts=round(board.vout,3),amps=round(board.amps,3),
                     adc=p.adc[1:3],vi=[value('V'),value('I')],RF1=m.lines[5]>>1&1,
                     tx=m.c.get(info['tx'])&255,operate=m.c.get(info['op'])&255,screen=m.screen()[-1]))
    sample('boot',1950)
    r.press(13)
    sample('operate',550)
    seen=set()
    for j in range(4):
        if j:
            r.press(11)
            sample('power',530)
        if board.power_index in seen:continue
        r.setptt(1)
        sample('tx',360)
        seen.add(board.power_index)
        r.setptt(0)
        sample('rx',300)
        if len(seen)==3:break
    board.pa=False
    sample('decay',90)
    sample('off',660)
    configure(board)
    assert old==p.adc
    return dict(file=name,rows=rows)

if __name__=='__main__':
    jobs=[(n,group(p,0),group(p,1)) for _,n,p in images(sys.argv[1])]
    with ProcessPoolExecutor(4) as pool,open('guard-supply.jsonl','w') as out:
        for x in pool.map(run,jobs):
            out.write(json.dumps(x)+'\n')
            out.flush()
            print(x['file'],[s['target'] for s in x['rows'] if s['tag']=='tx'],flush=True)
