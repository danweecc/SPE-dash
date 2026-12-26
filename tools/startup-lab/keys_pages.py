"""Differential page test. Force only the current page. Keep paired trials separate."""
from guard_cal import *
from service import spans
def trial(i,n,b,m):
    from emulator import builds,new
    d=dis(b);a=builds[i];u,_,writes=new(i)
    dispatch=int(m['dispatch'],16)
    page=0x8170+imm(d[dispatch-4])
    key=0x8170+int(m['key'].split('(')[0],0)
    assert 0<page<2000
    # Stub transport only. Record full page fills and ordinary byte writes separately from observed board logs.
    reader=a.get('reader',a['writer']+0x218);fill=a.get('fill',a['writer']+0xfc)
    def transport(c,pc,*_):
        address=c.reg_read(UC_MIPS_REG_A0)
        if pc==BASE+reader:c.mem_write(c.reg_read(UC_MIPS_REG_A1)&65535,bytes([255]))
        else:writes.extend(range(address,address+64))
    for off in [reader,fill]:
        if off:
            u.mem_write(0x1d000000+off,bytes.fromhex('0800e00321100000'))
            u.hook_add(UC_HOOK_CODE,transport,begin=BASE+off,end=BASE+off)
    init=u.context_save();ram=bytes(u.mem_read(0,65536))
    def one(p,k):
        u.context_restore(init);u.mem_write(0,ram);u.mem_write(page,bytes([p]))
        writes.clear()
        for reg,v in [(UC_MIPS_REG_SP,0xa000f000),(UC_MIPS_REG_RA,BASE+0x2ff00),(UC_MIPS_REG_V0,256+k)]:u.reg_write(reg,v)
        try:u.emu_start(BASE+a['start'],BASE+a['end'],count=450000)
        except Exception:pass
        pc=u.reg_read(UC_MIPS_REG_PC)-BASE
        result=bytearray(u.mem_read(0,0x2000));result[key]=0
        return pc,bytes(result),tuple(writes)
    for p in range(imm(d[dispatch])):
        ref=one(p,35)
        for k in range(18,35):
            pc,data,w=one(p,k)
            yield [n,f'{p:02X}',f'{k+256:03X}',hex(page),hex(pc),'ok' if pc in [a['end'],a['end']-4] else 'partial',int((pc,data,w)!=ref),spans(w),spans(j for j,(x,y) in enumerate(zip(data,ref[1])) if x!=y) if data!=ref[1] else '']
if __name__=='__main__':
    maps=json.load(open('keys-dispatch.json'))
    with open('keys-pages.csv','w',newline='') as f:
        w=csv.writer(f);w.writerow(['file','page_hex','event_hex','page_ram','stop','execution','diff_from_123','writer_arguments','ram_diff'])
        for i,n,p in images(sys.argv[1]):
            rows=list(trial(i,n,group(p,0),maps[n]))
            print(i,len(rows),sum(x[5]!='ok' for x in rows),[x[1]+'.'+x[2] for x in rows if x[6] and x[2]!='113'][:20],flush=True)
            w.writerows(rows);f.flush()
