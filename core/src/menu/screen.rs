//! LCD frame helpers. A frame is the amp's full reply to host command 0x80: 8 header bytes, a flag
//! byte (index 8), 8 rows of 40 characters (index 9..329) and one highlight bitmask byte per column
//! (index 329..369, bit r = row r is shown inverse).

pub const FRAME_LEN: usize = 369;

fn ch(c: u8, glyph: char) -> char {
    if c < 95 {
        (c + 32) as char
    } else {
        match c {
            174 => '*',
            170 => '°',
            _ => glyph,
        }
    }
}

fn row_with(f: &[u8], r: usize, glyph: char) -> Vec<char> {
    let start = 9 + r * 40;
    (start..start + 40).map(|i| ch(*f.get(i).unwrap_or(&0), glyph)).collect()
}

/// The 8 text rows; custom glyphs (logos, separators) become spaces.
pub fn rows(f: &[u8]) -> Vec<String> {
    (0..8).map(|r| row_with(f, r, ' ').into_iter().collect()).collect()
}

/// Like `rows`, but custom glyphs become '|' so text runs can be split on them.
pub fn rows_g(f: &[u8]) -> Vec<String> {
    (0..8).map(|r| row_with(f, r, '|').into_iter().collect()).collect()
}

/// Characters `s..e` of row `r` (by character, as on the LCD).
pub fn cut(row: &str, s: usize, e: usize) -> String {
    row.chars().skip(s).take(e.saturating_sub(s)).collect()
}

/// Highlighted runs as (row, first column, end column).
pub fn spans(f: &[u8]) -> Vec<(usize, usize, usize)> {
    let at: Vec<u8> = (329..369).map(|i| *f.get(i).unwrap_or(&0)).collect();
    let mut out = Vec::new();
    for r in 0..8 {
        let mut c = 0;
        while c < 40 {
            if at[c] & (1 << r) != 0 {
                let s = c;
                while c < 40 && at[c] & (1 << r) != 0 {
                    c += 1;
                }
                out.push((r, s, c));
            } else {
                c += 1;
            }
        }
    }
    out
}

/// (row, column, text) of the single highlighted stop. None when nothing or more than one run is
/// highlighted (rows 0, 6 and 7 are ignored when another row has a highlight).
pub fn focus(f: &[u8]) -> Option<(usize, usize, String)> {
    let all = spans(f);
    let body: Vec<_> = all.iter().copied().filter(|x| ![0, 6, 7].contains(&x.0)).collect();
    let sp = if body.is_empty() { all } else { body };
    if sp.len() != 1 {
        return None;
    }
    let (r, s, e) = sp[0];
    Some((r, s, cut(&rows(f)[r], s, e).trim().to_string()))
}

/// The screen's title: row 0, or HOME for the operating screen, or row 1.
pub fn title(f: &[u8]) -> String {
    let r = rows(f);
    let t = r[0].trim();
    if !t.is_empty() {
        return t.to_string();
    }
    if (r[6].contains("BAND") && r[6].contains("ANT"))
        || r[1..4].iter().any(|x| x.contains("EXPERT"))
        || r.iter().any(|x| x.contains("PA OUT"))
    {
        return "HOME".into();
    }
    let t1 = r[1].trim();
    if t1.is_empty() { "?".into() } else { t1.to_string() }
}

/// The amp shows CAT ERROR (its radio CAT link failed). The firmware puts this message on the home
/// screen, and when the error newly appears it first drops the amp out of any menu to the home
/// screen (1.3K firmware 09_11_21_B_V3), so a menu job cannot carry on through it.
pub fn cat_error(f: &[u8]) -> bool {
    rows(f).iter().any(|r| r.contains("CAT ERROR"))
}

/// Whitespace collapsed to single spaces, as Python's ' '.join(s.split()).
pub fn squash(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}
