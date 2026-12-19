"""Build a local LCD grid using the decoded STATUS and atlas geometry."""
from status_1k import decode
def render(m):
    b=m.packet()
    d=decode(b)
    p=m.page
    n=m.pos
    g=d['reported']
    def put(x,y,s):
        for j,c in enumerate(str(s)):
            if x+j<40:grid[y*40+x+j]={'°':170,'|':143,'─':141}.get(c,ord(c)-32)
    def center(y,s):put((40-len(s))//2,y,s)
    def clear(y):grid[y*40:y*40+40]=bytes(40)
    if p=='Home':
        grid=bytearray(360)
        center(1,'SPE  EXPERT  1K-FA')
        center(3,'OPERATE' if m.operate else 'STANDBY')
        center(4,'[CAT] REPORT      [SET] SETUP' if not m.operate else 'SIMULATED    NO RF')
    else:
        source={'Report':'CAT report','Info':'System info','Stored':'Storage notice'}.get(p,p)
        frame=n//m.width if p=='ANTENNA' else n
        grid=bytearray.fromhex(m.frames(source)[frame][1])
    if p=='Report':
        for j in (0,1):
            c=g['CAT'+str(j+1)]
            for y,(label,val) in enumerate([('CAT',c['interface']),('TYPE',c['model'] or '-'),
                ('BAUD',c['rate_code_label'] if c['interface'] in ('ICOM','KENWOOD','YAESU') and c['model'] not in ('VOLTAGE_BAND','BAND_DATA') else '-')],1):
                put(1+20*j,y,(label.ljust(4)+': '+val).ljust(18)[:18])
    if p=='Info':
        clear(2);center(2,'Simulated Rel. '+g['release'])
    if p in ('Home','Report','MANUAL TUNE'):
        for y in (5,6,7):clear(y)
        put(0,5,'─'*40)
        put(0,6,' IN   BAND    ANT     CAT    OUT   TEMP')
        put(1,7,d['input']);put(5,7,str(d['band_m'])+' m')
        put(13,7,d['active_antenna']);put(20,7,d['active_cat'][:8])
        put(29,7,'Full' if m.full else 'Half')
        put(35,7,str(b[25])+'°'+g.get('scale','C'))
    if p=='SET':
        x=29 if m.old else 24
        for y,f in enumerate(('contest','beep'),1):put(x,y,'On ' if g[f] else 'Off')
        if not m.old:
            put(24,3,g['startup'].ljust(8));put(24,4,'°'+g['scale'])
    if p=='ANTENNA':
        grid[320:]=bytes(40)
        for j,row in enumerate(m.antennas):
            x=[0,14,27][j//4]
            y=1+j%4
            put(x+7,y,'      ')
            for k,v in enumerate(row):
                pos=x+7+k*3
                put(pos,y,('NO' if v==4 else str(v+1)).rjust(2))
                if n==j*m.width+k:
                    for col in range(pos,pos+2):grid[320+col]=1<<y
        if n==m.width*10:
            for col in range(30 if m.old else 33,40):grid[320+col]=16
        clear(6);center(6,m.label())
    if p=='BACKLIGHT':
        put(12,3,'─'*16);put(12+round(b[8]*15/255),3,'|')
        center(4,str(b[8])+' / 255')
    if p=='MANUAL TUNE':
        for y in (1,2,3):clear(y)
        center(1,f'{int.from_bytes(b[20:22],"little")/1000:.3f} MHz    SUB BAND {b[19]}')
        center(2,f'L = {b[8]/10:.1f} uH')
        center(3,f'C MASK = {b[9]+256*b[10]:03X}h')
    return bytes(9)+bytes(grid)
