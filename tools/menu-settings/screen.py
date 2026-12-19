"""LCD frame helpers shared by library builder, reader and executor."""
def rows(b):
    return [''.join(chr(c + 32) if c < 95 else {174: '*', 170: '°'}.get(c, ' ') for c in b[j:j + 40]) for j in range(9, 329, 40)]
def spans(b):
    out = []
    at = b[329:369]
    for r in range(8):
        c = 0
        while c < 40:
            if at[c] & (1 << r):
                s = c
                while c < 40 and at[c] & (1 << r): c += 1
                out.append((r, s, c))
            else: c += 1
    return out
def focus(b):
    """(row, col, text) of the highlighted stop, or None."""
    sp = [x for x in spans(b) if x[0] not in (0, 6, 7)] or spans(b)
    if len(sp) != 1: return None if not sp else ('multi', sp)
    r, s, e = sp[0]
    return (r, s, rows(b)[r][s:e].strip())
def title(b):
    r = rows(b)
    t = r[0].strip()
    if t: return t
    if ('BAND' in r[6] and 'ANT' in r[6]) or any('EXPERT' in x for x in r[1:4]) or any('PA OUT' in x for x in r): return 'HOME'
    return r[1].strip() or '?'
def is_home(b):
    return title(b) == 'HOME' and not (b[8] & 0x20) == 0

def rows_g(b):
    """Like rows() but custom glyphs (separators, logos) become '|', so text runs can be split on them."""
    return [''.join(chr(c + 32) if c < 95 else {174: '*', 170: '°'}.get(c, '|') for c in b[j:j + 40]) for j in range(9, 329, 40)]
