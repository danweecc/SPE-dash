"""Offline behavioral model of the original Expert 1K-FA. No firmware or I/O."""
from pathlib import Path
from copy import deepcopy
import json

profiles=json.loads(Path(__file__).with_name('legacy.json').read_text())
bands=[160,80,40,30,20,17,15,12,10,6]
freq=[1850,3600,7100,10120,14200,18100,21200,24930,28400,50100]
keys=dict(zip('i-+ac<>slLkCt',range(0x28,0x35)))
keys.update(x=0x18,m=0x1a,d=0x1b,o=0x1c)
def changes(a,b):
    return {k:[v,b[k]] for k,v in a.items() if v!=b[k]}

class Model:
    def __init__(self,rev=2):
        if rev not in (1,2):raise ValueError('Choose revision 1 or 2')
        self.rev=rev
        self.old=rev==1
        self.pages=profiles[rev-1]['pages']
        self.width=1 if self.old else 2
        self.context={'Home':0,'Report':3,'Info':3,'Stored':6 if self.old else 5,
            'SET':7 if self.old else 6,'ANTENNA':8 if self.old else 7,
            'CAT':9 if self.old else 8,'YAESU':10 if self.old else 9,
            'ICOM':11 if self.old else 10,'TEN-TEC':11,'Rate':12,'MANUAL TUNE':13,'BACKLIGHT':14}
        self.saved={'CONTEST':0,'BEEP':1,'BACKLIGHT':180}
        if not self.old:self.saved.update({'START':0,'TEMP.':1})
        for i in (1,2):
            self.saved[f'CAT{i}']=[i,0,3]
            self.saved[f'ANT{i}']=[[0,1][:self.width] for _ in bands]
            self.saved[f'SLOT{i}']=[0]*10
            self.saved[f'TUNE{i}']=[[0,0] for _ in bands]
        self.events=[]
        self.reset()
        self.mark()

    def reset(self):
        self.work=deepcopy(self.saved)
        self.input=1
        self.band=0
        self.full=0
        self.operate=self.saved.get('START',0)
        self.go('Home')
        self.note='Model reset from saved settings'
        self.events.append(dict(key='r',page='Home'))

    def mark(self):
        self.before=deepcopy(self.saved)
        self.events=[]

    def report(self):
        return dict(format='SPE-1K-behavior-v1',revision=self.rev,baseline=self.before,
                    saved=self.saved,working=self.work,changes=changes(self.before,self.saved),
                    pending=changes(self.saved,self.work),events=self.events)

    def export(self,path):
        with Path(path).open('x') as f:json.dump(self.report(),f,indent=2)

    def load(self,path):
        doc=json.loads(Path(path).read_text())
        if doc.get('format')!='SPE-1K-behavior-v1' or doc.get('revision')!=self.rev:
            raise ValueError('Select the matching 1K revision')
        data=doc['saved']
        if data.keys()!=self.saved.keys():raise ValueError('Configuration shape mismatch')
        def check(v,limit):
            if type(v)!=int or not 0<=v<limit:raise ValueError('Invalid setting')
        for name,v in data.items():
            if name.startswith('CAT'):
                c,t,r=v
                check(c,6 if self.old else 8)
                check(t,{1:2,3:15}.get(c,4 if c==4 and not self.old else 1))
                check(r,4)
            elif name.startswith(('ANT','SLOT','TUNE')):
                if type(v)!=list or len(v)!=10:raise ValueError('Ten bands required')
                for row in v:
                    if name.startswith('SLOT'):check(row,self.width)
                    elif name.startswith('ANT'):
                        if len(row)!=self.width:raise ValueError('Wrong slots')
                        for ant in row:check(ant,5)
                    else:
                        l,c=row
                        check(l,128);check(c,1024)
            else:check(v,256 if name=='BACKLIGHT' else 2)
        self.saved=data
        self.reset()
        self.mark()

    def go(self,page,pos=0):
        self.page=page
        self.pos=pos

    @property
    def cat(self):return self.work[f'CAT{self.input}']
    @property
    def tune(self):return self.work[f'TUNE{self.input}'][self.band]
    @property
    def slots(self):return self.work[f'SLOT{self.input}']
    @property
    def antennas(self):return self.work[f'ANT{self.input}']
    def frames(self,page):
        name=page+' · Input '+str(self.input)
        return self.pages[name if name in self.pages else page]['frames']
    def item(self,page,n):return self.frames(page)[n][0]
    def label(self):
        if self.page in ('Home','Info','Report','Stored','MANUAL TUNE'):return self.page
        if self.page=='BACKLIGHT':return str(self.work['BACKLIGHT'])
        if self.page=='ANTENNA':
            j,k=divmod(self.pos,self.width)
            return 'SAVE' if j==10 else f'{bands[j]} m slot {k+1}'
        return self.item(self.page,self.pos)

    def save(self):
        self.note='Assumed model commit'
        self.saved=deepcopy(self.work)
        self.go('Stored')

    def event(self,key):
        p=self.page
        if key=='x':return False
        if p=='Stored':
            self.go('Home')
            p='Home'
        if p=='Home':
            if key=='c':self.go('Report')
            elif key=='i':self.input=3-self.input
            elif key in '+-':self.band=(self.band+(1 if key=='+' else -1))%10
            elif key=='a' and not self.old:self.slots[self.band]^=1
            elif key=='o':self.operate^=1
            elif key=='m':self.full^=1
            elif key=='s' and not self.operate:self.go('SET')
            else:return False
        elif p in ('Report','Info'):
            if key!='c':return False
            self.go('Info' if p=='Report' else 'Home')
        elif key in '<>':
            delta=1 if key=='>' else -1
            if p=='BACKLIGHT':self.work[p]=max(0,min(255,self.work[p]+delta))
            elif p=='MANUAL TUNE':return False
            else:
                size=10*self.width+1 if p=='ANTENNA' else len(self.frames(p))
                self.pos=(self.pos+delta)%size
        elif p=='MANUAL TUNE':
            if key=='s':
                self.tune[:]=self.start_tune
                self.go('Home')
            elif key=='t':self.save()
            elif key in 'lLkC':
                j=int(key in 'kC')
                self.tune[j]=max(0,min([127,1023][j],self.tune[j]+(1 if key.isupper() else -1)))
            else:return False
        elif key!='s':return False
        elif p=='SET':
            item=self.label()
            if item=='QUIT':self.save()
            elif item=='CAT':self.go(item,self.cat[0])
            elif item=='ANTENNA':self.go(item,self.band*self.width+self.slots[self.band])
            elif item=='MANUAL TUNE':
                self.start_tune=self.tune.copy()
                self.go(item)
            elif item=='BACKLIGHT':self.go(item)
            else:self.work[item]^=1
        elif p=='ANTENNA':
            j,k=divmod(self.pos,self.width)
            if j==10:self.save()
            else:
                self.antennas[j][k]=(self.antennas[j][k]+1)%5
                self.slots[j]=k
                if self.antennas[j][k]==4:self.note='NO may erase tuning memories on hardware. Effect unmodelled.'
        elif p=='CAT':
            choice=self.label()
            if self.cat[0]!=self.pos:self.cat[:]=[self.pos,0,3]
            if choice in ('ICOM','YAESU','TEN-TEC'):self.go(choice,self.cat[1])
            elif choice=='KENWOOD':self.go('Rate',self.cat[2])
            else:self.save()
        elif p in ('ICOM','YAESU','TEN-TEC'):
            self.cat[1]=self.pos
            if p=='TEN-TEC' or self.label() in ('BAND_DATA','VOLTAGE_BAND'):self.save()
            else:self.go('Rate',self.cat[2])
        elif p=='Rate':
            self.cat[2]=self.pos
            self.save()
        elif p=='BACKLIGHT':self.save()
        else:return False
        return True

    def press(self,key):
        if key=='r':self.reset();return self.packet()
        if key not in keys:raise ValueError('Unknown key')
        previous=self.page
        self.note=''
        ok=self.event(key)
        if not ok:self.note='Unverified action blocked. No OFF or DISPLAY save/cancel assumption.'
        raw=self.packet()
        self.events.append(dict(key=key,source=previous,page=self.page,label=self.label(),
            accepted=ok,commit=ok and self.page=='Stored',note=self.note,status=raw.hex()))
        return raw

    def exchange(self,cmd):
        if cmd==bytes.fromhex('555555018181'):return self.packet()
        if len(cmd)!=7 or cmd[:5]!=bytes.fromhex('5555550210') or sum(cmd[4:6])%256!=cmd[6]:
            raise ValueError('Bad KEY_ON packet')
        table={v:k for k,v in keys.items()}
        if cmd[5] not in table:raise ValueError('Unknown key code')
        return self.press(table[cmd[5]])

    def packet(self):
        b=bytearray(35)
        w=self.work
        p=self.page
        b[:4]=bytes.fromhex('aaaaaa1e')
        b[4]=128 if self.old else 160+w['START']
        b[5]=128*w.get('TEMP.',0)+64*w['BEEP']+32*w['CONTEST']+16*self.full+2*self.operate
        b[6]=1 if p=='Home' and self.operate else self.context[p]
        if p in ('Report','Info'):
            b[7:13]=bytes(w['CAT1']+w['CAT2'])
            b[13:17]=bytes([7,7,7,70])
        elif p=='ANTENNA':
            if self.old:
                b[8]=self.pos
                for j,row in enumerate(self.antennas):b[9+j//2]|=row[0]<<(4 if j%2==0 else 0)
            else:
                b[7]=self.pos//2
                for j,(a,c) in enumerate(self.antennas):b[8+j]=a+16*c+128*self.slots[j]
        elif p=='MANUAL TUNE':
            b[8]=self.tune[0]
            b[9:11]=self.tune[1].to_bytes(2,'little')
        elif p=='BACKLIGHT':b[8]=w[p]
        else:b[8]=self.pos
        b[18]=16*self.band+self.input-1
        b[19]=[6,32,60,70,76,82,90,96,102,120][self.band]
        b[20:22]=freq[self.band].to_bytes(2,'little')
        b[22]=16*self.cat[0]+self.antennas[self.band][self.slots[self.band]]
        b[25]=25 if w.get('TEMP.',1) else 77
        b[34]=sum(b[4:34])%256
        return bytes(b)

if __name__=='__main__':
    import argparse
    from status_1k import decode
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--version',action='version',version='SPE Menu Lab '+Path(__file__).with_name('VERSION').read_text().strip())
    p.add_argument('--rev',type=int,choices=[1,2],default=2)
    p.add_argument('--keys',required=True)
    p.add_argument('--load')
    p.add_argument('--save')
    p.add_argument('--out')
    args=p.parse_args()
    m=Model(args.rev)
    if args.load:m.load(args.load)
    records=[]
    for key in args.keys:
        b=m.press(key)
        records.append(b)
        print(key,m.page,m.label(),decode(b)['setup'],m.note)
    if args.save:m.export(args.save)
    if args.out:
        with Path(args.out).open('xb') as f:f.write(b''.join(records))
