//! SPE Expert 1.3K-FA / 1.5K-FA / 2K-FA serial protocol.
//! (The older 1K-FA speaks a different, binary protocol at 9600 baud: see proto1k.rs. Its
//! STATUS packets are recognized here too, and decoded into the same Status.)
//! Reference: SPE "Application Programmer's Guide" Rev 1.1 (15.10.2015).
//!
//! Host -> amp : 55 55 55 CNT DATA... CHK      (CHK = sum(DATA) & 0xFF)
//! Amp  -> host: AA AA AA CNT DATA... CHK...
//!   ACK    : AA AA AA 01 <cmd> <cmd>
//!   STATUS : AA AA AA 43 <67 ASCII CSV bytes> <chk lo> <chk hi> [, CR LF]
//!   LCD    : AA AA AA 6A <367 bytes>: one screen per RCU_ON (0x80) request, 371 bytes in all
//!            (measured 2026-12-03; nothing more until the next RCU_ON). Text is ASCII - 0x20.
//!            Payload byte 4, bit 0x40 CLEAR = front-panel TUNE LED on (armed or tuning;
//!            from vu2cpl/spe-remote, confirmed on this amp). Bit 0x20 CLEAR = a SET menu page
//!            is open (its green LED; captured on a 1.3K-FA 2026-12-15: menus 0xD8, the
//!            STANDBY screen 0xF8, OPERATE 0xE8).

use serde::Serialize;

pub const STATUS: u8 = 0x90;
pub const RCU_ON: u8 = 0x80;
pub const RCU_OFF: u8 = 0x81;
pub const LCD_FRAME_LEN: usize = 371;

/// Key commands the clients may send, by name (power_on is handled separately: no serial command).
pub fn key_code(name: &str) -> Option<u8> {
    Some(match name {
        "input" => 0x01,
        "band_down" => 0x02,
        "band_up" => 0x03,
        "antenna" => 0x04,
        "l_minus" => 0x05,
        "l_plus" => 0x06,
        "c_minus" => 0x07,
        "c_plus" => 0x08,
        "tune" => 0x09,
        "switch_off" => 0x0a,
        "power" => 0x0b, // power level L/M/H
        "display" => 0x0c,
        "operate" => 0x0d, // toggles OPERATE / STANDBY
        "cat" => 0x0e,
        "left" => 0x0f,
        "right" => 0x10,
        "set" => 0x11,
        "backlight_on" => 0x82,
        "backlight_off" => 0x83,
        _ => return None,
    })
}

pub fn packet(code: u8) -> [u8; 6] {
    [0x55, 0x55, 0x55, 0x01, code, code]
}

fn band(code: &str) -> Option<&'static str> {
    Some(match code {
        "00" => "160m",
        "01" => "80m",
        "02" => "60m",
        "03" => "40m",
        "04" => "30m",
        "05" => "20m",
        "06" => "17m",
        "07" => "15m",
        "08" => "12m",
        "09" => "10m",
        "10" => "6m",
        "11" => "4m",
        _ => return None,
    })
}

fn warning(c: &str) -> String {
    match c {
        "M" => "ALARM AMPLIFIER",
        "A" => "NO SELECTED ANTENNA",
        "S" => "SWR ANTENNA",
        "B" => "NO VALID BAND",
        "P" => "POWER LIMIT EXCEEDED",
        "O" => "OVERHEATING",
        "Y" => "ATU NOT AVAILABLE",
        "W" => "TUNING WITH NO POWER",
        "K" => "ATU BYPASSED",
        "R" => "POWER SWITCH HELD BY REMOTE",
        "T" => "COMBINER OVERHEATING",
        "C" => "COMBINER FAULT",
        "N" => "",
        _ => return format!("WARNING {c}"),
    }
    .into()
}

fn alarm(c: &str) -> String {
    match c {
        "S" => "SWR EXCEEDING LIMITS",
        "A" => "AMPLIFIER PROTECTION",
        "D" => "INPUT OVERDRIVING",
        "H" => "EXCESS OVERHEATING",
        "C" => "COMBINER FAULT",
        "N" => "",
        _ => return format!("ALARM {c}"),
    }
    .into()
}

/// Like JavaScript's parseFloat: the longest numeric prefix, 0 if none.
fn num(s: &str) -> f64 {
    let s = s.trim();
    let mut end = 0;
    for (i, c) in s.char_indices() {
        if c.is_ascii_digit() || c == '.' || ((c == '-' || c == '+') && i == 0) {
            end = i + 1;
        } else {
            break;
        }
    }
    (1..=end).rev().find_map(|n| s[..n].parse::<f64>().ok()).filter(|v| v.is_finite()).unwrap_or(0.0)
}

/// SWR shown for "infinite" (the 1K-FA sends 9999 for it).
pub const SWR_INF: f64 = 99.99;

/// An SWR field. The newer amps send "inf" from 31.00 up (nearly all power reflected).
fn swr(s: &str) -> f64 {
    if s.trim().to_ascii_lowercase().starts_with("inf") { SWR_INF } else { num(s) }
}

/// The ID field: two digits and a letter: 13K, 15K, 20K, 15T (1.5K-FA Taurus) or 10T
/// (1K-FA Taurus).
fn is_model(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() == 3 && b[0].is_ascii_digit() && b[1].is_ascii_digit() && b[2].is_ascii_uppercase()
}

/// What the dashboards need to know about a model, sent with every status so the
/// web page and the native app scale their meters the same way.
/// Watts per level from SPE's user manuals and spetlc.com; current scales are meter
/// ranges (about 1.3x the full-power draw at 48 V), not limits the amp enforces.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Profile {
    /// Front-panel name, e.g. "SPE EXPERT 1.5K-FA".
    pub name: String,
    /// Output at MAX (H), MID (M) and LOW (L), in watts.
    pub level_watts: LevelWatts,
    pub antennas: u8,
    /// Full scale of the PA current meter, in amps.
    #[serde(serialize_with = "js_num")]
    pub current_scale: f64,
    /// Full scale of the PA voltage meter, in volts.
    #[serde(serialize_with = "js_num")]
    pub voltage_scale: f64,
    /// Heatsink temperature (°C) where the meter turns amber, and red. The amps start
    /// stepping MAX -> MID -> LOW on their own at about 76 °C (2K-FA manual).
    #[serde(serialize_with = "js_num")]
    pub temp_warn: f64,
    #[serde(serialize_with = "js_num")]
    pub temp_hot: f64,
    /// Full scale of the temperature meter, in the amp's unit (see `in_fahrenheit`).
    #[serde(serialize_with = "js_num")]
    pub temp_scale: f64,
    /// False for an ID this build doesn't know: the values are a guess.
    pub known: bool,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LevelWatts {
    #[serde(rename = "L", serialize_with = "js_num")]
    pub low: f64,
    #[serde(rename = "M", serialize_with = "js_num")]
    pub mid: f64,
    #[serde(rename = "H", serialize_with = "js_num")]
    pub high: f64,
}

pub fn profile(id: &str) -> Profile {
    let (name, low, mid, high, antennas, current, known) = match id {
        // 1K-FA: HALF (600 W) and FULL (1 kW); it has no MID. Model ID of our own (it sends none).
        "10K" => ("SPE EXPERT 1K-FA", 600.0, 600.0, 1000.0, 4, 50.0, true),
        "13K" => ("SPE EXPERT 1.3K-FA", 500.0, 900.0, 1300.0, 4, 50.0, true),
        "15K" => ("SPE EXPERT 1.5K-FA", 500.0, 1000.0, 1500.0, 4, 60.0, true),
        "15T" => ("SPE EXPERT 1.5K-FA TAURUS", 500.0, 1000.0, 1500.0, 4, 60.0, true),
        // Two levels: HALF, sent as L, and FULL, sent as M. It never sends H (firmware 08_06_26_A_T).
        "10T" => ("SPE EXPERT 1K-FA TAURUS", 500.0, 1000.0, 1000.0, 4, 50.0, true),
        "20K" => ("SPE EXPERT 2K-FA", 500.0, 1000.0, 2000.0, 6, 80.0, true),
        // Unknown ID: scale from its digits (e.g. "18K" -> 1.8 kW), with 2K-FA-style levels.
        _ => {
            let kw = id.get(..2).and_then(|d| d.parse::<f64>().ok()).unwrap_or(15.0) / 10.0;
            let high = (kw * 1000.0).clamp(500.0, 3000.0);
            return Profile {
                name: format!("SPE EXPERT {id}"),
                level_watts: LevelWatts { low: 500.0, mid: (high * 0.5).max(500.0).round(), high },
                antennas: 6,
                current_scale: (high / 25.0).ceil(),
                voltage_scale: 60.0,
                temp_warn: 60.0,
                temp_hot: 75.0,
                temp_scale: 90.0,
                known: false,
            };
        }
    };
    Profile {
        name: name.into(),
        level_watts: LevelWatts { low, mid, high },
        antennas,
        current_scale: current,
        voltage_scale: 60.0,
        temp_warn: 60.0,
        temp_hot: 75.0,
        temp_scale: 90.0,
        known,
    }
}

impl Profile {
    /// The temperature limits converted for an amp set to show °F (its STATUS then reports °F).
    pub fn in_fahrenheit(mut self) -> Self {
        let f = |c: f64| (c * 9.0 / 5.0 + 32.0).round();
        self.temp_warn = f(self.temp_warn);
        self.temp_hot = f(self.temp_hot);
        self.temp_scale = f(self.temp_scale);
        self
    }
}

/// Readings at or above this are taken as °F when guessing the amp's unit: a working amp runs
/// at most in the mid-50s °C, and 58 °F is a cold room (about 14 °C).
pub const FAHRENHEIT_FROM: f64 = 58.0;

/// The amp's temperature unit ('C' or 'F') guessed from a reading; None while it reads 0
/// (no reading yet). Only a second-series 1K-FA's STATUS says it (`Status::temp_unit`).
pub fn guess_temp_unit(st: &Status) -> Option<char> {
    let t = st.temp_upper.max(st.temp_lower).max(st.temp_combiner);
    (t > 0.0).then_some(if t >= FAHRENHEIT_FROM { 'F' } else { 'C' })
}

/// Numbers as JavaScript prints them: whole values without ".0" (the clients show some as-is).
pub fn js_num<S: serde::Serializer>(v: &f64, s: S) -> Result<S::Ok, S::Error> {
    if v.fract() == 0.0 && v.abs() < 1e15 {
        s.serialize_i64(*v as i64)
    } else {
        s.serialize_f64(*v)
    }
}

/// Decoded STATUS reply. Field names match the JSON the clients read.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Status {
    pub model: String,
    /// Per-model scales and limits, from the ID (see `profile`).
    pub profile: Profile,
    pub operate: bool,
    pub tx: bool,
    pub bank: String,
    #[serde(serialize_with = "js_num")]
    pub input: f64,
    pub band_code: String,
    pub band: String,
    #[serde(serialize_with = "js_num")]
    pub tx_antenna: f64,
    pub atu: String,
    pub atu_text: String,
    pub rx_antenna: String,
    pub level: String,
    pub level_text: String,
    #[serde(serialize_with = "js_num")]
    pub power: f64,
    #[serde(serialize_with = "js_num")]
    pub swr_atu: f64,
    #[serde(serialize_with = "js_num")]
    pub swr_ant: f64,
    #[serde(serialize_with = "js_num")]
    pub voltage: f64,
    #[serde(serialize_with = "js_num")]
    pub current: f64,
    #[serde(serialize_with = "js_num")]
    pub temp_upper: f64,
    #[serde(serialize_with = "js_num")]
    pub temp_lower: f64,
    #[serde(serialize_with = "js_num")]
    pub temp_combiner: f64,
    pub warning: String,
    pub warning_text: String,
    pub alarm: String,
    pub alarm_text: String,
    pub raw: String,
    /// 1K-FA only: its STATUS has a TUNE flag (the newer models need the LCD frames for that).
    #[serde(skip)]
    pub tune: Option<bool>,
    /// Second-series 1K-FA only: the unit its temperature is in ('C' or 'F').
    #[serde(skip)]
    pub temp_unit: Option<char>,
    /// 1K-FA only, in OPERATE: PA gain in dB (it reports this instead of SWR).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub gain: Option<f64>,
}

/// Parse the 67-byte CSV payload (starts with a comma).
pub fn parse_status(text: &str) -> Option<Status> {
    let all: Vec<&str> = text.split(',').map(str::trim).collect();
    // Normally all[0] is '' (leading comma) and the ID is all[1]; locate the ID
    // defensively in case a firmware shifts the layout by a field.
    let at = all.iter().take(4).position(|s| is_model(s))?;
    let f: Vec<&str> = if at == 0 { std::iter::once("").chain(all.iter().copied()).collect() } else { all[at - 1..].to_vec() };
    if f.len() < 20 {
        return None;
    }
    let (id, opby, rxtx) = (f[1], f[2], f[3]);
    if !is_model(id) || !matches!(opby, "S" | "O") || !matches!(rxtx, "R" | "T") {
        return None;
    }
    let tx_ant = f[7];
    let atu: String = tx_ant.chars().nth(1).map(String::from).unwrap_or_default();
    let level = f[9];
    Some(Status {
        model: id.into(),
        profile: profile(id),
        operate: opby == "O",
        tx: rxtx == "T",
        bank: f[4].into(),
        input: num(f[5]),
        band_code: f[6].into(),
        band: band(f[6]).map(String::from).unwrap_or_else(|| f[6].into()),
        tx_antenna: tx_ant.chars().next().map(|c| num(&c.to_string())).unwrap_or(0.0),
        atu_text: match atu.as_str() {
            "t" => "TUNABLE ANT",
            "b" => "ATU BYPASS",
            "a" => "ATU ON",
            _ => "",
        }
        .into(),
        atu,
        rx_antenna: f[8].into(),
        level: level.into(),
        level_text: match level {
            "L" if id == "10T" => "HALF",
            "M" if id == "10T" => "FULL",
            "L" => "LOW",
            "M" => "MID",
            "H" => "HIGH",
            l => l,
        }
        .into(),
        power: num(f[10]),
        swr_atu: swr(f[11]),
        swr_ant: swr(f[12]),
        voltage: num(f[13]),
        current: num(f[14]),
        temp_upper: num(f[15]),
        temp_lower: num(f[16]),
        temp_combiner: num(f[17]),
        warning: f[18].into(),
        warning_text: warning(f[18]),
        alarm: f[19].into(),
        alarm_text: alarm(f[19]),
        raw: text.into(),
        tune: None,
        temp_unit: None,
        gain: None,
    })
}

/// The "PC:031" the amp shows for 3 s after an arrow key in OPERATE when its CAT is set to
/// FLEX-RADIO: the radio's drive limit in %, for the band and power level in use. `p` is the LCD
/// payload. The manuals print it as "[PC=xxx]"; the firmware writes it without brackets.
pub fn lcd_drive_limit(p: &[u8]) -> Option<u8> {
    let text: Vec<u8> = p.iter().map(|b| b.wrapping_add(0x20)).collect();
    text.windows(6).find_map(|w| {
        if &w[..2] != b"PC" || !matches!(w[2], b'=' | b':') {
            return None;
        }
        let n = std::str::from_utf8(&w[3..6]).ok()?.trim().parse::<u8>().ok()?;
        (n <= 100).then_some(n)
    })
}

/// Readable text on an LCD screen: printable runs (byte + 0x20) of 3+ characters, " / "-joined.
pub fn lcd_text(p: &[u8]) -> String {
    let mut runs = Vec::new();
    let mut cur = String::new();
    let mut flush = |cur: &mut String| {
        let t = cur.trim();
        if t.len() >= 3 {
            runs.push(t.to_string());
        }
        cur.clear();
    };
    for &b in p {
        let c = b.wrapping_add(0x20);
        if (0x20..0x7f).contains(&c) && (c.is_ascii_alphanumeric() || b" .:%-+/".contains(&c)) {
            cur.push(c as char);
        } else {
            flush(&mut cur);
        }
    }
    flush(&mut cur);
    runs.join(" / ")
}

#[derive(Debug, PartialEq)]
pub enum Frame {
    Status(Status),
    Ack(u8),
    /// `menu`: a SET menu page is open (the amp ignores OPERATE until DISPLAY closes it).
    /// `raw`: the whole frame (AA AA AA 6A ...), for the menu settings engine (crate::menu).
    Lcd { tune_led: bool, menu: bool, text: String, raw: Vec<u8> },
    /// Why, and the bytes (for the debug log).
    Bad(&'static str, Vec<u8>),
}

/// Streaming frame splitter.
#[derive(Default)]
pub struct Parser {
    buf: Vec<u8>,
}

impl Parser {
    pub fn clear(&mut self) {
        self.buf.clear();
    }

    pub fn push(&mut self, chunk: &[u8], out: &mut Vec<Frame>) {
        self.buf.extend_from_slice(chunk);
        loop {
            let Some(i) = self.find_sync() else {
                // keep the last 2 bytes in case a sync sequence is split across chunks
                let keep = self.buf.len().min(2);
                self.buf.drain(..self.buf.len() - keep);
                return;
            };
            self.buf.drain(..i);
            if self.buf.len() < 4 {
                return;
            }
            match self.buf[3] {
                0x43 => {
                    let need = 4 + 67 + 2;
                    if self.buf.len() < need {
                        return;
                    }
                    let data = &self.buf[4..71];
                    let sum: u32 = data.iter().map(|&b| b as u32).sum();
                    let ok = self.buf[71] == (sum & 0xff) as u8 && self.buf[72] == ((sum >> 8) & 0xff) as u8;
                    if ok {
                        let text: String = data.iter().map(|&b| b as char).collect(); // latin1
                        out.push(match parse_status(&text) {
                            Some(st) => Frame::Status(st),
                            None => Frame::Bad("unparseable status", data.to_vec()),
                        });
                        // Trailer: the guide's example shows "<chk>,CRLF"; consume ',', CR, LF if present.
                        let mut end = need;
                        while end < self.buf.len() && end < need + 3 && matches!(self.buf[end], 0x2c | 0x0d | 0x0a) {
                            end += 1;
                        }
                        self.buf.drain(..end);
                    } else {
                        out.push(Frame::Bad("checksum", self.buf[..need].to_vec()));
                        self.buf.drain(..3); // resync
                    }
                }
                crate::proto1k::STATUS_CNT => {
                    let need = crate::proto1k::STATUS_LEN;
                    if self.buf.len() < need {
                        return;
                    }
                    let data = &self.buf[4..need - 1];
                    let sum = data.iter().fold(0u8, |a, &b| a.wrapping_add(b));
                    if sum == self.buf[need - 1] {
                        out.push(match crate::proto1k::parse_status(data) {
                            Some(st) => Frame::Status(st),
                            None => Frame::Bad("unparseable 1K-FA status", data.to_vec()),
                        });
                        self.buf.drain(..need);
                    } else {
                        out.push(Frame::Bad("checksum", self.buf[..need].to_vec()));
                        self.buf.drain(..3);
                    }
                }
                0x01 => {
                    if self.buf.len() < 6 {
                        return;
                    }
                    if self.buf[4] == self.buf[5] {
                        out.push(Frame::Ack(self.buf[4]));
                    }
                    self.buf.drain(..6);
                }
                0x6a => {
                    if self.buf.len() < LCD_FRAME_LEN {
                        return;
                    }
                    let p = &self.buf[4..LCD_FRAME_LEN];
                    out.push(Frame::Lcd { tune_led: p[4] & 0x40 == 0, menu: p[4] & 0x20 == 0, text: lcd_text(p), raw: self.buf[..LCD_FRAME_LEN].to_vec() });
                    self.buf.drain(..LCD_FRAME_LEN);
                }
                _ => {
                    // Unknown frame: skip the sync and resync on the next AA AA AA.
                    self.buf.drain(..3);
                }
            }
        }
    }

    fn find_sync(&self) -> Option<usize> {
        let b = &self.buf;
        let mut i = 0;
        while i + 2 < b.len() {
            if b[i] == 0xaa && b[i + 1] == 0xaa && b[i + 2] == 0xaa {
                // skip runs longer than 3 (take the last 3 AAs)
                let mut j = i;
                while j + 3 < b.len() && b[j + 3] == 0xaa {
                    j += 1;
                }
                return Some(j);
            }
            i += 1;
        }
        None
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;

    // A real reply recorded 2026-12-03 (STANDBY, RX, 40m, 25 °C).
    pub const RAW: &str = ",13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,";

    pub fn status_frame(text: &str) -> Vec<u8> {
        let mut data = text.as_bytes().to_vec();
        data.resize(67, b' ');
        let sum: u32 = data.iter().map(|&b| b as u32).sum();
        let mut f = vec![0xaa, 0xaa, 0xaa, 0x43];
        f.extend(&data);
        f.extend([(sum & 0xff) as u8, (sum >> 8) as u8, b',', 0x0d, 0x0a]);
        f
    }

    #[test]
    fn parses_recorded_status() {
        let st = parse_status(RAW).unwrap();
        assert_eq!(st.model, "13K");
        assert!(!st.operate && !st.tx);
        assert_eq!((st.band.as_str(), st.input, st.tx_antenna), ("40m", 1.0, 1.0));
        assert_eq!((st.atu.as_str(), st.atu_text.as_str()), ("a", "ATU ON"));
        assert_eq!((st.level_text.as_str(), st.temp_upper), ("LOW", 25.0));
        assert_eq!((st.warning_text.as_str(), st.alarm_text.as_str()), ("", ""));
    }

    #[test]
    fn guesses_the_temperature_unit() {
        let mut st = parse_status(RAW).unwrap();
        assert_eq!(guess_temp_unit(&st), Some('C')); // 25
        st.temp_upper = 57.0;
        assert_eq!(guess_temp_unit(&st), Some('C'));
        st.temp_upper = 0.0;
        st.temp_lower = 58.0;
        assert_eq!(guess_temp_unit(&st), Some('F'));
        st.temp_lower = 0.0;
        assert_eq!(guess_temp_unit(&st), None); // no reading yet
        let p = profile("20K").in_fahrenheit();
        assert_eq!((p.temp_warn, p.temp_hot, p.temp_scale), (140.0, 167.0, 194.0));
    }

    #[test]
    fn parses_tx_values() {
        let st = parse_status(",13K,S,T,A,1,03,1a,0r,L,0005, 1.00, 1.03, 0.0, 0.4, 25,000,000,W,N,").unwrap();
        assert!(st.tx);
        assert_eq!((st.power, st.swr_atu, st.swr_ant, st.current), (5.0, 1.0, 1.03, 0.4));
        assert_eq!(st.warning_text, "TUNING WITH NO POWER");
    }

    #[test]
    fn infinite_swr_is_a_reading() {
        let st = parse_status(",13K,O,T,A,1,03,1a,0r,L,0020, inf ,30.99,48.0, 0.4, 25,000,000,S,N,").unwrap();
        assert_eq!((st.swr_atu, st.swr_ant, st.voltage), (SWR_INF, 30.99, 48.0));
        assert_eq!(st.warning_text, "SWR ANTENNA");
    }

    #[test]
    fn json_matches_node() {
        let v = serde_json::to_value(parse_status(",13K,S,T,A,1,03,1a,0r,L,0005, 1.00, 1.03, 0.0, 0.4, 25,000,000,W,N,").unwrap()).unwrap();
        assert_eq!(v["input"].to_string(), "1");
        assert_eq!(v["power"].to_string(), "5");
        assert_eq!(v["swrAnt"].to_string(), "1.03");
        assert_eq!(v["bandCode"], "03");
        assert_eq!(v["txAntenna"].to_string(), "1");
    }

    #[test]
    fn profiles_follow_the_model_id() {
        let two = parse_status(",20K,O,T,x,1,10,6a,0r,M,0980, 1.20, 1.25, 47.5, 38.0, 41, 39, 36,N,N,").unwrap();
        assert_eq!(two.model, "20K");
        assert_eq!(two.profile.name, "SPE EXPERT 2K-FA");
        assert_eq!((two.profile.level_watts.mid, two.profile.level_watts.high, two.profile.antennas), (1000.0, 2000.0, 6));
        assert_eq!((two.bank.as_str(), two.band.as_str(), two.tx_antenna), ("x", "6m", 6.0));
        assert_eq!((two.temp_upper, two.temp_lower, two.temp_combiner), (41.0, 39.0, 36.0));
        let one5 = parse_status(",15K,S,R,B,2,05,2a,0r,H,0000, 0.00, 0.00, 0.0, 0.0, 28,000,000,N,N,").unwrap();
        assert_eq!((one5.profile.level_watts.low, one5.profile.level_watts.mid, one5.profile.level_watts.high), (500.0, 1000.0, 1500.0));
        // Live 1.3K-FA reply read from SER10 on 2026-12-11 (amp just switched off: no band).
        let one3 = parse_status(",13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 3.7, 0.0, 30,000,000,B,N,").unwrap();
        assert_eq!((one3.warning_text.as_str(), one3.profile.name.as_str()), ("NO VALID BAND", "SPE EXPERT 1.3K-FA"));
        assert_eq!((one3.profile.level_watts.mid, one3.profile.level_watts.high, one3.profile.antennas), (900.0, 1300.0, 4));
        // The 1.5K-FA Taurus reports 15T: it used to be rejected as "not a status".
        let taurus = parse_status(",15T,S,R,A,1,05,1a,0r,H,0000, 0.00, 0.00, 0.0, 0.0, 28,000,000,N,N,").unwrap();
        assert!(taurus.profile.known && taurus.profile.name.contains("TAURUS"));
        // The 1K-FA Taurus, as its firmware sends it in Startup Lab: M is FULL (1 kW).
        let t1 = |lv: &str| parse_status(&format!(",10T,S,R,A,1,03,1a,0r,{lv},0000, 0.00, 0.00, 0.0, 0.0, 23,000,000,N,N,")).unwrap();
        let (half, full) = (t1("L"), t1("M"));
        assert!(full.profile.known);
        assert_eq!((full.profile.name.as_str(), full.level_text.as_str(), full.profile.level_watts.mid), ("SPE EXPERT 1K-FA TAURUS", "FULL", 1000.0));
        assert_eq!((half.level_text.as_str(), half.profile.level_watts.low), ("HALF", 500.0));
        let odd = profile("18K");
        assert!(!odd.known);
        assert_eq!(odd.level_watts.high, 1800.0);
        let v = serde_json::to_value(&two).unwrap();
        assert_eq!(v["profile"]["levelWatts"]["M"].to_string(), "1000");
        assert_eq!(v["profile"]["currentScale"].to_string(), "80");
    }

    #[test]
    fn num_is_like_parse_float() {
        assert_eq!(num("0005"), 5.0);
        assert_eq!(num(" 1.03"), 1.03);
        assert_eq!(num("--.--"), 0.0);
        assert_eq!(num("12abc"), 12.0);
        assert_eq!(num(""), 0.0);
    }

    #[test]
    fn splits_frames_across_chunks() {
        let mut bytes = status_frame(RAW);
        bytes.extend([0xaa, 0xaa, 0xaa, 0x01, 0x09, 0x09]); // TUNE ack
        let mut lcd = vec![0u8; LCD_FRAME_LEN];
        lcd[..4].copy_from_slice(&[0xaa, 0xaa, 0xaa, 0x6a]);
        lcd[8] = 0x20; // TUNE LED on, no menu
        for (i, c) in "Standby".bytes().enumerate() {
            lcd[20 + i] = c - 0x20;
        }
        bytes.extend(&lcd);
        let mut p = Parser::default();
        let mut out = Vec::new();
        for chunk in bytes.chunks(17) {
            p.push(chunk, &mut out);
        }
        assert!(matches!(&out[0], Frame::Status(s) if s.raw == format!("{RAW:<67}")));
        assert_eq!(out[1], Frame::Ack(0x09));
        assert!(matches!(&out[2], Frame::Lcd { tune_led: true, menu: false, text, raw } if text == "Standby" && raw.len() == LCD_FRAME_LEN));
        assert_eq!(out.len(), 3);
    }

    #[test]
    fn parser_takes_1k_fa_status_packets() {
        let mut bytes = crate::proto1k::tests::status_packet(0x02, 0x01, 4, 0, 0, 0, 33, 0, 0, 480, 0);
        bytes.extend([0xaa, 0xaa, 0xaa, 0x01, 0x06, 0x06]); // 1K-FA ACK
        let mut out = Vec::new();
        let mut p = Parser::default();
        for c in bytes.chunks(5) {
            p.push(c, &mut out);
        }
        assert!(matches!(&out[0], Frame::Status(s) if s.model == "10K" && s.operate && s.voltage == 48.0));
        assert_eq!(out[1], Frame::Ack(0x06));
        // A second-series amp (protocol 2.0) is a STATUS too, not a bad frame.
        let mut out = Vec::new();
        p.push(&crate::proto1k::tests::rev2(crate::proto1k::tests::status_packet(0x82, 0x01, 4, 0, 0, 0, 33, 0, 0, 480, 0), 0xa1), &mut out);
        assert!(matches!(&out[..], [Frame::Status(s)] if s.model == "10K" && s.operate && s.alarm == "N"));
        let one = profile("10K");
        assert_eq!((one.level_watts.low, one.level_watts.high), (600.0, 1000.0));
    }

    #[test]
    fn bad_checksum_resyncs() {
        let mut bytes = status_frame(RAW);
        bytes[71] ^= 0xff;
        bytes.extend(status_frame(RAW));
        let mut p = Parser::default();
        let mut out = Vec::new();
        p.push(&bytes, &mut out);
        assert!(matches!(out[0], Frame::Bad("checksum", _)));
        assert!(matches!(out[1], Frame::Status(_)));
    }

    #[test]
    fn lcd_led_off_when_bit_set() {
        let mut lcd = vec![0u8; LCD_FRAME_LEN];
        lcd[..4].copy_from_slice(&[0xaa, 0xaa, 0xaa, 0x6a]);
        lcd[8] = 0x60;
        let mut out = Vec::new();
        Parser::default().push(&lcd, &mut out);
        assert!(matches!(out[0], Frame::Lcd { tune_led: false, menu: false, .. }));
    }

    #[test]
    fn reads_the_flex_drive_limit() {
        // Row 5 as the firmware draws it (seven images from 2018 to 2026 run in the emulator: column
        // 24 on the 2K-FA, 17 on the others, 3 on the 2018 1.3K-FA), put on the real STANDBY screen.
        let with = |t: &str| {
            let mut f = lcd_frame(LCD_STANDBY);
            for (i, c) in t.bytes().enumerate() {
                f[9 + 5 * 40 + i] = c - 0x20;
            }
            lcd_drive_limit(&f[4..])
        };
        assert_eq!(lcd_drive_limit(&lcd_frame(LCD_STANDBY)[4..]), None);
        assert_eq!(with("                 PC:031"), Some(31));
        assert_eq!(with("                        PC:005"), Some(5));
        assert_eq!(with("   PC:100"), Some(100));
        assert_eq!(with("[PC=031]"), Some(31));
        assert_eq!(with("[PC:100]"), Some(100));
        assert_eq!(with("[PC=  0]"), Some(0));
        assert_eq!(with("[PC=101]"), None);
        assert_eq!(with("[PC=---]"), None);
        assert_eq!(lcd_drive_limit(&[]), None);
    }

    /// LCD frames captured from a 1.3K-FA (2026-12-15): the SET > OTHER SETTINGS page and the
    /// normal STANDBY screen (payload after AA AA AA 6A, checksum included).
    const LCD_MENU: &str = "0195fe01d88d8d8d8d8d8d8d8d8d8d8d8d002f342825320033253434292e2733008d8d8d8d8d8d8d8d8d8d8d8d0000000000000000000000000000000000000000000000000000000000000000000000000000000000003bae3d00222e2b00210000000000003b003d0032252d2f342500212e3400333729342328000000003b003d00222e2b00220000000000003b003d00332f1232002d2134322938000000000000000000000000000000000000000000000000003b003d00232f2d22292e25320000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003321362500008d8d8d00332534002d252d2f32390022212e2b00262f3200212e34252e2e21330f213435008d8d8d003b999a3d3b9b9c3d1a33252c25233400000000000000000000003b3325343d1a2328212e27250000040404040404040404040404000000000000000000000000000000000000000000000000000000ac29";
    const LCD_STANDBY: &str = "0195fe01f8b0b1b2b3b3b3b3b4b5b3b6b7b3b8b9bab3b3b3b89f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9fa2bbbcbdbebebebfc0c1c2c3c1c2c4c5c2c2c2c2c600000025383025323400110e132b0d26210000a1c7c8c9c9c9c9cac6c2cbccc2cdcecfcfcfcfd0c2000000334f4c49440033544154450000000000a1d1d2d2d2d2d3d4c2d5d6d2d7d8d9d2d2d2dadbc200000026554c4c59002155544f4d4154494300a1dcbebebebebedddedfbebebebebebe003354414e44425900a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a38d8d8d8e8d8d8d8d8e8d8d8d8e8d8d8d8e8d8d8d8d8d8e8d8d8d8d8d8e8d8d8d8d8d8e8d8d8d8d8d292e008f22212e248f212e348f222e2b8f00232134008f002f3534008f00333732008f0034252d300011008f0014104d8f0011008f0021008f2b252e37248f002c2f37008f0d0d0e0d0d8f001213aa23000000000000000000000000000000000000000000000000000000000000000000000000000000003a92";

    fn lcd_frame(hex: &str) -> Vec<u8> {
        let mut f = vec![0xaa, 0xaa, 0xaa, 0x6a];
        f.extend((0..hex.len()).step_by(2).map(|i| u8::from_str_radix(&hex[i..i + 2], 16).unwrap()));
        assert_eq!(f.len(), LCD_FRAME_LEN);
        f
    }

    #[test]
    fn lcd_shows_an_open_menu() {
        let mut p = Parser::default();
        let mut out = Vec::new();
        p.push(&lcd_frame(LCD_MENU), &mut out);
        p.push(&lcd_frame(LCD_STANDBY), &mut out);
        match &out[0] {
            Frame::Lcd { tune_led, menu, text, .. } => {
                assert!(!tune_led && *menu);
                assert!(text.starts_with("OTHER SETTINGS"), "{text}");
            }
            f => panic!("{f:?}"),
        }
        match &out[1] {
            Frame::Lcd { tune_led, menu, text, .. } => {
                assert!(!tune_led && !menu);
                assert!(text.contains("EXPERT 1.3K-FA") && text.contains("Standby"), "{text}");
            }
            f => panic!("{f:?}"),
        }
    }
}
