//! Connection to the dashboard server: a WebSocket for status pushes and key presses, plain
//! HTTP for the serial-port list and switching. Audio cues are decided here, not in the UI,
//! so they keep playing while the window is minimised or covered.

use crate::sound::Cue;
use serde_json::{json, Value};
use std::net::{TcpStream, ToSocketAddrs};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tungstenite::Message;

/// Settings the network thread needs, changed from the UI.
pub struct Settings {
    pub sound: AtomicBool,
    swr_thr: AtomicU32,
}
impl Settings {
    pub fn new(sound: bool, thr: f32) -> Self {
        Self { sound: AtomicBool::new(sound), swr_thr: AtomicU32::new(thr.to_bits()) }
    }
    pub fn set_thr(&self, v: f32) {
        self.swr_thr.store(v.to_bits(), Ordering::Relaxed);
    }
    fn thr(&self) -> f32 {
        f32::from_bits(self.swr_thr.load(Ordering::Relaxed))
    }
}

#[derive(Default)]
pub struct Shared {
    /// Latest {type:'status', ...} message.
    pub msg: Option<Value>,
    pub ws_up: bool,
    pub ever_up: bool,
    pub flash: Option<(String, Instant)>,
    pub last_change: Option<chrono::DateTime<chrono::Local>>,
    /// (path, label)
    pub ports: Vec<(String, String)>,
    pub ports_at: Option<Instant>,
    /// Where a TUNE pressed in this window is.
    pub tune: TuneView,
    /// How the last tune ended: (text, ok, when).
    pub tune_result: Option<(String, bool, Instant)>,
    /// Missed amp replies over the last minute, from the server's counters.
    pub link: Link,
}

/// True when two status messages differ only in the counters (stats, lastSeen).
fn same_but_counters(a: &Value, b: &Value) -> bool {
    let strip = |v: &Value| {
        let mut v = v.clone();
        if let Some(o) = v.as_object_mut() {
            o.remove("stats");
            o.remove("lastSeen");
        }
        v
    };
    strip(a) == strip(b)
}

/// Link quality between the server and the amp: the share of requests the amp didn't answer,
/// from the server's cumulative counters (stats.frames / stats.missed) over about a minute.
#[derive(Default)]
pub struct Link {
    /// (when, frames, missed)
    samples: std::collections::VecDeque<(Instant, u64, u64)>,
}

impl Link {
    const WINDOW: Duration = Duration::from_secs(60);

    pub fn add(&mut self, stats: &Value, now: Instant) {
        let (Some(f), Some(m)) = (stats["frames"].as_u64(), stats["missed"].as_u64()) else { return };
        // Counters went down: the server restarted.
        if self.samples.back().is_some_and(|&(_, pf, pm)| f < pf || m < pm) {
            self.samples.clear();
        }
        self.samples.push_back((now, f, m));
        // Keep the newest sample that is at least a minute old as the baseline.
        while self.samples.len() > 2 && now.duration_since(self.samples[1].0) >= Self::WINDOW {
            self.samples.pop_front();
        }
    }

    pub fn clear(&mut self) {
        self.samples.clear();
    }

    /// (percent of requests missed, replies received, seconds covered); None until there is data.
    pub fn rate(&self) -> Option<(f64, u64, u64)> {
        let (&(t0, f0, m0), &(t1, f1, m1)) = (self.samples.front()?, self.samples.back()?);
        let (df, dm) = (f1 - f0, m1 - m0);
        if df + dm == 0 {
            return None;
        }
        Some((dm as f64 * 100.0 / (df + dm) as f64, df, t1.duration_since(t0).as_secs()))
    }

    /// Hover text for the connection pill.
    pub fn describe(&self, msg: &Value) -> String {
        let st = &msg["stats"];
        let mut out = match self.rate() {
            Some((pct, got, secs)) => format!(
                "Amp link: {pct:.0}% of requests unanswered over the last {secs} s ({got} replies)\n(Some loss is normal while KTerm shares the port: missed replies are retried.)"
            ),
            None => "Amp link: measuring…".to_string(),
        };
        if let (Some(f), Some(m)) = (st["frames"].as_u64(), st["missed"].as_u64()) {
            out += &format!("\nSince the server started: {f} replies, {m} missed");
            if let Some(b) = st["badFrames"].as_u64().filter(|&b| b > 0) {
                out += &format!(", {b} garbled");
            }
            if let Some(n) = st["noAck"].as_u64() {
                out += &format!(", {n} keys without ACK");
            }
            if let Some(w) = st["writeFails"].as_u64() {
                out += &format!(", {w} writes failed");
            }
        }
        out += if msg["tuneLed"].is_null() { "\nTUNE LED: not watched now" } else { "\nTUNE LED: watched" };
        out
    }
}

pub struct Net {
    pub shared: Arc<Mutex<Shared>>,
    server: Arc<Mutex<String>>,
    cmd_tx: Sender<String>,
}

impl Net {
    pub fn start(server: String, settings: Arc<Settings>, snd: Sender<Cue>, ctx: eframe::egui::Context) -> Self {
        let shared = Arc::new(Mutex::new(Shared::default()));
        let server = Arc::new(Mutex::new(server));
        let (cmd_tx, cmd_rx) = channel();
        {
            let (shared, server) = (shared.clone(), server.clone());
            std::thread::spawn(move || ws_loop(shared, server, cmd_rx, settings, snd, ctx));
        }
        Self { shared, server, cmd_tx }
    }

    pub fn server(&self) -> String {
        self.server.lock().unwrap().clone()
    }
    /// Switches to another server; the connection thread reconnects.
    pub fn set_server(&self, s: String) {
        *self.server.lock().unwrap() = s;
    }

    pub fn send(&self, cmd: &str) {
        let _ = self.cmd_tx.send(cmd.to_string());
    }

    pub fn refresh_ports(&self, ctx: &eframe::egui::Context) {
        let (shared, base, ctx) = (self.shared.clone(), self.server(), ctx.clone());
        shared.lock().unwrap().ports_at = Some(Instant::now());
        std::thread::spawn(move || {
            let r = ureq::get(&format!("{base}/api/ports")).timeout(Duration::from_secs(3)).call();
            if let Ok(v) = r.and_then(|r| r.into_json::<Value>().map_err(Into::into)) {
                let ports = v["ports"]
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(|p| {
                                let path = p["path"].as_str()?.to_string();
                                let label = p["label"].as_str().filter(|l| !l.is_empty()).unwrap_or(&path).to_string();
                                Some((path, label))
                            })
                            .collect()
                    })
                    .unwrap_or_default();
                shared.lock().unwrap().ports = ports;
                ctx.request_repaint();
            }
        });
    }

    pub fn switch_port(&self, path: String, ctx: &eframe::egui::Context) {
        let (shared, base, ctx) = (self.shared.clone(), self.server(), ctx.clone());
        std::thread::spawn(move || {
            let r = ureq::post(&format!("{base}/api/port"))
                .timeout(Duration::from_secs(5))
                .send_json(json!({ "path": path }));
            let v: Value = match r {
                Ok(r) => r.into_json().unwrap_or_default(),
                Err(ureq::Error::Status(_, r)) => r.into_json().unwrap_or_default(),
                Err(e) => json!({ "ok": false, "error": e.to_string() }),
            };
            if v["ok"] != true {
                let err = v["error"].as_str().unwrap_or("port switch failed").to_string();
                shared.lock().unwrap().flash = Some((err, Instant::now()));
            }
            ctx.request_repaint();
        });
    }

    /// Temperature unit setting on the server: "auto", "C" or "F".
    pub fn set_temp_unit(&self, unit: &str, ctx: &eframe::egui::Context) {
        let (shared, base, ctx, unit) = (self.shared.clone(), self.server(), ctx.clone(), unit.to_string());
        std::thread::spawn(move || {
            let r = ureq::post(&format!("{base}/api/temp-unit"))
                .timeout(Duration::from_secs(5))
                .send_json(json!({ "unit": unit }));
            let v: Value = match r {
                Ok(r) => r.into_json().unwrap_or_default(),
                Err(ureq::Error::Status(_, r)) => r.into_json().unwrap_or_default(),
                Err(e) => json!({ "ok": false, "error": e.to_string() }),
            };
            if v["ok"] != true {
                let err = v["error"].as_str().unwrap_or("temperature unit not saved").to_string();
                shared.lock().unwrap().flash = Some((err, Instant::now()));
            }
            ctx.request_repaint();
        });
    }
}

/// "http://host:port" -> host:port for the TCP connection.
fn host_port(base: &str) -> String {
    let s = base.split("://").nth(1).unwrap_or(base);
    s.split('/').next().unwrap_or(s).to_string()
}

fn connect(base: &str) -> Option<tungstenite::WebSocket<TcpStream>> {
    let hp = host_port(base);
    let addrs = hp.to_socket_addrs().ok()?;
    // Try every address with a short timeout: a name that resolves to an unreachable IPv6
    // address first would otherwise stall for ~20 s.
    for a in addrs {
        if let Ok(s) = TcpStream::connect_timeout(&a, Duration::from_secs(2)) {
            let _ = s.set_nodelay(true);
            let url = format!("ws://{hp}/ws");
            if let Ok((ws, _)) = tungstenite::client::client(url.as_str(), s) {
                return Some(ws);
            }
        }
    }
    None
}

fn ws_loop(
    shared: Arc<Mutex<Shared>>,
    server: Arc<Mutex<String>>,
    cmd_rx: Receiver<String>,
    settings: Arc<Settings>,
    snd: Sender<Cue>,
    ctx: eframe::egui::Context,
) {
    let mut retry = 0u32;
    loop {
        let base = server.lock().unwrap().clone();
        let mut cues = Cues::default();
        let mut tune = Tune::default();
        if let Some(mut ws) = connect(&base) {
            retry = 0;
            let _ = ws.get_mut().set_read_timeout(Some(Duration::from_millis(100)));
            {
                let mut sh = shared.lock().unwrap();
                sh.ws_up = true;
                sh.link.clear();
                sh.ever_up = true;
            }
            ctx.request_repaint();
            loop {
                if *server.lock().unwrap() != base {
                    break; // server address changed: reconnect
                }
                while let Ok(c) = cmd_rx.try_recv() {
                    if c == "operate" {
                        cues.user_operate = Some(Instant::now());
                    }
                    if c == "tune" {
                        tune.on_key();
                        cues.user_operate = Some(Instant::now());
                        tune.publish(None, &mut shared.lock().unwrap(), &settings, &snd);
                        ctx.request_repaint();
                    }
                    let _ = ws.send(Message::Text(json!({ "cmd": c }).to_string()));
                }
                match ws.read() {
                    Ok(Message::Text(t)) => {
                        let Ok(v) = serde_json::from_str::<Value>(&t) else { continue };
                        if v["type"] == "status" {
                            // The amp drops to STANDBY for a tune: not an alert.
                            if tune.active() {
                                cues.user_operate = Some(Instant::now());
                            }
                            cues.on_status(&v, &settings, &snd);
                            let ev = tune.on_status(&v, settings.thr());
                            let mut sh = shared.lock().unwrap();
                            tune.publish(ev, &mut sh, &settings, &snd);
                            sh.link.add(&v["stats"], Instant::now());
                            // The server also resends every few seconds (fresh counters):
                            // "last change" is when anything but the counters changed.
                            if sh.msg.as_ref().is_none_or(|m| !same_but_counters(m, &v)) {
                                sh.last_change = Some(chrono::Local::now());
                            }
                            sh.msg = Some(v);
                        } else if v["type"] == "cmd" && v["ok"] == false {
                            let err = v["error"].as_str().unwrap_or("command failed").to_string();
                            shared.lock().unwrap().flash = Some((err, Instant::now()));
                        }
                        ctx.request_repaint();
                    }
                    Ok(_) => {}
                    Err(tungstenite::Error::Io(e))
                        if matches!(e.kind(), std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut) => {}
                    Err(_) => break,
                }
                cues.tick(&settings, &snd);
                if let Some(r) = tune.tick() {
                    tune.publish(Some(r), &mut shared.lock().unwrap(), &settings, &snd);
                    ctx.request_repaint();
                }
            }
        }
        // Drop key presses made while disconnected: they're toggles, and a late one is a surprise.
        while cmd_rx.try_recv().is_ok() {}
        {
            let mut sh = shared.lock().unwrap();
            sh.ws_up = false;
            sh.tune = TuneView::Idle;
        }
        ctx.request_repaint();
        let wait = Duration::from_millis((500u64 << retry.min(4)).min(5000));
        retry += 1;
        let t0 = Instant::now();
        while t0.elapsed() < wait && *server.lock().unwrap() == base {
            std::thread::sleep(Duration::from_millis(100));
        }
    }
}

pub fn vstr(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => String::new(),
        other => other.to_string(),
    }
}
pub fn vnum(v: &Value) -> f32 {
    v.as_f64().unwrap_or(0.0) as f32
}

pub const ANT_SWR_LIMIT: f32 = 5.0;

/// Same rules as the web page (app.js).
#[derive(Default)]
struct Cues {
    prev_live: Option<bool>,
    port_opened_at: Option<Instant>,
    prev_band: Option<String>,
    swr_high: bool,
    last_warn: Option<Instant>,
    prev_operate: Option<bool>,
    /// When this client last pressed the OPERATE/STANDBY key.
    pub user_operate: Option<Instant>,
}

impl Cues {
    fn on_status(&mut self, m: &Value, set: &Settings, snd: &Sender<Cue>) {
        let st = &m["status"];
        let live = m["online"] == true && st.is_object();
        let play = |c| {
            if set.sound.load(Ordering::Relaxed) {
                let _ = snd.send(c);
            }
        };
        // Power on/off: the amp starting or stopping to answer while the port stays open.
        // Not on connect, port switches or reopen (first 5 s after the port opens).
        if m["portOpen"] != true {
            self.prev_live = None;
            self.port_opened_at = None;
        } else {
            let opened = *self.port_opened_at.get_or_insert_with(Instant::now);
            let settled = opened.elapsed() > Duration::from_secs(5);
            if let Some(prev) = self.prev_live {
                if settled && prev != live {
                    play(if live { Cue::PowerOn } else { Cue::PowerOff });
                }
            }
            self.prev_live = Some(live);
        }
        // Band change click.
        if !live {
            self.prev_band = None;
        } else {
            let b = vstr(&st["bandCode"]);
            if self.prev_band.as_ref().is_some_and(|p| *p != b) {
                play(Cue::Click);
            }
            self.prev_band = Some(b);
        }
        // OPERATE -> STANDBY while the amp stays on, unless this client just pressed the key.
        if !live {
            self.prev_operate = None;
        } else {
            let op = st["operate"] == true;
            let mine = self.user_operate.is_some_and(|t| t.elapsed() < Duration::from_secs(5));
            if self.prev_operate == Some(true) && !op && !mine {
                play(Cue::Standby);
            }
            self.prev_operate = Some(op);
        }
        // High SWR while transmitting: ATU SWR at the chosen threshold, antenna SWR at 5.0,
        // or the amp's own SWR warning/alarm.
        let tx = st["tx"] == true;
        let high = live
            && ((tx && (vnum(&st["swrAtu"]) >= set.thr() || vnum(&st["swrAnt"]) >= ANT_SWR_LIMIT))
                || st["warning"] == "S"
                || st["alarm"] == "S");
        if high && !self.swr_high {
            play(Cue::Warn);
            self.last_warn = Some(Instant::now());
        }
        self.swr_high = high;
    }

    /// Repeats the SWR warning every second while it lasts.
    fn tick(&mut self, set: &Settings, snd: &Sender<Cue>) {
        if self.swr_high && self.last_warn.is_none_or(|t| t.elapsed() >= Duration::from_secs(1)) {
            if set.sound.load(Ordering::Relaxed) {
                let _ = snd.send(Cue::Warn);
            }
            self.last_warn = Some(Instant::now());
        }
    }
}

/// What the window shows for a tune.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum TuneView {
    #[default]
    Idle,
    /// TUNE pressed / LED on, waiting for the radio's carrier.
    Armed,
    /// Carrier on while the LED is on: the ATU is searching.
    Tuning { since: Instant },
}

/// A tune event for the banner: text, ok (green + done sound) or not (amber + warning beep),
/// whether the tune is over, and whether to stay silent (just a note).
#[derive(Debug, PartialEq)]
struct TuneEv {
    text: String,
    ok: bool,
    end: bool,
    quiet: bool,
}
fn ev(text: impl Into<String>, ok: bool, end: bool) -> Option<TuneEv> {
    Some(TuneEv { text: text.into(), ok, end, quiet: false })
}
fn note(text: impl Into<String>) -> Option<TuneEv> {
    Some(TuneEv { text: text.into(), ok: false, end: true, quiet: true })
}

/// A search still running after this long gets one warning (the tune isn't abandoned).
const TUNE_LONG: Duration = Duration::from_secs(20);
/// ARMED shown after a key press until the LED confirms it.
const LED_CONFIRM: Duration = Duration::from_millis(2500);
/// Without the LED (older server): how long ARMED is shown with no transmission.
const ARM_WAIT: Duration = Duration::from_secs(30);

/// Follows the amp's tune (measured on this amp 2026-12-03). The STATUS reply has no tune
/// flag; the server adds `tuneLed`, the front-panel TUNE LED read from the LCD frames:
///   LED on + RX  = armed (TUNE pressed, waiting for a carrier)
///   LED on + TX  = tuning (the ATU searches; ATU SWR changes live)
///   LED off + TX = tune finished while the carrier is still on: stop transmitting
///   LED off + RX before any TX = cancelled (TUNE pressed again — it's a toggle — or timed out)
/// `tuneLed` is null while the server isn't reading LCD frames; a server without the field at
/// all gets the older guess: ARMED from the key press, done when TX returns to RX.
#[derive(Default)]
struct Tune {
    /// Key pressed in this window, not yet confirmed by the LED (or, without LED, the whole tune).
    pressed: Option<Instant>,
    /// LED mode: the LED is on.
    led: bool,
    /// The server sends tuneLed.
    led_mode: bool,
    tx_seen: bool,
    rf: bool,
    no_power: bool,
    tuning_at: Option<Instant>,
    swr: (f32, f32),
    long_warned: bool,
    /// When TUNE was pressed in this window while the LED was on (a cancel).
    cancel_at: Option<Instant>,
}

impl Tune {
    fn on_key(&mut self) {
        // A press while the LED is on cancels the tune (the LED going off reports that).
        // Without LED: keep following a tune that is running.
        if self.led {
            self.cancel_at = Some(Instant::now());
        } else if !(self.pressed.is_some() && self.tx_seen) {
            *self = Tune { pressed: Some(Instant::now()), led_mode: self.led_mode, ..Default::default() };
        }
    }

    fn active(&self) -> bool {
        self.led || self.pressed.is_some()
    }

    fn view(&self) -> TuneView {
        match self.tuning_at {
            Some(t) if self.active() => TuneView::Tuning { since: t },
            _ if self.active() => TuneView::Armed,
            _ => TuneView::Idle,
        }
    }

    fn on_status(&mut self, m: &Value, thr: f32) -> Option<TuneEv> {
        let st = &m["status"];
        if !(m["online"] == true && st.is_object()) {
            let was = self.active();
            *self = Tune { led_mode: self.led_mode, ..Default::default() };
            return if was { ev("TUNE STOPPED: AMP NOT RESPONDING", false, true) } else { None };
        }
        let tx = st["tx"] == true;
        let w = vnum(&st["power"]);
        let track = |t: &mut Tune| {
            if tx {
                t.tx_seen = true;
                if st["warning"] == "W" {
                    t.no_power = true;
                }
                if w > 0.0 {
                    t.rf = true;
                    t.tuning_at.get_or_insert_with(Instant::now);
                    t.swr = (vnum(&st["swrAtu"]), vnum(&st["swrAnt"]));
                }
            }
        };
        self.led_mode = m.get("tuneLed").is_some();
        if !self.led_mode {
            // Older server: no LED. Done when TX returns to RX.
            self.pressed?;
            track(self);
            if tx || !self.tx_seen {
                return None;
            }
            let r = self.result(thr, false);
            *self = Tune::default();
            return r;
        }
        match m["tuneLed"].as_bool() {
            Some(true) => {
                if !self.led {
                    // A new tune (from this window, another one, or the front panel).
                    *self = Tune { led: true, led_mode: true, ..Default::default() };
                }
                track(self);
                None
            }
            Some(false) if self.led => {
                track(self);
                let r = if self.tx_seen {
                    self.result(thr, tx)
                } else if self.cancel_at.is_some_and(|t| t.elapsed() < Duration::from_secs(2)) {
                    note("TUNE CANCELLED")
                } else {
                    // The amp drops the armed state ~3 s after arming without a carrier.
                    ev("TUNE TIMED OUT: NO SIGNAL RECEIVED", false, true)
                };
                *self = Tune { led_mode: true, ..Default::default() };
                r
            }
            _ => None,
        }
    }

    /// How a tune that saw TX ended; `tx_now` = carrier still on when the LED went off.
    fn result(&self, thr: f32, tx_now: bool) -> Option<TuneEv> {
        let (atu, ant) = self.swr;
        if !self.rf || self.no_power {
            return ev("TUNE FAILED: NO POWER FROM THE RADIO", false, true);
        }
        let stop = if tx_now { " \u{b7} STOP TRANSMITTING" } else { "" };
        if atu >= thr {
            ev(format!("TUNE ENDED \u{b7} SWR ATU {atu:.2} TOO HIGH{stop}"), false, true)
        } else {
            ev(format!("TUNE DONE{stop} \u{b7} SWR ATU {atu:.2} \u{b7} ANT {ant:.2}"), true, true)
        }
    }

    fn tick(&mut self) -> Option<TuneEv> {
        if let Some(p) = self.pressed {
            if self.led_mode && !self.led && !self.tx_seen && p.elapsed() > LED_CONFIRM {
                *self = Tune { led_mode: true, ..Default::default() };
                return note("TUNE DIDN'T ARM (IT ARMS ONLY WITH NO SIGNAL PRESENT)");
            }
            if !self.led_mode && !self.tx_seen && p.elapsed() > ARM_WAIT {
                *self = Tune::default();
                return note(format!("NO TRANSMISSION {} S AFTER TUNE", ARM_WAIT.as_secs()));
            }
        }
        if let Some(t) = self.tuning_at {
            if self.active() && !self.long_warned && t.elapsed() > TUNE_LONG {
                self.long_warned = true;
                return ev(format!("STILL TUNING AFTER {} S \u{b7} SWR ATU {:.2}", TUNE_LONG.as_secs(), self.swr.0), false, false);
            }
        }
        None
    }

    fn publish(&self, e: Option<TuneEv>, sh: &mut Shared, set: &Settings, snd: &Sender<Cue>) {
        sh.tune = self.view();
        if let Some(e) = e {
            if !e.quiet && set.sound.load(Ordering::Relaxed) {
                let _ = snd.send(if e.ok { Cue::TuneDone } else { Cue::Warn });
            }
            sh.tune_result = Some((e.text, e.ok, Instant::now()));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn link_rate_over_last_minute() {
        let t = Instant::now();
        let s = |f: u64, m: u64| json!({ "frames": f, "missed": m });
        let mut l = Link::default();
        l.add(&s(1000, 900), t);
        assert!(l.rate().is_none());
        l.add(&s(1030, 910), t + Duration::from_secs(30));
        let (pct, got, secs) = l.rate().unwrap();
        assert_eq!((pct.round(), got, secs), (25.0, 30, 30));
        // Past a minute the oldest sample drops out (the newest one at least 60 s old stays).
        l.add(&s(1090, 910), t + Duration::from_secs(95));
        let (pct, got, secs) = l.rate().unwrap();
        assert_eq!((pct.round(), got, secs), (0.0, 60, 65));
        // Server restarted: counters went down, start over.
        l.add(&s(5, 1), t + Duration::from_secs(96));
        assert!(l.rate().is_none());
        assert!(l.describe(&json!({ "stats": s(5, 1), "tuneLed": null })).contains("measuring"));
    }

    fn st(tx: bool, w: f32, atu: f32, ant: f32, warn: &str) -> Value {
        json!({ "online": true, "status": {
            "tx": tx, "power": w, "swrAtu": atu, "swrAnt": ant, "warning": warn, "operate": false } })
    }
    fn led(tx: bool, w: f32, atu: f32, l: Option<bool>) -> Value {
        let mut v = st(tx, w, atu, 1.03, "N");
        v["tuneLed"] = json!(l);
        v
    }

    // The tune captured on 2026-12-03 (LED on at 22.4 s, carrier 24.2 s, LED off 25.8 s in TX).
    #[test]
    fn led_tune_done_while_transmitting() {
        let mut t = Tune::default();
        t.on_key();
        assert_eq!(t.on_status(&led(false, 0.0, 0.0, None), 2.0), None);
        assert_eq!(t.view(), TuneView::Armed); // before the first LCD frame
        assert_eq!(t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0), None);
        assert_eq!(t.view(), TuneView::Armed);
        assert_eq!(t.on_status(&led(true, 0.0, 0.0, Some(true)), 2.0), None);
        assert_eq!(t.on_status(&led(true, 5.0, 1.4, Some(true)), 2.0), None);
        assert!(matches!(t.view(), TuneView::Tuning { .. }));
        let e = t.on_status(&led(true, 5.0, 1.05, Some(false)), 2.0).unwrap();
        assert!(e.ok && e.text.contains("STOP TRANSMITTING") && e.text.contains("1.05"), "{e:?}");
        assert_eq!(t.view(), TuneView::Idle);
        // carrier still on afterwards: nothing more
        assert_eq!(t.on_status(&led(true, 5.0, 1.05, None), 2.0), None);
    }

    // Captured: TUNE pressed twice 1.3 s apart — LED on, then off, no TX.
    #[test]
    fn led_cancelled_by_second_press() {
        let mut t = Tune::default();
        t.on_key();
        t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0);
        t.on_key(); // the cancelling press doesn't restart anything
        let e = t.on_status(&led(false, 0.0, 0.0, Some(false)), 2.0).unwrap();
        assert!(e.quiet && e.text.contains("CANCELLED"), "{e:?}");
    }

    // Captured: LED on 11:42:07.9, off by itself 11:42:11.0, no key, no TX.
    #[test]
    fn led_armed_timeout_is_no_signal() {
        let mut t = Tune::default();
        t.on_key();
        t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0);
        let e = t.on_status(&led(false, 0.0, 0.0, Some(false)), 2.0).unwrap();
        assert!(!e.quiet && !e.ok && e.text.contains("NO SIGNAL"), "{e:?}");
    }

    #[test]
    fn led_front_panel_tune_is_followed() {
        let mut t = Tune::default();
        t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0);
        assert_eq!(t.view(), TuneView::Armed);
    }

    #[test]
    fn led_no_power() {
        let mut t = Tune::default();
        t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0);
        t.on_status(&led(true, 0.0, 0.0, Some(true)), 2.0);
        let e = t.on_status(&led(true, 0.0, 0.0, Some(false)), 2.0).unwrap();
        assert!(!e.ok && e.text.contains("NO POWER"), "{e:?}");
    }

    #[test]
    fn led_high_swr() {
        let mut t = Tune::default();
        t.on_status(&led(true, 20.0, 2.8, Some(true)), 2.0);
        let e = t.on_status(&led(true, 20.0, 2.8, Some(false)), 2.0).unwrap();
        assert!(!e.ok && e.text.contains("TOO HIGH"), "{e:?}");
    }

    #[test]
    fn led_never_arms() {
        let mut t = Tune::default();
        t.on_key();
        t.on_status(&led(false, 0.0, 0.0, Some(false)), 2.0);
        t.pressed = Some(Instant::now() - LED_CONFIRM - Duration::from_millis(100));
        let e = t.tick().unwrap();
        assert!(e.quiet && e.text.contains("DIDN'T ARM"), "{e:?}");
    }

    // Older server (no tuneLed field).
    #[test]
    fn legacy_tune_done_on_rx() {
        let mut t = Tune::default();
        t.on_key();
        assert_eq!(t.view(), TuneView::Armed);
        t.on_status(&st(true, 0.0, 0.0, 0.0, "N"), 2.0);
        t.on_status(&st(true, 5.0, 1.0, 1.03, "N"), 2.0);
        let e = t.on_status(&st(false, 0.0, 0.0, 0.0, "N"), 2.0).unwrap();
        assert!(e.ok && e.text.contains("ATU 1.00") && !e.text.contains("STOP"), "{e:?}");
    }

    #[test]
    fn legacy_no_signal() {
        let mut t = Tune::default();
        t.on_key();
        t.on_status(&st(true, 0.0, 1.0, 0.0, "W"), 2.0);
        let e = t.on_status(&st(false, 0.0, 0.0, 0.0, "W"), 2.0).unwrap();
        assert!(!e.ok && e.text.contains("NO POWER"), "{e:?}");
    }
}
