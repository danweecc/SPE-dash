//! Read and change amp settings by driving the menus, checking the screen after every key (port of
//! tools/menu-settings/engine.py).
//!
//! Nothing about a page is assumed from a table: on every visit the engine walks the page's cursor
//! ring with the arrows (which never change a value) and identifies each stop by its help line. The
//! library only says what kind each stop is and whether a page is scratch or live.

use std::collections::{HashMap, HashSet};

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

use super::cat::{self, CatSnap};
use super::keys::{ALLOWED, CAT, DISPLAY as D, INPUT, LEFT as L, RIGHT as R, SET as S, TUNE};
use super::library::Library;
use super::planner::{phase, proposed, stop_key, validate, COMBINER, CONFIG};
use super::screen::{cut, focus, rows, rows_g, squash, title};
use super::planner::{FAN, FAN_MODE};
use super::{abort, conflict, Changes, Device, MenuError, Pages, Result, Values};

fn fan_mode(frame: &[u8]) -> Result<String> {
    let lines = rows(frame);
    let quiet = squash(&lines[2]);
    let normal = squash(&lines[3]);
    match (quiet.starts_with("[*] QUIET MODE"), normal.starts_with("[*] NORMAL MODE")) {
        (true, false) if normal.starts_with("[ ] NORMAL MODE") => Ok("Quiet".into()),
        (false, true) if quiet.starts_with("[ ] QUIET MODE") => Ok("Normal".into()),
        _ => abort("unrecognized power-supply fan selection"),
    }
}

/// Keep local bypass, derive t/r from policies: antenna '1t'/'1r'/'1' -> '1', 'N'/'NO' -> 'NO'.
pub fn canon(v: &str) -> String {
    let v = squash(v);
    let c: Vec<char> = v.chars().collect();
    let slot = match c.as_slice() {
        [d] => d.is_ascii_digit(),
        [d, x] => d.is_ascii_digit() && x.is_ascii_lowercase(),
        _ => false,
    };
    if slot {
        return if v.ends_with('b') { v } else { c[0].to_string() };
    }
    if v == "N" || v == "NO" { "NO".into() } else { v }
}

fn slot_text(seg: &str) -> bool {
    let c: Vec<char> = seg.chars().collect();
    match c.as_slice() {
        [p] => ('1'..='6').contains(p) || *p == 'N',
        [p, x] => (('1'..='6').contains(p) && "brt".contains(*x)) || seg == "NO",
        _ => false,
    }
}

/// The setting's value inside a stop's text: '[*] COMBINER' -> on, 'ANT1: Yes' -> Yes,
/// 'TEMPERATURE SCALE CELSIUS' (label TEMPERATURE SCALE) -> CELSIUS, 'BEEP Off' -> Off, '1t' -> 1.
pub fn value_of(segment: &str, label: &str) -> String {
    let seg = squash(segment);
    let lab = squash(label);
    if slot_text(&seg) {
        return canon(&seg);
    }
    if seg.starts_with('[') {
        return match seg.chars().nth(1) {
            Some(' ') | Some(']') => "off".into(),
            _ => "on".into(),
        };
    }
    if let Some((_, v)) = seg.rsplit_once(':') {
        return canon(v);
    }
    if !lab.is_empty() && seg.starts_with(&lab) && seg.len() > lab.len() {
        return canon(&seg[lab.len()..]);
    }
    canon(seg.split(' ').last().unwrap_or(""))
}

#[derive(Debug, Clone)]
pub struct RStop {
    pub key: String,
    pub pos: (usize, usize),
    pub label: String,
}
pub type Ring = Vec<RStop>;
type Done = Vec<(String, String, String)>;

/// One scope (bank or input) of SET settings, plus the CAT report and SYSTEM INFO text.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Snap {
    pub model: String,
    pub firmware: String,
    pub pages: Pages,
    #[serde(default)]
    pub cat_report: Vec<String>,
    #[serde(default)]
    pub system_info: Vec<String>,
    #[serde(default)]
    pub scope: Option<String>,
}

/// A full backup: CAT for both inputs and SET for both banks (or both 2K inputs).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Backup {
    #[serde(default)]
    pub hardware: Option<super::hardware::Hardware>,
    pub model: String,
    pub firmware: String,
    pub active: String,
    pub cat: CatSnap,
    pub scopes: IndexMap<String, Pages>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Restored {
    pub pages: Pages,
    pub unverifiable: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RestoredAll {
    pub verified: Vec<String>,
    pub verified_before_lock: Vec<String>,
}

/// How one page of the amp's menus compares with the library.
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct PageCheck {
    pub page: String,
    /// Why the page can't be used. Empty: it works.
    pub changed: Vec<String>,
    /// Settings the library has and the amp doesn't show.
    pub missing: Vec<String>,
    /// Entries the library doesn't know: not shown, not in backups.
    pub new: Vec<String>,
    /// Switched off by another setting, so it couldn't be compared.
    pub hidden: bool,
    /// The amp's screen, and every entry the cursor stopped on.
    pub screen: Vec<String>,
    pub stops: Vec<String>,
}

/// `validate` for the pages other than `page`.
fn validate_without(lib: &Library, pages: &Pages, page: &str) -> Result<()> {
    let (mut lib, mut pages) = (lib.clone(), pages.clone());
    pages.shift_remove(page);
    lib.locked.insert(page.into(), String::new());
    validate(&lib, &pages, true)
}

fn is_soft(e: &MenuError) -> bool {
    matches!(e, MenuError::NotOffered(_) | MenuError::Unavailable(_))
}

fn chg(page: &str, key: &str, v: &str) -> Changes {
    let mut c = Changes::new();
    c.insert((page.to_string(), key.to_string()), v.to_string());
    c
}

pub struct Engine<Dv: Device> {
    pub dev: Dv,
    pub lib: Library,
    pub two: bool,
    pub scope: Option<String>,
    main: Option<Ring>,
    kinds: HashMap<(String, String), (String, String)>,
    pub log: Box<dyn FnMut(&str) + Send>,
    /// Progress for a bar: (what, done, total). Called as each page or step finishes.
    pub progress: Box<dyn FnMut(&str, usize, usize) + Send>,
    /// During a multi-part job: (label prefix, steps already done, total steps).
    span: Option<(String, usize, usize)>,
}

impl<Dv: Device> Engine<Dv> {
    pub fn new(dev: Dv, lib: Library) -> Self {
        let mut kinds = HashMap::new();
        for st in &lib.main.stops {
            kinds.insert(("MAIN".to_string(), stop_key(&st.help, &st.label)), (st.kind.clone(), st.label.clone()));
        }
        for (name, p) in &lib.pages {
            for st in &p.stops {
                kinds.insert((name.clone(), stop_key(&st.help, &st.label)), (st.kind.clone(), st.label.clone()));
            }
        }
        let two = lib.model == "2K-FA";
        Engine { dev, lib, two, scope: None, main: None, kinds, log: Box::new(|_| {}), progress: Box::new(|_, _, _| {}), span: None }
    }

    // ---------- primitives ----------
    pub fn scr(&mut self) -> Result<Vec<u8>> {
        self.dev.screen()
    }

    pub fn key(&mut self, code: u8) -> Result<Vec<u8>> {
        if !ALLOWED.contains(&code) {
            return abort(format!("key {code:#04x} is not allowed"));
        }
        self.dev.press(code)
    }

    pub fn go_home(&mut self) -> Result<Vec<u8>> {
        for _ in 0..5 {
            let f = self.scr()?;
            let t = title(&f);
            if t == "HOME" {
                return Ok(f);
            }
            if rows(&f).join("\n").contains("STORING DATA") {
                self.dev.after_store()?;
                continue;
            }
            let k = if ["CAT SETTING REPORT", "CAT SETTINGS REPORT", "SYSTEM INFO"].contains(&t.as_str()) { CAT } else { D };
            self.key(k)?;
        }
        let f = self.scr()?;
        abort(format!("cannot reach the home screen: {}", title(&f)))
    }

    /// The highlighted stop and its key.
    pub fn here(&mut self) -> Result<((usize, usize, String), String)> {
        let f = self.scr()?;
        match focus(&f) {
            Some(fo) => {
                let k = stop_key(&rows(&f)[6], &fo.2);
                Ok((fo, k))
            }
            None => abort(format!("no single highlight on {}", title(&f))),
        }
    }

    fn segment(frame: &[u8], pos: (usize, usize), ring: &[(usize, usize)]) -> String {
        let (r, c) = pos;
        let nxt = ring.iter().filter(|p| p.0 == r && p.1 > c).map(|p| p.1).min().unwrap_or(40).min(40);
        let text = cut(&rows_g(frame)[r], c, nxt);
        squash(text.split('|').next().unwrap_or(""))
    }

    /// One lap with RIGHT from the current stop, in ring order.
    pub fn walk(&mut self) -> Result<Ring> {
        let (fo, k) = self.here()?;
        let start = (fo.0, fo.1);
        let mut ring = vec![RStop { key: k, pos: start, label: fo.2 }];
        for _ in 0..80 {
            self.key(R)?;
            let (fo, k) = self.here()?;
            if (fo.0, fo.1) == start {
                return Ok(ring);
            }
            ring.push(RStop { key: k, pos: (fo.0, fo.1), label: fo.2 });
        }
        abort("cursor ring did not close")
    }

    /// Arrow the short way round to the stop with this key, confirmed by the help line.
    pub fn move_to(&mut self, ring: &Ring, key: &str) -> Result<()> {
        let keys: Vec<&str> = ring.iter().map(|x| x.key.as_str()).collect();
        let Some(j) = keys.iter().position(|k| *k == key) else {
            return Err(MenuError::NotOffered(format!("{key} is not on this page now")));
        };
        let (_, cur) = self.here()?;
        let i = keys.iter().position(|k| *k == cur).unwrap_or(0);
        let n = keys.len();
        let fwd = (j + n - i) % n;
        let back = (i + n - j) % n;
        let code = if fwd <= back { R } else { L };
        for _ in 0..n + 4 {
            if self.here()?.1 == key {
                return Ok(());
            }
            self.key(code)?;
        }
        abort(format!("{key} not reached"))
    }

    pub fn open_main(&mut self) -> Result<()> {
        self.go_home()?;
        self.key(S)?;
        let t = title(&self.scr()?);
        if !t.starts_with("SETUP OPTIONS") {
            return abort("SET did not open the main menu");
        }
        if self.two {
            let active = t.split_whitespace().last().unwrap_or("").to_string();
            if active != "1" && active != "2" {
                return abort("unknown input");
            }
            if self.scope.is_none() {
                self.scope = Some(active.clone());
            }
            let scope = self.scope.clone().unwrap();
            if active != scope {
                self.key(D)?;
                if title(&self.scr()?) != "HOME" {
                    return abort("expected home before INPUT");
                }
                self.key(INPUT)?;
                self.key(S)?;
                if title(&self.scr()?) != format!("SETUP OPTIONS vs. INPUT {scope}") {
                    self.key(D)?;
                    return Err(MenuError::Unavailable(format!("INPUT {scope} blocked")));
                }
            }
        }
        Ok(())
    }

    fn main_ring(&mut self) -> Result<Ring> {
        if self.main.is_none() {
            self.main = Some(self.walk()?);
        }
        Ok(self.main.clone().unwrap())
    }

    pub fn open_page(&mut self, name: &str) -> Result<()> {
        let from = self.lib.pages.get(name).map(|p| p.from).ok_or_else(|| MenuError::Abort(format!("unknown page {name}")))?;
        self.open_main()?;
        let mstop = self.lib.main.stops[from].clone();
        let ring = self.main_ring()?;
        self.move_to(&ring, &stop_key(&mstop.help, &mstop.label))?;
        self.key(S)?;
        let t = title(&self.scr()?);
        if t.starts_with("SETUP OPTIONS") {
            return Err(MenuError::Unavailable(name.to_string()));
        }
        if !self.two && self.scope.is_none() && phase(name) == 4 {
            self.scope = Some(if t.ends_with("BANK \"B\"") { "B" } else { "A" }.into());
        }
        let expected = match self.scope.as_deref() {
            Some("B") => name.replace("BANK \"A\"", "BANK \"B\""),
            Some("2") => name.replace("INPUT 1", "INPUT 2"),
            _ => name.to_string(),
        };
        if t != expected {
            return abort(format!("expected page {expected}, got {t}"));
        }
        Ok(())
    }

    fn kind(&self, page: &str, key: &str, label: &str) -> String {
        if let Some((k, _)) = self.kinds.get(&(page.to_string(), key.to_string())) {
            return k.clone();
        }
        // A stop the library has not seen (layout changed by another setting) is a value only if
        // it looks like one of its siblings, e.g. 'ANT5: Yes' next to 'ANT1: Yes'.
        let pat = |s: &str| s.split(':').next().unwrap_or("").chars().map(|c| if c.is_ascii_digit() { '#' } else { c }).collect::<String>();
        let want = pat(label);
        for ((pg, _), (kind, lab)) in &self.kinds {
            if pg == page && kind == "cycle" && pat(lab) == want {
                return "cycle".into();
            }
        }
        "unknown".into()
    }

    // ---------- read ----------
    fn values_on(&self, frame: &[u8], page: &str, ring: &Ring) -> Values {
        let pos: Vec<_> = ring.iter().map(|x| x.pos).collect();
        let mut vals = Values::new();
        for st in ring {
            if self.kind(page, &st.key, &st.label) == "cycle" {
                vals.insert(st.key.clone(), value_of(&Self::segment(frame, st.pos, &pos), &st.label));
            }
        }
        vals
    }

    pub fn read_page(&mut self, page: &str) -> Result<(Ring, Values)> {
        let ring = self.walk()?;
        let f = self.scr()?;
        let mut vals = self.values_on(&f, page, &ring);
        if page == FAN && self.lib.early_2k() {
            vals.insert(FAN_MODE.into(), fan_mode(&f)?);
        }
        Ok((ring, vals))
    }

    /// Re-read the page from the current frame (no key presses) and refuse a result nobody asked
    /// for: on some pages a later SET clears an earlier choice.
    fn check_page(&mut self, page: &str, ring: &Ring, wanted: &Values) -> Result<()> {
        let f = self.scr()?;
        let pos: Vec<_> = ring.iter().map(|x| x.pos).collect();
        let mut bad = Vec::new();
        for st in ring {
            if let Some(w) = wanted.get(&st.key) {
                let have = value_of(&Self::segment(&f, st.pos, &pos), &st.label);
                if &have != w {
                    bad.push(format!("{}: wanted {w}, amp shows {have}", st.key));
                }
            }
        }
        if !bad.is_empty() {
            return conflict(format!("{page}: {}", bad.join("; ")));
        }
        Ok(())
    }

    /// Read every SET page of the current scope.
    pub fn read(&mut self) -> Result<Snap> {
        self.read_except(&Pages::new())
    }

    /// Read the current scope's SET pages, taking those in `known` as they are (pages shared by
    /// both scopes, already read on the other one).
    fn read_except(&mut self, known: &Pages) -> Result<Snap> {
        self.go_home()?;
        let mut pages = Pages::new();
        let names: Vec<String> = self.lib.pages.keys().filter(|p| !self.lib.locked.contains_key(*p)).cloned().collect();
        let total = names.len() + 1;
        if self.lib.locked.contains_key("MAIN") {
            self.main = None;
        } else if let Some(v) = known.get("MAIN") {
            pages.insert("MAIN".into(), v.clone());
        } else {
            self.open_main()?;
            self.main = None;
            let (ring, vals) = self.read_page("MAIN")?;
            self.main = Some(ring);
            pages.insert("MAIN".into(), Some(vals));
        }
        self.report("MAIN", 1, total);
        for (i, name) in names.into_iter().enumerate() {
            self.report(&name, i + 2, total);
            if let Some(v) = known.get(&name) {
                pages.insert(name, v.clone());
                continue;
            }
            match self.open_page(&name) {
                Err(MenuError::Unavailable(_)) => {
                    pages.insert(name, None);
                    self.key(D)?;
                    continue;
                }
                Err(e) => return Err(e),
                Ok(()) => {}
            }
            let (_, vals) = self.read_page(&name)?;
            pages.insert(name, Some(vals));
            self.key(D)?;
        }
        self.go_home()?;
        Ok(Snap {
            model: self.lib.model.clone(),
            firmware: self.lib.firmware.clone(),
            pages,
            cat_report: Vec::new(),
            system_info: Vec::new(),
            scope: self.scope.clone(),
        })
    }

    // ---------- compatibility ----------
    /// Compare every page of the active scope, and CAT, with the library. Changes no settings.
    /// A page that differs doesn't stop the rest.
    pub fn survey(&mut self) -> Result<Vec<PageCheck>> {
        self.scope = None;
        let bank = self.current_scope()?;
        let names: Vec<String> = std::iter::once("MAIN".to_string()).chain(self.lib.pages.keys().cloned()).collect();
        let total = names.len() + 1;
        let mut out: Vec<PageCheck> = Vec::new();
        let mut pages = Pages::new();
        for (i, name) in names.iter().enumerate() {
            self.report(name, i, total);
            let mut c = PageCheck { page: name.clone(), ..Default::default() };
            match self.survey_page(name, &mut c) {
                Ok(v) => {
                    pages.insert(name.clone(), v);
                }
                Err(MenuError::CatError(e)) => return Err(MenuError::CatError(e)),
                Err(e) => c.changed.push(e.msg().to_string()),
            }
            self.go_home()?; // fails if the amp stopped answering
            self.scope = Some(bank.clone());
            out.push(c);
        }
        // Each page's values on their own: what else is allowed depends on CONFIG and the tunable page.
        for c in out.iter_mut().filter(|c| c.changed.is_empty()) {
            let mut one = pages.clone();
            one.retain(|p, _| *p == c.page || p == CONFIG || (phase(&c.page) == 4 && phase(p) == 2));
            let mut lib = self.lib.clone();
            lib.locked = lib.pages.keys().map(String::as_str).chain(["MAIN"]).filter(|p| !one.contains_key(*p)).map(|p| (p.to_string(), String::new())).collect();
            if let Err(e) = validate(&lib, &one, true) {
                // The page they depend on is at fault, not this one: it is locked with it below.
                if c.page == CONFIG || validate_without(&lib, &one, &c.page).is_ok() {
                    c.changed.push(e.msg().to_string());
                }
            }
        }
        let bad = |out: &[PageCheck], f: &dyn Fn(&str) -> bool| out.iter().find(|c| f(&c.page) && !c.changed.is_empty()).map(|c| c.page.clone());
        for ph in [2, 3, 4] {
            let on = bad(&out, &|p| p == CONFIG).or_else(|| if ph == 4 { bad(&out, &|p| phase(p) == 2) } else { None });
            if let Some(on) = on {
                for c in out.iter_mut().filter(|c| phase(&c.page) == ph && c.changed.is_empty()) {
                    c.changed.push(format!("depends on {on}, which differs"));
                }
            }
        }
        self.report("CAT settings", names.len(), total);
        let mut c = PageCheck { page: "CAT".into(), ..Default::default() };
        let input = cat::select(self, None, false)?;
        match self.read_cat() {
            Ok(_) => {}
            Err(MenuError::CatError(e)) => return Err(MenuError::CatError(e)),
            Err(e) => {
                c.screen = self.scr().map(|f| rows(&f)[..7].to_vec()).unwrap_or_default();
                c.changed.push(e.msg().to_string());
                self.go_home()?;
                cat::select(self, Some(&input), false)?; // reading CAT can switch the input
            }
        }
        out.push(c);
        self.go_home()?;
        self.scope = None;
        Ok(out)
    }

    /// Walk one page and note its stops. Leaves the page as it was.
    fn survey_page(&mut self, page: &str, c: &mut PageCheck) -> Result<Option<Values>> {
        if page == "MAIN" {
            self.open_main()?;
            self.main = None;
        } else {
            match self.open_page(page) {
                Err(MenuError::Unavailable(_)) => {
                    c.hidden = true;
                    return Ok(None);
                }
                Err(e) => {
                    c.screen = self.scr().map(|f| rows(&f)[..7].to_vec()).unwrap_or_default();
                    return Err(e);
                }
                Ok(()) => {}
            }
        }
        c.screen = rows(&self.scr()?)[..7].to_vec();
        let (ring, vals) = self.read_page(page)?;
        if page == "MAIN" {
            self.main = Some(ring.clone());
        }
        let known: HashSet<String> = self.lib.stops(page).iter().map(|s| stop_key(&s.help, &s.label)).collect();
        for st in &ring {
            c.stops.push(match vals.get(&st.key) {
                Some(v) => format!("{} = {v}", st.key),
                None => st.key.clone(),
            });
            // Antennas 5 and 6 only show with some CONFIG modes on, so the library lacks them.
            let extra = st.key.starts_with("SET ANTENNA 5 ") || st.key.starts_with("SET ANTENNA 6 ");
            if !known.contains(&st.key) && !extra {
                c.new.push(st.key.clone());
            }
        }
        for k in &known {
            if !ring.iter().any(|s| s.key == *k) && self.kind(page, k, "") == "cycle" {
                c.missing.push(k.clone());
            }
        }
        c.missing.sort();
        Ok(Some(vals))
    }

    fn report(&mut self, what: &str, done: usize, total: usize) {
        match &self.span {
            Some((label, off, all)) => {
                let w = format!("{label}{what}");
                let (o, a) = (*off, *all);
                (self.progress)(&w, o + done, a)
            }
            None => (self.progress)(what, done, total),
        }
    }

    // ---------- change ----------
    fn val_at(&mut self, ring: &Ring, idx: usize) -> Result<String> {
        let pos: Vec<_> = ring.iter().map(|x| x.pos).collect();
        let f = self.scr()?;
        Ok(value_of(&Self::segment(&f, ring[idx].pos, &pos), &ring[idx].label))
    }

    /// Press SET on a stop until it shows the target. Returns the value it had before.
    pub fn set_value(&mut self, ring: &Ring, key: &str, target: &str) -> Result<String> {
        self.move_to(ring, key)?;
        let idx = ring.iter().position(|x| x.key == key).unwrap();
        let start = self.val_at(ring, idx)?;
        let want = canon(target);
        for _ in 0..12 {
            if self.val_at(ring, idx)? == want {
                return Ok(start);
            }
            let before = self.val_at(ring, idx)?;
            let t0 = title(&self.scr()?);
            self.key(S)?;
            if title(&self.scr()?) != t0 {
                return abort(format!("SET on {key} left the page"));
            }
            let now = self.val_at(ring, idx)?;
            if now == before {
                return abort(format!("SET did not change {key}"));
            }
            if now == start {
                return Err(MenuError::NotOffered(format!("'{target}' not offered for {key}")));
            }
        }
        abort("value not reached")
    }

    /// Set several values on one page; values blocked by another stop are retried after the rest.
    pub fn set_page(&mut self, page: &str, ring: &Ring, wanted: &Values) -> Result<Vec<(String, String, String)>> {
        if phase(page) == 4 {
            return self.set_grid(page, ring, wanted);
        }
        if page == FAN && self.lib.early_2k() {
            let Some(target) = wanted.get(FAN_MODE).filter(|_| wanted.len() == 1) else {
                return conflict("expected one fan setting");
            };
            let old = fan_mode(&self.scr()?)?;
            if old == *target { return Ok(Vec::new()); }
            let help = match target.as_str() {
                "Quiet" => "SPINNING ON TX WHILE IN OPERATE",
                "Normal" => "ALWAYS SPINNING WHILE IN OPERATE",
                _ => return conflict("unknown fan mode"),
            };
            self.move_to(ring, help)?;
            if self.here()?.1 != help { return abort("fan cursor changed"); }
            self.key(S)?;
            if fan_mode(&self.scr()?)? != *target { return abort("fan selection did not change"); }
            return Ok(vec![(page.into(), FAN_MODE.into(), old)]);
        }
        let mut todo = wanted.clone();
        let mut done = Done::new();
        while !todo.is_empty() {
            let mut blocked: IndexMap<String, (String, MenuError)> = IndexMap::new();
            for (k, v) in &todo {
                match self.set_value(ring, k, v) {
                    Ok(old) => done.push((page.to_string(), k.clone(), old)),
                    Err(e @ MenuError::NotOffered(_)) => {
                        blocked.insert(k.clone(), (v.clone(), e));
                    }
                    Err(e) => return Err(e),
                }
            }
            if blocked.len() == todo.len() {
                return Err(blocked.into_iter().next().unwrap().1 .1);
            }
            todo = blocked.into_iter().map(|(k, (v, _))| (k, v)).collect();
        }
        self.check_page(page, ring, wanted)?;
        Ok(done)
    }

    /// Antenna grid: free only the slots whose port moves (so swaps have no blockers), assign the
    /// new ports, toggle local bypass with TUNE, check every slot.
    fn set_grid(&mut self, page: &str, ring: &Ring, wanted: &Values) -> Result<Done> {
        let f = self.scr()?;
        let mut goal = Values::new();
        let pos: Vec<_> = ring.iter().map(|x| x.pos).collect();
        for st in ring {
            if self.kind(page, &st.key, &st.label) == "cycle" {
                goal.insert(st.key.clone(), value_of(&Self::segment(&f, st.pos, &pos), &st.label));
            }
        }
        if wanted.keys().any(|k| !goal.contains_key(k)) {
            return conflict("unknown antenna slot");
        }
        let first = |s: &str| s.chars().next();
        let moving: Vec<String> = wanted.iter().filter(|(k, v)| first(&goal[*k]) != first(v)).map(|(k, _)| k.clone()).collect();
        for k in &moving {
            if goal[k] != "NO" {
                self.set_value(ring, k, "NO")?;
            }
        }
        for (k, v) in wanted {
            goal.insert(k.clone(), v.clone());
        }
        for (k, v) in wanted {
            if v == "NO" {
                continue;
            }
            let port: String = v.chars().take(1).collect();
            if moving.contains(k) {
                self.set_value(ring, k, &port)?;
            }
            self.move_to(ring, k)?;
            let raw = self.here()?.0 .2;
            if raw.chars().next() != port.chars().next() {
                return abort(format!("unexpected port at {k}"));
            }
            if raw.ends_with('b') != v.ends_with('b') {
                if raw != port && raw != format!("{port}b") {
                    return conflict(format!("bypass unavailable at {k}"));
                }
                self.key(TUNE)?;
                let (fo, hk) = self.here()?;
                if &hk != k || &fo.2 != v {
                    return abort(format!("TUNE did not confirm bypass at {k}"));
                }
            }
        }
        self.check_page(page, ring, &goal)?;
        Ok(Done::new())
    }

    pub fn save_here(&mut self, ring: &Ring) -> Result<()> {
        let save: Vec<&RStop> = ring.iter().filter(|x| ["SAVE", "EXIT"].contains(&x.label.trim())).collect();
        if save.len() != 1 {
            return abort("no single SAVE/EXIT stop on this page");
        }
        let k = save[0].key.clone();
        self.move_to(ring, &k)?;
        if !["SAVE", "EXIT"].contains(&self.here()?.0 .2.trim()) {
            return abort("save stop not confirmed on screen");
        }
        self.key(S)?;
        self.go_home()?;
        Ok(())
    }

    fn mode(&self, page: &str) -> String {
        if page == "MAIN" { "live".into() } else { self.lib.pages[page].mode.clone() }
    }

    /// Apply changes to the current scope after reading it and validating the result.
    pub fn apply(&mut self, changes: &Changes) -> Result<()> {
        if changes.is_empty() {
            return Ok(());
        }
        let current = self.read()?.pages;
        if self.scope.as_deref() == Some("2") && changes.get(&(CONFIG.to_string(), COMBINER.to_string())).map(|s| s.as_str()) == Some("on") {
            return conflict("finish INPUT 2 and enable COMBINER from INPUT 1");
        }
        proposed(&self.lib, &current, changes)?;
        self.apply_raw(changes)
    }

    /// Scratch pages: change, check, SAVE, one page at a time (DISPLAY discards on error). Live
    /// changes are grouped and saved once. Pages switched off, or values not offered yet, are
    /// retried after the rest, because one setting can change another page.
    pub(crate) fn apply_raw(&mut self, changes: &Changes) -> Result<()> {
        let mut items: Vec<_> = changes.iter().collect();
        items.sort_by_key(|((p, _), _)| phase(p));
        let mut pending: IndexMap<String, Values> = IndexMap::new();
        for ((p, k), v) in items {
            pending.entry(p.clone()).or_default().insert(k.clone(), v.clone());
        }
        let mut why: HashMap<String, MenuError> = HashMap::new();
        for _ in 0..3 {
            let mut progress = false;
            let live: IndexMap<String, Values> = pending.iter().filter(|(p, _)| self.mode(p) == "live").map(|(p, v)| (p.clone(), v.clone())).collect();
            if !live.is_empty() {
                self.apply_live(&live)?;
                for p in live.keys() {
                    pending.shift_remove(p);
                }
                progress = true;
            }
            let scratch: Vec<String> = pending.keys().filter(|p| self.mode(p) == "scratch").cloned().collect();
            for name in scratch {
                let r = (|| -> Result<()> {
                    self.open_page(&name)?;
                    let ring = self.walk()?;
                    if let Err(e) = self.set_page(&name, &ring, &pending[&name]) {
                        self.key(D)?; // DISPLAY discards a scratch page
                        return Err(e);
                    }
                    self.save_here(&ring)
                })();
                match r {
                    Ok(()) => {
                        pending.shift_remove(&name);
                        progress = true;
                    }
                    Err(e) if is_soft(&e) => {
                        (self.log)(&format!("deferred {name}: {}", e.msg()));
                        why.insert(name.clone(), e);
                        self.go_home()?;
                    }
                    Err(e) => return Err(e),
                }
            }
            if pending.is_empty() {
                return Ok(());
            }
            if !progress {
                break;
            }
        }
        if pending.keys().all(|p| why.get(p).map(is_soft).unwrap_or(false)) {
            let parts: Vec<String> = pending.keys().map(|p| format!("{p}: {}", why[p].msg())).collect();
            return conflict(format!("not possible on this amp: {}", parts.join("; ")));
        }
        abort(format!("could not apply: {}", pending.keys().cloned().collect::<Vec<_>>().join(", ")))
    }

    /// Bring the current scope to a saved snapshot: diff, apply, re-read until nothing differs.
    /// Hidden pages are reported as unverifiable; repeated differences stop with a conflict.
    pub fn restore(&mut self, snap: &Snap, rounds: usize) -> Result<Restored> {
        if snap.model != self.lib.model || snap.firmware != self.lib.firmware {
            return conflict("firmware mismatch");
        }
        validate(&self.lib, &snap.pages, true)?;
        if self.two
            && snap.scope.as_deref() == Some("2")
            && snap.pages.get(CONFIG).and_then(|v| v.as_ref()).and_then(|v| v.get(COMBINER)).map(|s| s.as_str()) == Some("on")
        {
            return conflict("incompatible INPUT 2 and COMBINER");
        }
        if let Some(s) = &snap.scope {
            self.select_scope(s)?;
        }
        let mut seen: HashSet<Vec<(String, String, String)>> = HashSet::new();
        for _ in 0..rounds {
            let now = self.read()?.pages;
            let nonempty = |v: &Option<Values>| v.as_ref().map(|m| !m.is_empty()).unwrap_or(false);
            let mut diff = Changes::new();
            let mut hidden = Vec::new();
            for (pg, vals) in &snap.pages {
                if !nonempty(vals) {
                    continue;
                }
                let vals = vals.as_ref().unwrap();
                match now.get(pg) {
                    Some(Some(n)) if !n.is_empty() => {
                        for (k, v) in vals {
                            if let Some(have) = n.get(k) {
                                if have != v {
                                    diff.insert((pg.clone(), k.clone()), v.clone());
                                }
                            }
                        }
                    }
                    Some(Some(_)) => {}
                    _ => hidden.push(pg.clone()),
                }
            }
            hidden.sort();
            if diff.is_empty() {
                let mut missing = Vec::new();
                for (p, vals) in &snap.pages {
                    if let (Some(vals), Some(Some(n))) = (vals.as_ref().filter(|v| !v.is_empty()), now.get(p)) {
                        for k in vals.keys() {
                            if !n.contains_key(k) {
                                missing.push(format!("{p}/{k}"));
                            }
                        }
                    }
                }
                if !missing.is_empty() {
                    return conflict(format!("unavailable settings: {}", missing.join(", ")));
                }
                return Ok(Restored { pages: now, unverifiable: hidden });
            }
            let mut sig: Vec<_> = diff.iter().map(|((p, k), v)| (p.clone(), k.clone(), v.clone())).collect();
            sig.sort();
            if !seen.insert(sig) {
                let list: Vec<String> = diff.keys().map(|(p, k)| format!("{p}/{k}")).collect();
                return conflict(format!("restore keeps finding the same differences: {}", list.join(", ")));
            }
            (self.log)(&format!("restore: {} differences", diff.len()));
            // CONFIG can expose new controls: apply it alone first, then read again.
            let first: Changes = diff.iter().filter(|((p, _), _)| p == CONFIG).map(|(k, v)| (k.clone(), v.clone())).collect();
            self.apply_raw(if first.is_empty() { &diff } else { &first })?;
        }
        abort("restore did not converge")
    }

    fn apply_live(&mut self, bypage: &IndexMap<String, Values>) -> Result<()> {
        let mut done = Done::new();
        match self.apply_live_inner(bypage, &mut done) {
            Ok(()) => Ok(()),
            Err(e) => {
                (self.log)(&format!("abort: {}; putting live values back", e.msg()));
                self.rollback(&done)?;
                Err(e)
            }
        }
    }

    fn apply_live_inner(&mut self, bypage: &IndexMap<String, Values>, done: &mut Done) -> Result<()> {
        let pages: Vec<String> = bypage.keys().filter(|p| *p != "MAIN").cloned().collect();
        for (n, name) in pages.iter().enumerate() {
            self.open_page(name)?;
            let ring = self.walk()?;
            done.extend(self.set_page(name, &ring, &bypage[name])?);
            if n == pages.len() - 1 && !bypage.contains_key("MAIN") {
                return self.save_here(&ring);
            }
            self.key(D)?;
        }
        self.open_main()?;
        let ring = self.main_ring()?;
        done.extend(self.set_page("MAIN", &ring, &bypage["MAIN"])?);
        self.save_here(&ring)
    }

    fn rollback(&mut self, done: &Done) -> Result<()> {
        for (name, k, orig) in done.iter().rev() {
            let ring = if name == "MAIN" {
                self.open_main()?;
                self.main_ring()?
            } else {
                self.open_page(name)?;
                self.walk()?
            };
            self.set_value(&ring, k, orig)?;
            self.key(D)?;
        }
        self.go_home()?;
        Ok(())
    }

    fn bank_page(&self) -> &'static str {
        if self.lib.pages.contains_key(CONFIG) { CONFIG } else { "STORAGE MANAGEMENT" }
    }

    /// The selected bank (A/B) or, on the 2K, the selected input (1/2).
    pub fn current_scope(&mut self) -> Result<String> {
        self.go_home()?;
        if self.two {
            self.scope = None;
            self.open_main()?;
            self.key(D)?;
        } else {
            self.open_page(self.bank_page())?;
            let text = rows(&self.scr()?).join(" ").replace("BANK ", "BNK ");
            let mut found = Vec::new();
            let mut rest = text.as_str();
            while let Some(i) = rest.find("[*] BNK ") {
                let after = &rest[i + 8..];
                if let Some(c) = after.chars().next().filter(|c| *c == 'A' || *c == 'B') {
                    found.push(c.to_string());
                }
                rest = after;
            }
            if found.len() != 1 {
                return abort("cannot identify selected bank");
            }
            self.scope = Some(found.remove(0));
            self.key(D)?;
        }
        Ok(self.scope.clone().unwrap())
    }

    pub fn scopes(&self) -> [&'static str; 2] {
        if self.two { ["1", "2"] } else { ["A", "B"] }
    }

    /// Bank switches SAVE via the native menu (persistent). INPUT selection is volatile.
    pub fn select_scope(&mut self, scope: &str) -> Result<()> {
        let now = self.current_scope()?;
        self.select_scope_from(&now, scope)
    }

    /// select_scope when the current scope was just read (saves a look at the bank page).
    fn select_scope_from(&mut self, now: &str, scope: &str) -> Result<()> {
        if !self.scopes().contains(&scope) {
            return conflict("invalid scope");
        }
        if now == scope {
            return Ok(());
        }
        if self.two {
            self.scope = Some(scope.to_string());
            if let Err(e) = self.open_main() {
                if matches!(e, MenuError::Unavailable(_)) {
                    self.scope = None;
                }
                return Err(e);
            }
            self.key(D)?;
        } else {
            self.open_page(self.bank_page())?;
            let ring = self.walk()?;
            let mut ok = false;
            for _ in &ring {
                if self.here()?.0 .2.replace("BANK ", "BNK ").ends_with(&format!("BNK {scope}")) {
                    ok = true;
                    break;
                }
                self.key(R)?;
            }
            if !ok {
                return abort("bank selector not found");
            }
            self.key(S)?;
            if self.here()?.0 .2.replace("BANK ", "BNK ") != format!("[*] BNK {scope}") {
                return abort("bank selection failed");
            }
            self.save_here(&ring)?;
        }
        if self.current_scope()? != scope {
            return abort("wrong scope after selection");
        }
        Ok(())
    }

    pub fn combiner(&mut self) -> Result<bool> {
        if !self.lib.pages.contains_key(CONFIG) { return Ok(false); }
        self.open_page(CONFIG)?;
        let (_, vals) = self.read_page(CONFIG)?;
        self.key(D)?;
        Ok(vals.get(COMBINER).map(|s| s == "on").unwrap_or(false))
    }

    pub fn read_cat(&mut self) -> Result<CatSnap> {
        cat::read(self)
    }

    pub fn restore_cat(&mut self, snap: &CatSnap, allow_unlock: bool) -> Result<cat::CatRestored> {
        cat::restore(self, snap, allow_unlock)
    }

    /// Full backup of CAT and both scopes. Switching banks writes persistent state.
    pub fn read_all(&mut self, allow_unlock: bool) -> Result<Backup> {
        self.read_some(allow_unlock, None, true)
    }

    /// Read CAT (if `with_cat`) and the scopes asked for: `only` one scope, or both. Reading only
    /// the active bank switches nothing, so nothing is saved; reading another bank switches to it
    /// and back (two saves of the bank selector). Pages shared by both scopes are read once.
    pub fn read_some(&mut self, allow_unlock: bool, only: Option<&str>, with_cat: bool) -> Result<Backup> {
        let active = self.current_scope()?;
        let mut want: Vec<&'static str> = self.scopes().to_vec();
        if let Some(o) = only {
            let o = if o == "active" { active.as_str() } else { o };
            want.retain(|s| *s == o);
            if want.is_empty() {
                return conflict("invalid scope");
            }
        }
        // The active scope first: no switch needed for it.
        want.sort_by_key(|s| *s != active);
        let locked = self.two && want.contains(&"2") && self.combiner()?;
        if locked && !allow_unlock {
            return Err(MenuError::Unavailable("INPUT 2 requires temporarily disabling COMBINER".into()));
        }
        let per = self.lib.pages.len() + 1;
        let total = with_cat as usize + want.len() * per;
        let catsnap = if with_cat {
            self.report("CAT settings", 0, total);
            Some(self.read_cat()?)
        } else {
            None
        };
        if locked {
            self.apply_raw(&chg(CONFIG, COMBINER, "off"))?;
            if self.combiner()? {
                return abort("COMBINER still active");
            }
        }
        let two = self.two;
        let shared = move |p: &str| phase(p) == 1 || (two && phase(p) != 4);
        let mut scopes = IndexMap::new();
        let mut now = active.clone();
        let body = (|| -> Result<()> {
            let mut known = Pages::new();
            for (n, side) in want.iter().enumerate() {
                if self.two {
                    self.select_scope(side)?;
                } else {
                    self.select_scope_from(&now, side)?;
                }
                now = side.to_string();
                let label = if self.two { format!("Input {side}: ") } else { format!("Bank {side}: ") };
                self.span = Some((label, with_cat as usize + n * per, total));
                let read = self.read_except(&known);
                self.span = None;
                let mut pages = read?.pages;
                validate(&self.lib, &pages, true)?;
                if locked {
                    if let Some(Some(c)) = pages.get_mut(CONFIG) {
                        c.insert(COMBINER.into(), "on".into());
                    }
                }
                known = pages.iter().filter(|(p, _)| shared(p) && p.as_str() != CONFIG).map(|(p, v)| (p.clone(), v.clone())).collect();
                scopes.insert(side.to_string(), pages);
            }
            Ok(())
        })();
        // finally:
        if locked {
            self.select_scope("1")?;
            self.apply_raw(&chg(CONFIG, COMBINER, "on"))?;
            if !self.combiner()? {
                return abort("COMBINER not restored");
            }
            now = "1".into();
        }
        if self.two {
            self.select_scope(&active)?;
        } else if now != active {
            self.select_scope_from(&now, &active)?;
        }
        body?;
        let cat = match catsnap {
            Some(c) => c,
            None => CatSnap { model: self.lib.model.clone(), firmware: self.lib.firmware.clone(), active_input: String::new(), inputs: IndexMap::new() },
        };
        Ok(Backup { hardware: None, model: self.lib.model.clone(), firmware: self.lib.firmware.clone(), active, cat, scopes })
    }

    fn read_values(&mut self, page: &str) -> Result<Values> {
        if page == "MAIN" {
            self.open_main()?;
        } else {
            self.open_page(page)?;
        }
        let (ring, values) = self.read_page(page)?;
        if page == "MAIN" {
            self.main = Some(ring);
        }
        self.key(D)?;
        Ok(values)
    }

    /// Restore a full backup in phases across scopes; the 2K COMBINER lock is set last, after
    /// both inputs verify.
    pub fn restore_all(&mut self, snap: &Backup, allow_unlock: bool, rounds: usize) -> Result<RestoredAll> {
        if snap.model != self.lib.model || snap.firmware != self.lib.firmware {
            return conflict("wrong model or firmware");
        }
        let mut goals = snap.scopes.clone();
        let [first, second] = self.scopes();
        let want: HashSet<&str> = [first, second].into_iter().collect();
        if goals.keys().map(|s| s.as_str()).collect::<HashSet<_>>() != want || !want.contains(snap.active.as_str()) {
            return conflict("invalid scopes");
        }
        for pages in goals.values() {
            validate(&self.lib, pages, true)?;
        }
        for p in goals[first].keys() {
            let shared = phase(p) == 1 || (self.two && phase(p) != 4);
            if shared && goals[first][p] != goals[second][p] {
                return conflict(format!("inconsistent shared page {p}"));
            }
        }
        let on = |pages: &Pages| pages.get(CONFIG).and_then(|v| v.as_ref()).and_then(|v| v.get(COMBINER)).map(|s| s == "on").unwrap_or(false);
        let lock = self.two && on(&goals[first]);
        if lock {
            if snap.active == "2" {
                return conflict("INPUT 2 blocked by target COMBINER");
            }
            for pages in goals.values_mut() {
                if let Some(Some(c)) = pages.get_mut(CONFIG) {
                    c.insert(COMBINER.into(), "off".into());
                }
            }
        }
        let catsnap = &snap.cat;
        cat::preflight(self, catsnap)?;
        if self.two && catsnap.active_input != snap.active {
            return conflict("CAT and SET inputs disagree");
        }
        let original = self.current_scope()?;
        let was_locked = self.two && self.combiner()?;
        if was_locked {
            if !allow_unlock {
                return Err(MenuError::Unavailable("INPUT 2 needs COMBINER off".into()));
            }
            self.apply_raw(&chg(CONFIG, COMBINER, "off"))?;
            if self.combiner()? {
                return abort("COMBINER still active");
            }
        }
        let body = (|| -> Result<()> {
            let mut seen: Vec<IndexMap<String, Pages>> = Vec::new();
            for _ in 0..rounds {
                for n in 0..5u8 {
                    if n == 1 {
                        self.restore_cat(catsnap, false)?;
                    }
                    for side in self.scopes() {
                        if side == second && (n == 1 || (self.two && n != 4)) {
                            continue;
                        }
                        let pages = &goals[side];
                        let jobs: Vec<String> = pages
                            .iter()
                            .filter(|(p, v)| phase(p) == n && v.as_ref().map(|m| !m.is_empty()).unwrap_or(false))
                            .map(|(p, _)| p.clone())
                            .collect();
                        if jobs.is_empty() {
                            continue;
                        }
                        self.select_scope(side)?;
                        let mut changes = Changes::new();
                        for p in jobs {
                            let now = self.read_values(&p)?;
                            let target = goals[side][&p].as_ref().unwrap();
                            if now.keys().collect::<HashSet<_>>() != target.keys().collect::<HashSet<_>>() {
                                return conflict(format!("different controls on {side} {p}"));
                            }
                            for (k, v) in target {
                                if &now[k] != v {
                                    changes.insert((p.clone(), k.clone()), v.clone());
                                }
                            }
                        }
                        if !changes.is_empty() {
                            self.apply_raw(&changes)?;
                        }
                    }
                }
                // Recheck both scopes after the last policy save and before any lock.
                let checked = self.read_all(false)?;
                if checked.cat.inputs != catsnap.inputs {
                    return abort("CAT changed during SET restoration");
                }
                if checked.scopes == goals {
                    return Ok(());
                }
                if seen.contains(&checked.scopes) {
                    return conflict("repeated cross-scope differences");
                }
                seen.push(checked.scopes);
            }
            abort("cross-scope restore did not converge")
        })();
        if let Err(e) = body {
            if was_locked {
                self.select_scope("1")?;
                self.apply_raw(&chg(CONFIG, COMBINER, "on"))?;
            }
            self.select_scope(&original)?;
            return Err(e);
        }
        if lock {
            self.select_scope("1")?;
            self.apply_raw(&chg(CONFIG, COMBINER, "on"))?;
            if !self.combiner()? {
                return abort("COMBINER not enabled");
            }
        }
        self.select_scope(&snap.active)?;
        cat::select(self, Some(&catsnap.active_input), false)?;
        if &self.read_cat()? != catsnap {
            return abort("final CAT mismatch");
        }
        Ok(RestoredAll {
            verified: self.scopes().iter().map(|s| s.to_string()).collect(),
            verified_before_lock: if lock { vec!["2".into()] } else { vec![] },
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn early_fan_requires_one_mark_and_both_labels() {
        fn frame(quiet: &str, normal: &str) -> Vec<u8> {
            let mut f = vec![0; 371];
            for (row, text) in [(2, quiet), (3, normal)] {
                for (col, b) in text.bytes().enumerate() {
                    f[9 + row * 40 + col] = if b == b'*' { 174 } else { b - 32 };
                }
            }
            f
        }
        assert_eq!(fan_mode(&frame("[*] QUIET  MODE (SSB ONLY)", "[ ] NORMAL MODE")).unwrap(), "Quiet");
        assert_eq!(fan_mode(&frame("[ ] QUIET MODE", "[*] NORMAL MODE (ALL MODES)")).unwrap(), "Normal");
        assert!(fan_mode(&frame("[*] QUIET MODE", "[*] NORMAL MODE")).is_err());
        assert!(fan_mode(&frame("[ ] QUIET MODE", "[ ] NORMAL MODE")).is_err());
        assert!(fan_mode(&frame("[ ] UNKNOWN", "[*] NORMAL MODE")).is_err());
    }

    #[test]
    fn values_from_stop_text() {
        assert_eq!(value_of("[*] COMBINER MODE", "[ ] COMBINER MODE"), "on");
        assert_eq!(value_of("[ ] SO2R", "[ ] SO2R"), "off");
        assert_eq!(value_of("ANT1: RX Also", "ANT1: RTX"), "RX Also");
        assert_eq!(value_of("BEEP    On", "BEEP    Off"), "On");
        assert_eq!(value_of("1t", "N"), "1");
        assert_eq!(value_of("1b", "1"), "1b");
        assert_eq!(value_of("2r", "N"), "2");
        assert_eq!(value_of("N", "1t"), "NO");
        assert_eq!(value_of("NO", "N"), "NO");
    }

    #[test]
    fn planner_refuses_impossible_targets() {
        use crate::menu::planner::proposed;
        let lib = Library::by_build(0).unwrap();
        let grid = "SET ANTENNA ON BANK \"A\"";
        let mut pages = Pages::new();
        for (name, p) in &lib.pages {
            let mut v = Values::new();
            for st in &p.stops {
                if st.kind == "cycle" {
                    let first = st.values.as_ref().unwrap()[0].clone();
                    let val = if name == CONFIG { "off".to_string() } else if name == grid { "NO".into() } else { canon(&first) };
                    v.insert(stop_key(&st.help, &st.label), val);
                }
            }
            pages.insert(name.clone(), Some(v));
        }
        pages.insert("MAIN".into(), Some(Values::new()));
        let one = |p: &str, k: &str, v: &str| chg(p, k, v);
        let mut dup = one(grid, "SET 1st ANTENNA ON 6m BAND", "4");
        dup.insert((grid.into(), "SET 2nd ANTENNA ON 6m BAND".into()), "4".into());
        assert!(proposed(&lib, &pages, &dup).unwrap_err().is_conflict());
        let mut modes = one(CONFIG, COMBINER, "on");
        modes.insert((CONFIG.into(), "SO2R MATRIX ANTENNA SWITCH".into()), "on".into());
        assert!(proposed(&lib, &pages, &modes).unwrap_err().is_conflict());
        assert!(proposed(&lib, &pages, &one(grid, "SET 1st ANTENNA ON 6m BAND", "3")).is_ok());
    }
}
