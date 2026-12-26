"""Locate direct CPU1 marker writes. Does not rule out indirect access."""
from guard_cal import dis,imm,images,group,sys,json
from calibration import records
def sites(b,a,c):
    mark=a['marker']
    d=dis(b)
    literal=[k for k,v in d.items() if v=='addiu $a0, $zero, '+mark and
        any(d.get(j,'').startswith(('jal ','j ')) and (imm(d[j])&0x7ffff)==int(c['write'],16) for j in range(k-4,k+24,4))]
    mirror=a['reads'][mark][0]
    save,accept,clear=literal
    assert d[clear+8]=='addiu $a1, $zero, 0xff'
    assert d[accept+4]=='addiu $a1, $zero, 1'
    assert d[save-16]=='lbu $a1, '+hex(mirror-0x8170)+'($gp)'
    assert clear-8==int(c['bulk']['callers'][0],16)
    return dict(file=a['file'],marker=mark,save=hex(save),accept=hex(accept),clear=hex(clear),
        bulk=hex(clear-8),mirror=hex(mirror),mirror_references={hex(k):v for k,v in d.items() if
            v.endswith(hex(mirror-0x8170)+'($gp)') or v.endswith('$gp, '+hex(mirror-0x8170))})
if __name__=='__main__':
    with open('cal-marker.jsonl','w') as f:
        for (i,n,p),a,c in zip(images(sys.argv[1]),records('cal-accept'),records('guard-cal')):
            if not a['marker']:continue
            assert n==a['file']==c['file']
            print(json.dumps(sites(group(p,0),a,c)),file=f)
