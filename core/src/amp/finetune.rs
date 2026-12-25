//! Fine-tune the ATU match: step L and C on the amp's MANUAL TUNE page while the user transmits a
//! low-power carrier, and save the setting with the lowest SWR on that same carrier (the amp saves
//! only while transmitting). It is saved only if it is clearly better than the stored match, both
//! read again right before (see worth_saving); STOP, or any doubt, saves nothing.
//!
//! The amp's own SWR alarms don't run on that page, so every limit is checked here. An unsaved L/C
//! is dropped by DISPLAY, which makes the amp reload its stored match; every way out ends with that
//! and then reads the stored match back.

use super::atu_rows::ROWS;
use super::*;
use crate::menu::keys::{DISPLAY, RIGHT, SET, TUNE};
use crate::menu::screen::{cat_error, focus, rows, squash, title};
use crate::menu::Device;

type R<T> = std::result::Result<T, String>;

/// The only firmware whose MANUAL TUNE page, keys and SAVE rules have been checked.
const FIRMWARE: &str = "09_11_21_B_V3";
/// Stop above this. A setting tried on the way that reads more than SKIP_ATU (or 0.5 more than the
/// stored match, if that is higher) is left at once and the search goes on.
const MAX_ATU: f64 = 5.0;
const SKIP_ATU: f64 = 3.0;
const MAX_ANT: f64 = 3.5;
const MAX_WATTS: f64 = 30.0;
/// Longest carrier. A setting is tried only if there is time after it to read the stored and the
/// best match again and save within SEARCH_AIR seconds.
const MAX_AIR: Duration = Duration::from_secs(25);
const SEARCH_AIR: f64 = 23.0;
/// A window that started a run says so again on every status it gets ("watch"). Without it for this
/// long the run stops unsaved: nobody might be there to end the carrier.
const WATCHED: Duration = Duration::from_secs(5);
/// How long to wait for a carrier.
const WAIT_USER: Duration = Duration::from_secs(300);
/// A new L/C shows in the SWR within 0.4 s (measured on a 1.3K-FA, 2026-12).
const SETTLE_MS: u64 = 450;
const AVERAGE_MS: u64 = 250;
/// Below this on the amp's meter the SWR moves in steps too coarse to compare settings: at 0 W on
/// 40 m a real amp gave 1.76 and 1.95 for quite different ones.
const MIN_WATTS: f64 = 0.5;
/// Good enough: readings can't tell anything below this apart.
const PERFECT: f64 = 1.055;
const WEAK: &str = "too little signal to compare settings: use more power, up to 20 W";
const PF: [f64; 10] = [2.5, 5.0, 10.0, 20.0, 40.0, 80.0, 164.0, 328.0, 660.0, 1320.0];
const L_KEYS: [(i32, u8, u8); 3] = [(10, 0x1d, 0x1c), (5, 0x1f, 0x1e), (1, 0x06, 0x05)];
const C_KEYS: [(i32, u8, u8); 3] = [(50, 0x19, 0x18), (10, 0x1b, 0x1a), (1, 0x08, 0x07)];

/// L in 0.05 uH steps (0-127), C as the amp's 10-bit relay number, `hi`: the capacitor side.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Lc {
    pub l: i32,
    pub c: i32,
    pub hi: bool,
}

impl Lc {
    pub fn uh(self) -> f64 {
        self.l as f64 * 0.05
    }
    pub fn pf(self) -> f64 {
        (0..10).filter(|i| self.c >> i & 1 == 1).fold(0.0, |a, i| a + PF[i])
    }
    fn json(self) -> Value {
        json!({ "l": (self.uh() * 100.0).round() / 100.0, "c": self.pf(), "side": if self.hi { "Hi" } else { "Lo" } })
    }
    fn from_json(v: &Value) -> Option<Self> {
        Some(Self { l: (v["l"].as_f64()? / 0.05).round() as i32, c: c_index(v["c"].as_f64()?)?, hi: v["side"] == "Hi" })
    }
}

impl std::fmt::Display for Lc {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{:.2} uH, {:.1} pF {}", self.uh(), self.pf(), if self.hi { "Hi" } else { "Lo" })
    }
}

/// The relay number for a capacitance the page shows.
fn c_index(pf: f64) -> Option<i32> {
    let (mut rest, mut c) = (pf, 0);
    for i in (0..10).rev() {
        if rest > PF[i] - 0.06 {
            rest -= PF[i];
            c |= 1 << i;
        }
    }
    (rest.abs() < 0.06).then_some(c)
}

/// What the MANUAL TUNE page shows. L and C are missing for a moment while it is drawn.
#[derive(Debug, PartialEq)]
struct Page {
    khz: Option<u32>,
    row: Option<usize>,
    lc: Option<Lc>,
    /// TUNE would save now (it reads TUNING while receiving).
    save: bool,
}

fn number(s: &str) -> Option<f64> {
    s.split(|c: char| !c.is_ascii_digit() && c != '.').find(|t| t.contains('.')).and_then(|t| t.parse().ok())
}

fn page(f: &[u8]) -> Option<Page> {
    let r = rows(f);
    if !r[0].contains("MANUAL TUNE ON") {
        return None;
    }
    let khz = r[1].split_once("MHz").and_then(|(a, _)| number(a)).map(|m| (m * 1000.0).round() as u32);
    let row = r[1].split_once("SUB-BAND:").and_then(|(_, b)| b.split_whitespace().next()?.parse().ok());
    let side = if r[3].contains("Hi") { Some(true) } else { r[3].contains("Lo").then_some(false) };
    let lc = (|| Some(Lc { l: (number(&r[2])? / 0.05).round() as i32, c: c_index(number(&r[3])?)?, hi: side? }))();
    Some(Page { khz, row, lc, save: r[4].contains("]:SAVE") })
}

/// The frequency must lie in the range of the memory in use: a counter reading can hold the amp on
/// a neighbour's memory, and the match would then belong to another frequency.
fn check_row(p: &Page) -> R<(u32, usize)> {
    let khz = p.khz.filter(|k| *k > 0).ok_or("the amp shows no CAT frequency")?;
    let row = p.row.ok_or("the amp shows no sub-band")?;
    match ROWS.get(row) {
        Some((lo, hi)) if (*lo..=*hi).contains(&khz) => Ok((khz, row)),
        _ => Err(format!("the amp uses the memory of another frequency (sub-band {row} at {khz} kHz). Change frequency and come back, then try again")),
    }
}

/// L and C steps (keys' units) worth trying on a frequency, and a finer C step for the end. C moves
/// by 10 cost one key and by 5 cost five, so the fine ones come last.
fn steps(khz: u32) -> (i32, i32, i32) {
    match khz {
        0..=2_999 => (10, 50, 50),
        3_000..=4_999 => (5, 30, 30),
        5_000..=8_999 => (2, 20, 20),
        9_000..=17_999 => (1, 10, 10),
        18_000..=39_999 => (1, 10, 5),
        _ => (1, 10, 3),
    }
}

/// Least gain worth saving: about one step of the SWR reading, which is coarser at low power.
fn better(watts: f64) -> f64 {
    match watts {
        w if w < 1.5 => 0.10,
        w if w < 3.5 => 0.05,
        _ => 0.03,
    }
}

/// Number of keys a change takes, and the first of them. Overshooting with a bigger key and
/// stepping back is used where it saves keys and stays within 0..=max.
fn next_key(at: i32, to: i32, max: i32, keys: &[(i32, u8, u8); 3]) -> (i32, i32) {
    let plain = |d: i32| keys.iter().fold((d.abs(), 0), |(d, n), k| (d % k.0, n + d / k.0)).1;
    let d = to - at;
    keys.iter()
        .flat_map(|k| [k.0, -k.0])
        .filter(|k| (0..=max).contains(&(at + k)))
        .map(|k| (1 + plain(d - k), k))
        .min_by_key(|(n, k)| (*n, (d - k).abs()))
        .unwrap()
}

/// Something that dials a setting and reads its SWR: the amp, or a formula in the tests.
trait Meter {
    fn measure(&mut self, l: i32, c: i32) -> R<f64>;
    /// Whether there is time for a setting and for going back to the best one.
    fn more(&self, to: (i32, i32), best: (i32, i32)) -> bool;
}

/// Keys from one setting to another.
fn keys_between(a: (i32, i32), b: (i32, i32)) -> i32 {
    let n = |a: i32, b: i32, max, k| if a == b { 0 } else { next_key(a, b, max, k).0 };
    n(a.0, b.0, 127, &L_KEYS) + n(a.1, b.1, 1023, &C_KEYS)
}

/// Seconds on the air to try `to`, then read the stored match and the best one again and save, at
/// `key` seconds a key and `read` seconds a reading.
fn trip(at: (i32, i32), to: (i32, i32), stored: (i32, i32), best: (i32, i32), key: f64, read: f64) -> f64 {
    let last = keys_between(stored, best).max(keys_between(stored, to));
    1.0 + 3.0 * read + (keys_between(at, to) + keys_between(to, stored) + last) as f64 * key
}

/// SWR readings of one setting.
#[derive(Clone, Debug)]
struct Reading {
    mean: f64,
    min: f64,
    max: f64,
    watts: f64,
}

/// The rule for saving: never a match that is worse, equal or in doubt. `a`: the stored match, read
/// at the start and again at the end; `b`: the new one, read last, and `found`: what it read in the
/// search. The gain must also exceed what either of them moved by meanwhile. Err says why not.
fn worth_saving(a: &[Reading], b: &Reading, found: f64) -> R<()> {
    if a.is_empty() || a.iter().chain([b]).any(|r| r.watts < MIN_WATTS || r.min < 1.0 || !r.max.is_finite()) {
        return Err(WEAK.into());
    }
    // Whole watts on the amp's side: allow one for rounding.
    let (lo, hi) = a.iter().chain([b]).fold((f64::MAX, 0f64), |(l, h), r| (l.min(r.watts), h.max(r.watts)));
    if hi - lo > 1.0 + 0.3 * lo {
        return Err(format!("the power changed ({lo:.0} to {hi:.0} W), so the readings can't be compared"));
    }
    let (low, high) = a.iter().fold((f64::MAX, 0f64), |(l, h), r| (l.min(r.mean), h.max(r.mean)));
    let need = better(lo) + (high - low).max((b.mean - found).abs());
    if a.iter().all(|r| b.mean <= r.mean - need && b.max < r.min) {
        Ok(())
    } else {
        Err("not better".into())
    }
}

struct Found {
    l: i32,
    c: i32,
    swr: f64,
    complete: bool,
}

/// Pattern search from the stored match: try each neighbour, keep going the way that helps, and
/// start with bigger steps on a poor match. `seen` keeps the readings, so that a search that ran
/// out of time goes on from its best setting without trying the same ones again.
fn search(m: &mut dyn Meter, seen: &mut Vec<((i32, i32), f64)>, l0: i32, c0: i32, khz: u32) -> R<Found> {
    let mut step = steps(khz);
    let first = match seen.iter().find(|s| s.0 == (l0, c0)).map(|s| s.1) {
        Some(v) => v,
        None => {
            let v = m.measure(l0, c0)?;
            seen.push(((l0, c0), v));
            v
        }
    };
    let mut best = (l0, c0, first);
    let mut scale = if first > 2.0 && khz < 18_000 { 4 } else if first > 1.5 { 2 } else { 1 };
    let mut fine = false;
    let mut late = false;
    loop {
        let mut moved = false;
        let near = |c: i32| seen.iter().find(|s| s.0 == (best.0, c)).map_or(99.0, |s| s.1);
        let dirs: &[(i32, i32)] = match fine {
            false => &[(-1, 0), (0, -1), (1, 0), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)],
            // The better side of the coarse steps first.
            true if near(best.1 + 10) < near(best.1 - 10) => &[(0, 1), (0, -1)],
            true => &[(0, -1), (0, 1)],
        };
        for &(dl, dc) in dirs {
            let (dl, dc) = (dl * step.0 * scale, dc * step.1 * scale);
            let (mut l, mut c, mut ties) = (best.0, best.1, 0);
            loop {
                (l, c) = (l + dl, c + dc);
                if !(0..=127).contains(&l) || !(0..=1023).contains(&c) {
                    break;
                }
                let known = seen.iter().find(|s| s.0 == (l, c)).map(|s| s.1);
                if best.2 <= PERFECT {
                    return Ok(Found { l: best.0, c: best.1, swr: best.2, complete: true });
                }
                if known.is_none() && !m.more((l, c), (best.0, best.1)) {
                    late = true;
                    break;
                }
                let v = match known {
                    Some(v) => v,
                    None => {
                        let v = m.measure(l, c)?;
                        seen.push(((l, c), v));
                        v
                    }
                };
                if v < best.2 - 0.015 {
                    best = (l, c, v);
                    moved = true;
                    ties = 0;
                } else {
                    ties += 1;
                    // One look past an equal reading: SWR reads in steps of about 0.05 at 15 W.
                    if v > best.2 + 0.015 || ties > 1 {
                        break;
                    }
                }
            }
            if scale > 1 && best.2 <= 1.25 {
                break;
            }
        }
        if scale > 1 && (!moved || best.2 <= 1.25) {
            scale = if best.2 <= 1.25 { 1 } else { scale / 2 };
        } else if !moved && !fine && step.2 < step.1 {
            (fine, step.1) = (true, step.2);
        } else if !moved || fine {
            return Ok(Found { l: best.0, c: best.1, swr: best.2, complete: !late });
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Want {
    Stop,
}

struct Job<'a, 'b> {
    dev: AmpDev<'a>,
    rx: &'b Receiver<Ctl>,
    hist: std::path::PathBuf,
    /// Sent to the dashboards as "fineTune".
    view: Value,
    want: Option<Want>,
    /// Input, bank, band and antenna at the start.
    place: String,
    row: Option<usize>,
    air: Option<Instant>,
    skip_atu: f64,
    closing: bool,
    /// Power while measuring the start: the radio may cut it on a bad match.
    watts: Option<f64>,
    blind: bool,
    /// The setting dialled now, and how long a key takes on this link (seconds, updated as we go).
    at: (i32, i32),
    /// The stored match, and the last reading taken.
    home: (i32, i32),
    last: Option<Reading>,
    /// The window that started this, and when it was last heard.
    watcher: Option<(String, Instant)>,
    key_time: f64,
    /// The same for a reading, without the keys.
    read_time: f64,
    sent: Instant,
}

fn place(s: &Status) -> String {
    format!("input {}, bank {}, {}, antenna {}{}", s.input, s.bank, s.band, s.tx_antenna, s.atu)
}

fn r2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

impl Job<'_, '_> {
    fn set(&mut self, k: &str, v: Value) {
        self.view[k] = v;
    }

    fn phase(&mut self, p: &str) {
        self.set("phase", json!(p));
        self.publish();
    }

    fn publish(&mut self) {
        self.view["air"] = json!(self.air.map(|t| t.elapsed().as_secs()));
        self.dev.amp.fine_tune = Some(self.view.clone());
        self.dev.amp.broadcast_status();
        self.sent = Instant::now();
    }

    /// Requests that came in meanwhile: the buttons of the fine-tune page, everything else refused
    /// at once (queued, it would act on the amp much later).
    fn pump(&mut self) -> R<()> {
        loop {
            let (r, v) = match self.rx.try_recv() {
                Err(std::sync::mpsc::TryRecvError::Empty) => return Ok(()),
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    self.closing = true;
                    return Err("SPE Dash is closing".into());
                }
                Ok(Ctl::FineTune(req, r)) => {
                    let v = match req["action"].as_str() {
                        Some("stop") => Ok(Some(Want::Stop)),
                        Some("history") => {
                            let _ = r.send(json!({ "ok": true, "history": history(&self.hist) }));
                            continue;
                        }
                        Some("watch") => {
                            if let Some(w) = self.watcher.as_mut().filter(|w| req["window"] == json!(w.0)) {
                                w.1 = Instant::now();
                            }
                            Ok(None)
                        }
                        _ => Err("fine-tuning is already running".to_string()),
                    };
                    (r, reply(v.map(|w| self.want = w.or(self.want))))
                }
                Ok(Ctl::Cmd(_, r) | Ctl::SwitchPort(_, r) | Ctl::ReleasePort(_, r) | Ctl::TempUnit(_, r) | Ctl::Settings(_, r)) => {
                    (r, reply(Err("fine-tuning is running".into())))
                }
            };
            let _ = r.send(v);
        }
    }

    fn status(&mut self) -> R<Status> {
        for _ in 0..4 {
            self.dev.amp.write(&protocol::packet(protocol::STATUS));
            if let Some(Frame::Status(s)) = self.dev.wait(250, |f| matches!(f, Frame::Status(_))).map_err(|e| e.msg().to_string())? {
                self.dev.amp.status = Some(s.clone());
                self.air = if s.tx { self.air.or(Some(Instant::now())) } else { None };
                if self.sent.elapsed() > Duration::from_millis(120) {
                    self.publish();
                }
                return Ok(s);
            }
        }
        Err("the amp stopped answering".into())
    }

    /// A STATUS reading with every limit checked.
    fn reading(&mut self, need_tx: bool) -> R<Status> {
        self.pump()?;
        if self.want == Some(Want::Stop) {
            return Err("STOP was pressed".into());
        }
        if self.watcher.as_ref().is_some_and(|w| w.1.elapsed() > WATCHED) {
            return Err("the window that started this was closed or lost its connection".into());
        }
        let s = self.status()?;
        if s.alarm != "N" {
            return Err(format!("amp alarm: {}", s.alarm_text));
        }
        if s.operate {
            return Err("the amp went to OPERATE".into());
        }
        if place(&s) != self.place {
            return Err(format!("the amp changed from {} to {}", self.place, place(&s)));
        }
        if need_tx && !s.tx {
            return Err("the carrier stopped".into());
        }
        if self.air.is_some_and(|t| t.elapsed() > MAX_AIR) {
            return Err(format!("{} s on the air is the limit", MAX_AIR.as_secs()));
        }
        if s.power > MAX_WATTS {
            return Err(format!("{:.0} W is too much power: use 10 to 20 W", s.power));
        }
        if s.swr_ant > MAX_ANT {
            return Err(format!("antenna SWR {:.2} is too high (limit {MAX_ANT})", s.swr_ant));
        }
        if s.swr_atu > MAX_ATU {
            return Err(format!("SWR {:.2} is too high (limit {MAX_ATU:.0})", s.swr_atu));
        }
        Ok(s)
    }

    fn watch(&mut self, ms: u64) -> R<Vec<Status>> {
        let end = Instant::now() + Duration::from_millis(ms);
        let mut out = Vec::new();
        while out.is_empty() || Instant::now() < end {
            out.push(self.reading(true)?);
            if out.last().unwrap().swr_atu > self.skip_atu {
                break;
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        Ok(out)
    }

    fn lcd(&mut self) -> R<Vec<u8>> {
        self.dev.poll().map_err(|e| e.msg().to_string())
    }

    /// The MANUAL TUNE page, still open and on the same memory.
    fn page(&mut self) -> R<Page> {
        let f = self.lcd()?;
        if cat_error(&f) {
            return Err("CAT ERROR on the amp".into());
        }
        let p = page(&f).ok_or_else(|| format!("the amp left MANUAL TUNE (it shows {})", squash(&title(&f))))?;
        match (self.row, p.row) {
            (Some(a), Some(b)) if a != b => Err(format!("the amp changed memory (sub-band {a} to {b})")),
            _ => Ok(p),
        }
    }

    /// L and C as shown, waiting while the page is being drawn.
    fn lc(&mut self) -> R<Lc> {
        for _ in 0..12 {
            if let Some(lc) = self.page()?.lc {
                return Ok(lc);
            }
        }
        Err("can't read L and C on the amp's screen".into())
    }

    /// Dial a setting, one key at a time, each checked on the screen. A key is never sent again.
    fn go_to(&mut self, l: i32, c: i32, mut at: Lc) -> R<Lc> {
        for _ in 0..60 {
            let t = Instant::now();
            self.reading(true)?;
            self.at = (at.l, at.c);
            if self.at == (l, c) {
                return Ok(at);
            }
            // The screen was read after the key before, so it needn't be read again here.
            let on_l = at.l != l;
            let keys = if on_l { &L_KEYS } else { &C_KEYS };
            let by = if on_l { next_key(at.l, l, 127, keys) } else { next_key(at.c, c, 1023, keys) }.1;
            let (_, up, down) = *keys.iter().find(|k| k.0 == by.abs()).unwrap();
            let want = if on_l { Lc { l: at.l + by, ..at } } else { Lc { c: at.c + by, ..at } };
            if !self.dev.amp.write(&protocol::packet(if by > 0 { up } else { down })) {
                return Err("serial write failed".into());
            }
            let end = Instant::now() + Duration::from_millis(700);
            loop {
                let is = self.lc()?;
                if is == want {
                    at = is;
                    self.key_time = 0.7 * self.key_time + 0.3 * t.elapsed().as_secs_f64();
                    break;
                }
                if is == at && Instant::now() > end {
                    return Err("the amp ignored a key".into());
                }
                if is != at {
                    return Err(format!("a key didn't do what it should: {at} became {is}, not {want}"));
                }
            }
        }
        Err("too many keys".into())
    }

    /// Dial a setting and average its SWR. A reading taken after the radio cut its power is not
    /// used, unless it is worse anyway.
    fn read_at(&mut self, l: i32, c: i32, ms: u64) -> R<f64> {
        let (start_at, begun) = (Instant::now(), self.lc()?);
        let keys = keys_between((begun.l, begun.c), (l, c)) as f64;
        let lc = self.go_to(l, c, begun)?;
        // The readings lag behind the key, so a high one may still be from the setting before.
        std::thread::sleep(Duration::from_millis(50));
        let s = self.watch(SETTLE_MS)?;
        let w = if s.last().unwrap().swr_atu > self.skip_atu { s[s.len() - 1..].to_vec() } else { self.watch(ms)? };
        let took = start_at.elapsed().as_secs_f64() - keys * self.key_time;
        self.read_time = 0.5 * self.read_time + 0.5 * took.clamp(0.7, 5.0);
        let mean = |f: fn(&Status) -> f64| w.iter().map(f).sum::<f64>() / w.len() as f64;
        let (swr, watts) = (mean(|s| s.swr_atu), mean(|s| s.power));
        let blind = w.iter().any(|s| s.swr_atu == 0.0);
        let start = *self.watts.get_or_insert(watts);
        // Before anything is compared; putting an old match back compares nothing.
        if !blind && watts < MIN_WATTS && start < MIN_WATTS && self.view["putback"] == false {
            return Err(WEAK.into());
        }
        // The amp gives whole watts: 3 to 2 W is no real drop.
        let weak = blind || watts < MIN_WATTS || watts < 0.7 * start - 0.5;
        if blind && (self.blind || self.view["steps"].as_array().is_none_or(|a| a.is_empty())) {
            return Err(WEAK.into());
        }
        self.blind = blind;
        let (min, max) = w.iter().fold((f64::MAX, 0f64), |(l, h), s| (l.min(s.swr_atu), h.max(s.swr_atu)));
        self.last = Some(Reading { mean: swr, min, max, watts });
        let mut step = lc.json();
        step["swr"] = json!(r2(swr));
        step["ant"] = json!(w.last().unwrap().swr_ant);
        step["weak"] = json!(weak);
        log!("fine-tune: {lc}: SWR {swr:.2}, antenna {:.2}, {watts:.0} W{}", w.last().unwrap().swr_ant, if weak { " (power dropped)" } else { "" });
        self.view["steps"].as_array_mut().unwrap().push(step.clone());
        let best = self.view["best"]["swr"].as_f64();
        if !weak && best.is_none_or(|b| swr < b) {
            self.set("best", step);
        }
        self.publish();
        Ok(match best {
            _ if blind => 99.0,
            Some(b) if weak && swr < b => 99.0,
            _ => swr,
        })
    }

    fn press(&mut self, key: u8) -> R<Vec<u8>> {
        self.dev.press(key).map_err(|e| e.msg().to_string())
    }

    /// Home screen -> SET -> MANUAL TUNE; returns what the page shows.
    fn open_page(&mut self) -> R<(Page, Lc)> {
        let f = self.dev.settle().map_err(|e| e.msg().to_string())?;
        if cat_error(&f) {
            return Err("the amp shows CAT ERROR: clear it first".into());
        }
        if title(&f) != "HOME" {
            return Err("the amp isn't on its normal screen: press DISPLAY first".into());
        }
        let mut f = self.press(SET)?;
        for _ in 0..14 {
            if !title(&f).starts_with("SETUP OPTIONS") {
                return Err(format!("expected the SET menu, the amp shows {}", squash(&title(&f))));
            }
            if focus(&f).is_some_and(|x| x.2 == "MANUAL TUNE") {
                break;
            }
            f = self.press(RIGHT)?;
        }
        if focus(&f).is_none_or(|x| x.2 != "MANUAL TUNE") {
            return Err("MANUAL TUNE is not in the SET menu".into());
        }
        self.press(SET)?;
        // Title first, L and C later: wait until two reads agree.
        let mut last = None;
        for _ in 0..40 {
            let p = self.page()?;
            if p.lc.is_some() && Some(&p) == last.as_ref() {
                let lc = p.lc.unwrap();
                return Ok((p, lc));
            }
            last = Some(p);
            std::thread::sleep(Duration::from_millis(60));
        }
        Err("can't read the MANUAL TUNE page".into())
    }

    fn wait_carrier(&mut self, phase: &str) -> R<()> {
        self.phase(phase);
        Wait::new(WAIT_USER).until("no carrier seen", || {
            let s = self.reading(false)?;
            if s.tx && s.swr_atu == 0.0 && self.air.is_some_and(|t| t.elapsed() > Duration::from_secs(4)) {
                return Err(WEAK.into());
            }
            if !s.tx {
                self.page()?;
            }
            Ok(s.tx && s.swr_atu > 0.0)
        })
    }

    /// Tell the user to stop transmitting and wait for it.
    fn wait_rx(&mut self) -> R<()> {
        // No false alarm when the radio is already receiving.
        let tx = self.status()?.tx;
        self.set("stopTx", json!(tx));
        self.publish();
        let r = Wait::new(Duration::from_secs(120)).until("the radio is still transmitting", || {
            let _ = self.pump();
            Ok(self.closing || !self.status()?.tx)
        });
        self.set("stopTx", json!(false));
        r
    }

    /// TUNE saves on this page only while transmitting; receiving, it would start a tune instead.
    /// So the page must offer SAVE and STATUS must show the carrier right before the key.
    fn save(&mut self, new: Lc, below: f64) -> R<()> {
        if self.lc()? != new {
            return Err("L and C changed before saving".into());
        }
        if !self.page()?.save {
            return Err("the amp doesn't offer SAVE".into());
        }
        let s = self.reading(true)?;
        if s.swr_atu < 1.0 || s.swr_atu > below {
            return Err(format!("not saved: the SWR changed to {:.2} at the last moment", s.swr_atu));
        }
        if !self.dev.amp.write(&protocol::packet(TUNE)) {
            return Err("serial write failed".into());
        }
        self.set("stopTx", json!(true));
        self.publish();
        log!("fine-tune: TUNE sent to save {new}");
        let start = Instant::now();
        let mut storing = false;
        while start.elapsed() < Duration::from_secs(if storing { 15 } else { 2 }) {
            let now = rows(&self.lcd()?).concat().contains("STORING");
            if storing && !now {
                break;
            }
            storing |= now;
            self.status()?;
        }
        Ok(())
    }

    /// Leave the page (the amp reloads its stored match), open it again and read that match.
    /// None: the amp is on another memory now, so the match can't be read.
    fn leave(&mut self) -> R<Option<Lc>> {
        // A link that dropped for a moment: give it time, the amp may still hold a trial setting.
        let back = Instant::now() + Duration::from_secs(30);
        while let Err(e) = self.status() {
            if Instant::now() > back || self.dev.amp.port.is_none() {
                return Err(e);
            }
        }
        let still = self.wait_rx();
        let f = self.dev.settle().map_err(|e| e.msg().to_string())?;
        if title(&f) != "HOME" {
            let f = self.press(DISPLAY)?;
            if title(&f) != "HOME" {
                return Err("the amp didn't leave MANUAL TUNE".into());
            }
        }
        still?;
        if self.closing {
            return Ok(None);
        }
        // CAT ERROR throws the amp out of its menus: read the match once it has cleared.
        for _ in 0..40 {
            if !cat_error(&self.lcd()?) {
                break;
            }
            std::thread::sleep(Duration::from_millis(300));
        }
        let row = self.row.take();
        let (p, lc) = self.open_page()?;
        let f = self.press(DISPLAY)?;
        if title(&f) != "HOME" {
            return Err("the amp didn't leave MANUAL TUNE".into());
        }
        Ok((row.is_none() || row == p.row).then_some(lc))
    }

    /// The whole run. `back`: a stored match to put back instead of searching.
    fn run(&mut self, back: Option<&Value>, before: &mut Before, hist: &std::path::Path) {
        let mut stored = None;
        let mut saving = None;
        let r = self.work(back, before, hist, &mut stored, &mut saving);
        if let Err(e) = &r {
            log!("fine-tune: stopped: {e}");
        }
        // A user's STOP must not cut the clean-up short.
        self.want = None;
        let Some(old) = stored else {
            // The page may be open even if it couldn't be read.
            if self.lcd().is_ok_and(|f| title(&f) != "HOME" && (page(&f).is_some() || title(&f).starts_with("SETUP OPTIONS"))) {
                let _ = self.press(DISPLAY);
            }
            self.finish("failed", r.err());
            return;
        };
        self.phase("leaving");
        let is = self.leave();
        log!("fine-tune: stored match now {}", is.as_ref().map(|l| l.map_or("not read".into(), |l| l.to_string())).unwrap_or_else(|e| format!("unknown ({e})")));
        let why = r.as_ref().err().cloned();
        match (is, saving) {
            // Nothing was saved, and leaving the page dropped the trial setting.
            (Ok(None), None) => self.finish("failed", why),
            (Ok(None), Some(_)) => self.finish("check", Some("the amp changed memory, so the save couldn't be checked".into())),
            (Err(e), _) => {
                let e = why.map(|w| format!("{w}; {e}")).unwrap_or(e);
                self.finish("check", Some(format!("{e}. CHECK THE AMP: if MANUAL TUNE is open, press DISPLAY on it")));
            }
            (Ok(Some(l)), Some(new)) if l == new => {
                keep(hist, |h| {
                    if let Some(x) = h.first_mut() {
                        x["saved"] = json!(true);
                    }
                });
                self.finish("saved", None);
            }
            (Ok(Some(l)), Some(_)) if l == old => self.finish("failed", why.or(Some("the amp did not save; the old match is still stored".into()))),
            (Ok(Some(l)), None) if l == old => match why {
                Some(e) => self.finish("failed", Some(e)),
                None => self.finish("nobetter", None),
            },
            (Ok(Some(l)), _) => self.finish("check", Some(format!("CHECK THE AMP: the stored match was {old} and is now {l}"))),
        }
    }

    fn finish(&mut self, phase: &str, error: Option<String>) {
        self.set("error", json!(error));
        self.set("running", json!(false));
        self.set("stopTx", json!(false));
        self.phase(phase);
    }

    fn work(&mut self, back: Option<&Value>, before: &mut Before, hist: &std::path::Path, stored: &mut Option<Lc>, saving: &mut Option<Lc>) -> R<()> {
        let (p, old) = self.open_page()?;
        *stored = Some(old);
        let (khz, row) = check_row(&p)?;
        self.row = Some(row);
        self.set("khz", json!(khz));
        self.set("row", json!(row));
        self.set("stored", old.json());
        log!("fine-tune: {khz} kHz, sub-band {row}, {}; stored match {old}", self.place);

        if let Some(b) = back {
            if b["row"] != json!(row) || b["place"] != json!(self.place) {
                return Err(format!("that match belongs to {} kHz, {}", b["khz"], b["place"].as_str().unwrap_or("?")));
            }
            let to = Lc::from_json(&b["old"]).filter(|t| t.hi == old.hi).ok_or("that match can't be put back")?;
            self.wait_carrier("waiting")?;
            self.phase("saving");
            let v = self.read_at(to.l, to.c, 600)?;
            // The user's own choice: whatever it reads, within the limits.
            return self.store(hist, khz, row, old, None, to, v, MAX_ATU, saving);
        }

        self.wait_carrier("waiting")?;
        self.phase("searching");
        self.home = (old.l, old.c);
        let first = self.read_at(old.l, old.c, 400)?;
        let mut stored_reads = vec![self.last.clone().unwrap()];
        self.skip_atu = SKIP_ATU.max(first + 0.5);
        self.set("storedSwr", json!(r2(first)));
        // The antenna side of the ATU: about what the amp would see with the ATU bypassed.
        let ant = self.view["steps"][0]["ant"].clone();
        self.set("antSwr", ant);
        // Readings of an earlier run that ran out of time, if they were taken at the same power.
        let watts = stored_reads[0].watts;
        if before.watts > watts + 1.0 + 0.3 * watts || watts > before.watts + 1.0 + 0.3 * before.watts || before.at != (row, self.place.clone()) {
            *before = Before { at: (row, self.place.clone()), watts, seen: Vec::new() };
        }
        before.seen.retain(|s| s.0 != self.home);
        before.seen.push((self.home, first));
        let f = search(self, &mut before.seen, old.l, old.c, khz)?;
        self.set("complete", json!(f.complete));
        if f.complete {
            before.seen.clear();
        }
        let new = Lc { l: f.l, c: f.c, hi: old.hi };
        log!("fine-tune: best {new}: SWR {:.2}, stored match {first:.2}{}", f.swr, if f.complete { "" } else { "; time ran out" });
        let show = |s: &mut Self, lc: Lc, swr: f64| {
            let mut b = lc.json();
            b["swr"] = json!(r2(swr));
            s.set("best", b);
        };
        if new == old || f.swr > first - better(watts) {
            show(self, old, first);
            return Ok(());
        }

        // Both again, one right after the other, then save on the same carrier.
        self.phase("saving");
        self.read_at(old.l, old.c, 400)?;
        stored_reads.push(self.last.clone().unwrap());
        self.read_at(new.l, new.c, 400)?;
        let b = self.last.clone().unwrap();
        show(self, new, b.mean);
        if let Err(e) = worth_saving(&stored_reads, &b, f.swr) {
            log!("fine-tune: not saved: {e} (stored {stored_reads:.2?}, new {b:.2?}, in the search {:.2})", f.swr);
            before.seen.clear();
            show(self, old, first);
            return if e == "not better" { Ok(()) } else { Err(e) };
        }
        let below = stored_reads.iter().map(|r| r.min).fold(f64::MAX, f64::min) - 0.01;
        self.store(hist, khz, row, old, Some(stored_reads[1].mean), new, b.mean, below, saving)
    }

    /// Note the old values in the history file first, then save.
    #[allow(clippy::too_many_arguments)]
    fn store(&mut self, hist: &std::path::Path, khz: u32, row: usize, old: Lc, old_swr: Option<f64>, new: Lc, swr: f64, below: f64, saving: &mut Option<Lc>) -> R<()> {
        let e = json!({ "at": epoch_ms(), "khz": khz, "row": row, "place": self.place, "old": old.json(), "oldSwr": old_swr.map(r2),
            "new": new.json(), "newSwr": r2(swr), "saved": false });
        if !keep(hist, |h| h.insert(0, e.clone())) {
            return Err(format!("not saved: can't write the old values to {}", hist.display()));
        }
        *saving = Some(new);
        self.save(new, below)
    }
}

impl Meter for Job<'_, '_> {
    fn measure(&mut self, l: i32, c: i32) -> R<f64> {
        // The stored match was measured just before the search.
        let done = self.view["steps"].as_array().filter(|a| a.len() == 1).map(|a| a[0].clone());
        if let Some(s) = done.filter(|s| Lc::from_json(s).is_some_and(|x| (x.l, x.c) == (l, c))) {
            return Ok(s["swr"].as_f64().unwrap_or(99.0));
        }
        self.read_at(l, c, AVERAGE_MS)
    }
    fn more(&self, to: (i32, i32), best: (i32, i32)) -> bool {
        self.air.is_some_and(|t| t.elapsed().as_secs_f64() + trip(self.at, to, self.home, best, self.key_time, self.read_time) < SEARCH_AIR)
    }
}

/// What a run that ran out of time has tried already, for the next one on the same memory.
#[derive(Default)]
pub(super) struct Before {
    at: (usize, String),
    watts: f64,
    seen: Vec<((i32, i32), f64)>,
}

struct Wait(Instant);

impl Wait {
    fn new(d: Duration) -> Self {
        Self(Instant::now() + d)
    }
    fn until(self, late: &str, mut f: impl FnMut() -> R<bool>) -> R<()> {
        while !f()? {
            if Instant::now() > self.0 {
                return Err(late.into());
            }
            std::thread::sleep(Duration::from_millis(40));
        }
        Ok(())
    }
}

/// The last saves, newest first: finetune.json beside the settings file.
fn history(path: &std::path::Path) -> Vec<Value> {
    std::fs::read_to_string(path).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
}

fn keep(path: &std::path::Path, f: impl FnOnce(&mut Vec<Value>)) -> bool {
    let mut h = history(path);
    f(&mut h);
    h.truncate(200);
    config::write_json(path, &json!(h)).is_ok()
}

impl Amp {
    fn fine_tune_refused(&self) -> Option<&'static str> {
        if self.port.is_none() || !self.online {
            return Some("the amp is not connected");
        }
        let Some(st) = &self.status else { return Some("no status from the amp yet") };
        Some(match st {
            _ if self.one_k || st.model != "13K" => "only the 1.3K-FA for now",
            _ if st.operate => "put the amp in STANDBY first",
            _ if st.tx => "stop transmitting first",
            _ if self.cat_error => "the amp shows CAT ERROR: clear it first",
            _ if st.warning != "N" || st.alarm != "N" => "the amp shows a warning or alarm: clear it first",
            // Checked on the firmware's code: with the ATU bypassed the L and C keys do nothing.
            _ if st.atu == "t" => "this is a tunable antenna: the amp keeps its ATU off",
            _ if st.atu != "a" => "the ATU is off (bypassed) on this antenna, so L and C do nothing. Turn it on in AMP SETTINGS",
            _ => return None,
        })
    }

    /// {"action": "start"} searches ("continue": true: without trying again what the run before, out
    /// of time, has tried) and saves a better match; "putback" with "at" stores the old match of that save again;
    /// "history" lists the saves. "stop" goes to a running job (Job::pump).
    /// Start is answered at once; the job then runs here and reports in "fineTune".
    pub(super) fn fine_tune(&mut self, req: Value, r: oneshot::Sender<Value>, rx: &Receiver<Ctl>) {
        let hist = self.cfg_path.with_file_name("finetune.json");
        let list = history(&hist);
        let back = match req["action"].as_str() {
            Some("start") => None,
            Some("history") => {
                let _ = r.send(json!({ "ok": true, "history": list }));
                return;
            }
            Some("putback") => match list.into_iter().find(|h| h["at"] == req["at"]) {
                Some(h) => Some(h),
                None => {
                    let _ = r.send(reply(Err("no such save".into())));
                    return;
                }
            },
            // Late ones from a run that has just ended.
            Some("watch") => {
                let _ = r.send(reply(Ok(())));
                return;
            }
            _ => {
                let _ = r.send(reply(Err("fine-tuning is not running".into())));
                return;
            }
        };
        if let Some(e) = self.fine_tune_refused() {
            let _ = r.send(reply(Err(e.into())));
            return;
        }
        self.pending = None;
        self.poll_at = None;
        self.queue.clear();
        let st = self.status.clone().unwrap();
        let mut fw = self.menu_firmware.take().filter(|(m, _)| *m == st.model).map(|(_, f)| f);
        let mut before = std::mem::take(&mut self.fine_before);
        if req["continue"] != true {
            before = Before::default();
        }
        let mut job = Job {
            dev: AmpDev { amp: self, frame: Vec::new(), keys: 0 },
            rx,
            hist: hist.clone(),
            view: json!({ "running": true, "steps": [], "putback": back.is_some(), "airMax": MAX_AIR.as_secs(), "window": req["window"] }),
            want: None,
            place: place(&st),
            row: None,
            air: None,
            skip_atu: MAX_ATU,
            closing: false,
            watts: None,
            blind: false,
            at: (0, 0),
            home: (0, 0),
            last: None,
            watcher: req["window"].as_str().map(|w| (w.to_string(), Instant::now())),
            key_time: 0.4,
            read_time: 0.95,
            sent: Instant::now(),
        };
        job.phase("checking");
        let _ = r.send(reply(Ok(())));
        job.dev.drain();
        let known = match &fw {
            Some(_) => Ok(()),
            None => crate::menu::jobs::identify(&mut job.dev).map_err(|e| e.msg().to_string()).map(|(lib, info)| {
                fw = Some(crate::menu::jobs::Ident { firmware: lib.firmware, model: lib.model, info: info.into_iter().take(6).collect() });
            }),
        };
        match known {
            Err(e) => job.finish("failed", Some(format!("can't read the amp's firmware: {e}"))),
            Ok(()) if fw.as_ref().is_some_and(|f| f.firmware != FIRMWARE) => {
                let f = fw.as_ref().unwrap().firmware.clone();
                job.finish("failed", Some(format!("firmware {f} hasn't been checked for this yet (only {FIRMWARE})")));
            }
            Ok(()) => job.run(back.as_ref(), &mut before, &hist),
        }
        // Refuse what came in during the last screens, rather than run it now.
        let _ = job.pump();
        drop(job);
        self.fine_before = before;
        self.menu_firmware = fw.map(|f| (st.model, f));
        self.parser = Parser::default();
        self.schedule_poll(Some(0));
        self.broadcast_status();
    }
}

#[cfg(test)]
#[path = "finetune_tests.rs"]
mod tests;
