"""Offline SPE 09_11_21_B_V3 reply decoder. Python 3.9+, standard library only.
One isolated reply at a time. No serial port access. Run with --help.
"""
import argparse
import csv
import json
import re
from pathlib import Path

SYNC = b'\xaa'*3
HEADER = ['BAND'] + [f'{name}-{level}' for level in 'LMH'
                     for name in ('PWOUT','IPA','PWIN','MUL')]
FIELDS = ('model standby_operate tx_rx bank input band antenna rx_antenna level '
          'watts swr_atu swr_ant voltage current temp_upper temp_lower temp_combiner warning alarm').split()

def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)

def decode(b, command=None):
    """command is the integer request code, recommended for distinguishing 81/94."""
    if b.startswith(b'BAND,'):
        require(command in (None,0x99), 'unexpected table')
        require(b.endswith(b'\nS'), 'incomplete table')
        rows = list(csv.reader(b[:-1].decode('ascii').splitlines()))
        require(rows[0] == HEADER, 'unknown table columns')
        out = []
        for row in rows[1:]:
            if len(row)==14 and row[-1]=='':
                row.pop()
            require(len(row)==13, 'wrong column count')
            out.append(dict(zip(HEADER, [x.strip() or None for x in row])))
        return dict(kind='table', rows=out)
    require(len(b)>=4 and b.startswith(SYNC), 'missing reply header')
    n=b[3]
    if n==1:
        require(len(b)==6 and b[4]==b[5] and command in (None,b[4]),'bad or unexpected echo')
        return dict(kind='echo', key=f'{b[4]:02X}')
    if n==2:
        if command==0x81 or (command is None and b[4:6]==b'\xfd\x02'):
            require(len(b)==8 and b[4:6]==b'\xfd\x02' and b[6]<8 and b[7]==2+b[6], 'bad 81 reply')
            return dict(kind='81', value=b[6])
        require(command in (None,0x94), 'unexpected 02 reply')
        require(len(b)>=9, 'short 94 reply, possible firmware NUL truncation')
        total=sum(b[4:6])
        require(b[6:]==total.to_bytes(2 if total>255 else 1,'little')+b'\r\n','bad 94 checksum or ending')
        sn=int.from_bytes(b[4:6],'big')
        return dict(kind='serial', number=sn, placeholder=(sn==9999))
    if n==0x43:
        require(command in (None,0x90),'unexpected status')
        require(len(b) in (73,76) and b[73:] in (b'',b',\r\n'),'short or malformed status')
        require(sum(b[4:71])==int.from_bytes(b[71:73],'little'),'bad status checksum')
        values=b[4:71].decode('ascii').split(',')
        require(len(values)==21 and values[0]==values[-1]=='','unexpected CSV layout')
        result=dict(zip(FIELDS,values[1:-1]))
        return dict(kind='status',fields=result,upper_temp_raw=result['temp_upper'])
    if n==0x6a:
        require(command in (None,0x80),'unexpected LCD')
        require(len(b) in (371,376,378) and b[3:8]==bytes.fromhex('6a 01 95 fe 01'),'bad LCD length or header')
        require(sum(b[7:369])==int.from_bytes(b[369:371],'little'),'bad LCD checksum')
        f=b[8]
        flags={name: not bool(f&mask) for mask,name in
               [(8,'tx'),(16,'operate'),(32,'setup'),(64,'tune'),(128,'warning')]}
        rows=[''.join(chr(c+32) if c<95 else '·' for c in b[p:p+40]) for p in range(9,329,40)]
        match=re.search(r'\b\d\d_\d\d_\d\d_[A-Za-z0-9_]+',' '.join(rows))
        attr=[''.join('#' if c&(1<<r) else '.' for c in b[329:369]) for r in range(8)]
        return dict(kind='lcd',flags_hex=f'{f:02X}',flags=flags,rows=rows,
                    attributes=attr,firmware=match.group() if match else None,
                    suffix_hex=b[371:].hex(' '),glyphs_hex=b[9:329].hex())
    raise ValueError(f'unrecognized reply type {n:02X}')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--hex',help='hex bytes for one reply')
    g.add_argument('--file',type=Path,help='one raw binary reply or complete 99 export')
    p.add_argument('--command',type=lambda s:int(s,16),help='hex request code, e.g. 94')
    a=p.parse_args()
    try:
        print(json.dumps(decode(a.file.read_bytes() if a.file else bytes.fromhex(a.hex),a.command),indent=2,ensure_ascii=False))
    except (ValueError,OSError) as e:
        p.error(str(e))
