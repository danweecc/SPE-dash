"""Decode 35-byte STATUS records offline. No emulator dependency."""
from pathlib import Path
import json
PAGES=json.loads(Path(__file__).with_name('legacy.json').read_text())
BANDS=(160,80,40,30,20,17,15,12,10,6)
def antenna(n):return ['ANT1','ANT2','ANT3','ANT4','NO'][n] if n<=4 else f'unknown {n}'

def decode(b):
    if len(b)!=35 or b[:4]!=bytes.fromhex('aaaaaa1e') or sum(b[4:34])%256!=b[34]:
        raise ValueError('Bad STATUS framing or checksum')
    if b[4] not in (128,160,161) or (b[18]&15)>1:raise ValueError('Unknown revision or input')
    old=b[4]==128
    rev=1 if old else 2
    pages=PAGES[rev-1]['pages']
    def lookup(name,n):
        group=pages.get(name+' · Input 1')
        if group and n<len(group['frames']):return group['frames'][n][0]
        return f'unknown {n}'
    ctx=b[6]
    u=b[7:18]
    inp=1+(b[18]&15)
    band=b[18]>>4
    out=dict(revision=rev,context=ctx,input=inp,setup=u.hex(' '),flags=b[5],
             band_m=BANDS[band] if band<10 else None,active_cat=lookup('CAT',b[22]>>4),
             active_antenna=antenna(b[22]&15),reported={},preview={})
    g=out['reported']
    g.update(beep=bool(b[5]&64),contest=bool(b[5]&32))
    if not old:g.update(startup='Operate' if b[4]&1 else 'Standby',scale='C' if b[5]&128 else 'F')
    fields=out['preview']
    menus=({7:'SET',9:'CAT',10:'YAESU',11:'ICOM',12:'Rate'} if old else
           {6:'SET',8:'CAT',9:'YAESU',10:'ICOM',11:'TEN-TEC',12:'Rate'})
    if ctx==3:
        for i in (0,1):
            c,t,r=u[3*i:3*i+3]
            name=lookup('CAT',c)
            g['CAT'+str(i+1)]=dict(codes=[c,t,r],interface=name,
                model=lookup(name,t) if name in ('ICOM','TEN-TEC','YAESU') else None,
                rate_code_label=lookup('Rate',r))
        if all(x<0x9a and x%16<10 for x in u[6:9]) and 65<=u[9]<=90:
            g['release']=u[6:9].hex('_')+'_'+chr(u[9])
    elif old and ctx==5 and u[0] in (0,1):
        pairs=[]
        for v in u[1:]:
            a,j=(v>>4,v&15) if not u[0] else (v&15,v>>4)
            pairs.append([BANDS[j] if j<10 else None,antenna(a)])
        g['band_report_input'+str(inp)]=pairs
    elif ctx==(8 if old else 7):
        out['cursor']=u[1] if old else u[0]
        values={}
        for j,m in enumerate(BANDS):
            if old:values[str(m)]=antenna((u[2+j//2]>>(0 if j%2 else 4))&15)
            else:
                v=u[1+j]
                values[str(m)]=dict(slots=[antenna(v&7),antenna((v>>4)&7)],default=1+(v>>7))
        fields['antenna_input'+str(inp)]=values
    elif ctx in menus:
        name=menus[ctx]
        out.update(cursor=u[1],menu=name,highlight=lookup(name,u[1]))
    elif ctx==13:
        fields[f'tune_input{inp}_subband{b[19]}']=dict(L_tenths_uH=u[1],C_mask=u[2]+256*u[3])
    elif ctx==14:fields['backlight']=u[1]
    return out

def inspect(records):
    result={'observations':{},'frames':[]}
    for number,b in enumerate(records,1):
        item=decode(b)
        if result['frames'] and item['revision']!=result['frames'][0]['revision']:
            raise ValueError('Separate the two protocol revisions')
        result['frames'].append(item)
        for group in ('reported','preview'):
            for field,value in item[group].items():
                result['observations'].setdefault(field,[]).append(dict(frame=number,context=item['context'],
                    active_input=item['input'],kind=group,value=value))
    return result

if __name__=='__main__':
    import sys
    records=[]
    for arg in sys.argv[1:]:
        data=Path(arg).read_bytes()
        if not data or len(data)%35:raise ValueError('Expected complete 35-byte records')
        records.extend(data[i:i+35] for i in range(0,len(data),35))
    print(json.dumps(inspect(records),indent=2))
