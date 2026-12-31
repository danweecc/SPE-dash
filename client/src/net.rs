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
    /// When a key was last pressed here (its click already played; skip the band-change click).
    last_press: Mutex<Option<Instant>>,
}
impl Settings {
    pub fn new(sound: bool, thr: f32) -> Self {
        Self { sound: AtomicBool::new(sound), swr_thr: AtomicU32::new(thr.to_bits()), last_press: Mutex::new(None) }
    }
    fn pressed_recently(&self) -> bool {
        self.last_press.lock().unwrap().is_some_and(|t| t.elapsed() < Duration::from_secs(2))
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
    /// The flash message whose warning sound was already played (see Presser::refused).
    pub flash_cued: Option<Instant>,
    /// How many keys have failed, and why the last one did (told to the Stream Deck).
    pub key_fail: (u64, String),
    pub last_change: Option<chrono::DateTime<chrono::Local>>,
    /// (path, label)
    pub ports: Vec<(String, String)>,
    /// Why a USB ID may be missing from the ports, shown under them.
    pub ports_note: Option<String>,
    pub ports_at: Option<Instant>,
    /// Where a TUNE pressed in this window is.
    pub tune: TuneView,
    /// How the last tune ended: (text, ok, when).
    pub tune_result: Option<(String, bool, Instant)>,
    /// Missed amp replies over the last minute, from the server's counters.
    pub link: Link,
    /// Amp settings (menu engine): the running job's action, its progress (what, done, total),
    /// and the last reply (action, JSON).
    pub settings_busy: Option<String>,
    pub settings_progress: Option<(String, usize, usize)>,
    pub settings_reply: Option<(String, Value)>,
    /// Fine-tuning replies not shown yet: (action, JSON). Its progress is "fineTune" in `msg`.
    pub fine_replies: Vec<(String, Value)>,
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

/// Where the amp's status comes from.
#[derive(Clone, PartialEq, Debug)]
pub enum Target {
    /// A dashboard server ("http://host:port").
    Server(String),
    /// Local mode: this app opens the amp's serial port itself (no server).
    Local,
}

/// Requests from the UI to the connection thread.
enum Req {
    Cmd(String),
    /// Local mode only (a server is asked over HTTP).
    Port(String),
    ReleasePort(bool),
    TempUnit(String),
    /// Amp settings job (see spe_core::menu::jobs).
    Settings(Value),
    /// Fine-tuning (see spe_core amp/finetune.rs).
    FineTune(Value),
}

/// Presses keys from other threads, like Net::send.
pub struct Presser {
    req_tx: Sender<Req>,
    settings: Arc<Settings>,
    snd: Sender<Cue>,
}

impl Presser {
    /// Sends a key or command to the amp, with a click so the press is heard.
    pub fn press(&self, cmd: &str) {
        if self.settings.sound.load(Ordering::Relaxed) {
            let _ = self.snd.send(Cue::Click);
        }
        *self.settings.last_press.lock().unwrap() = Some(Instant::now());
        let _ = self.req_tx.send(Req::Cmd(cmd.to_string()));
    }

    /// A key that can't be pressed now: says why. The sound is played here, not when the message is
    /// drawn, so it is heard with the window minimised too.
    pub fn refused(&self, sh: &mut Shared, why: String) {
        let now = Instant::now();
        sh.flash = Some((why, now));
        sh.flash_cued = Some(now);
        if self.settings.sound.load(Ordering::Relaxed) {
            let _ = self.snd.send(Cue::Warn);
        }
    }
}

pub struct Net {
    pub shared: Arc<Mutex<Shared>>,
    target: Arc<Mutex<Target>>,
    req_tx: Sender<Req>,
    settings: Arc<Settings>,
    snd: Sender<Cue>,
}

impl Net {
    pub fn start(target: Target, settings: Arc<Settings>, snd: Sender<Cue>, ctx: eframe::egui::Context) -> Self {
        let shared = Arc::new(Mutex::new(Shared::default()));
        let target = Arc::new(Mutex::new(target));
        let (req_tx, req_rx) = channel();
        {
            let c = Conn { shared: shared.clone(), target: target.clone(), req_rx, settings: settings.clone(), snd: snd.clone(), ctx };
            std::thread::spawn(move || conn_loop(c));
        }
        Self { shared, target, req_tx, settings, snd }
    }

    pub fn target(&self) -> Target {
        self.target.lock().unwrap().clone()
    }
    /// Switches to another server, or to local mode; the connection thread reconnects.
    pub fn set_target(&self, t: Target) {
        *self.target.lock().unwrap() = t;
    }

    /// Plays a cue if sound is switched on.
    pub fn cue(&self, c: Cue) {
        if self.settings.sound.load(Ordering::Relaxed) {
            let _ = self.snd.send(c);
        }
    }

    /// Sends a key or command to the amp, with a click so the press is heard.
    pub fn send(&self, cmd: &str) {
        self.presser().press(cmd);
    }

    pub fn presser(&self) -> Presser {
        Presser { req_tx: self.req_tx.clone(), settings: self.settings.clone(), snd: self.snd.clone() }
    }

    pub fn refresh_ports(&self, ctx: &eframe::egui::Context) {
        let (shared, target, ctx) = (self.shared.clone(), self.target(), ctx.clone());
        let current = {
            let mut sh = shared.lock().unwrap();
            sh.ports_at = Some(Instant::now());
            sh.msg.as_ref().and_then(|m| m["serialPort"].as_str().map(String::from))
        };
        std::thread::spawn(move || {
            let (ports, note): (Vec<(String, String)>, Option<String>) = match target {
                // The configured port is left out when it isn't there now (the header shows it).
                Target::Local => match spe_core::ports::list(current.as_deref()) {
                    Ok(l) => (l.ports.into_iter().filter(|p| p.present).map(|p| (p.path, p.label)).collect(), l.note),
                    Err(_) => return,
                },
                Target::Server(base) => {
                    let r = ureq::get(&format!("{base}/api/ports")).timeout(Duration::from_secs(3)).call();
                    let Ok(v) = r.and_then(|r| r.into_json::<Value>().map_err(Into::into)) else { return };
                    let ports = v["ports"]
                        .as_array()
                        .map(|a| {
                            a.iter()
                                .filter(|p| p["present"].as_bool() != Some(false))
                                .filter_map(|p| {
                                    let path = p["path"].as_str()?.to_string();
                                    let label = p["label"].as_str().filter(|l| !l.is_empty()).unwrap_or(&path).to_string();
                                    Some((path, label))
                                })
                                .collect()
                        })
                        .unwrap_or_default();
                    (ports, v["note"].as_str().map(String::from))
                }
            };
            let mut sh = shared.lock().unwrap();
            sh.ports = ports;
            sh.ports_note = note;
            ctx.request_repaint();
        });
    }

    pub fn switch_port(&self, path: String, ctx: &eframe::egui::Context) {
        match self.target() {
            Target::Local => {
                let _ = self.req_tx.send(Req::Port(path));
            }
            Target::Server(base) => self.post(base, "port", json!({ "path": path }), "port switch failed", ctx),
        }
    }

    /// Close the amp's port and leave it closed, so another program can use it (`on`), or connect
    /// to it again.
    pub fn release_port(&self, on: bool, ctx: &eframe::egui::Context) {
        match self.target() {
            Target::Local => {
                let _ = self.req_tx.send(Req::ReleasePort(on));
            }
            Target::Server(base) if on => self.post(base, "port/release", json!({}), "port not released", ctx),
            Target::Server(base) => self.post(base, "port/connect", json!({}), "port not connected", ctx),
        }
    }

    /// Temperature unit setting (on the server, or in local mode the app's own): "auto", "C" or "F".
    pub fn set_temp_unit(&self, unit: &str, ctx: &eframe::egui::Context) {
        match self.target() {
            Target::Local => {
                let _ = self.req_tx.send(Req::TempUnit(unit.to_string()));
            }
            Target::Server(base) => self.post(base, "temp-unit", json!({ "unit": unit }), "temperature unit not saved", ctx),
        }
    }

    /// Start an amp settings job (spe_core::menu::jobs): on the server, or on this app's own amp
    /// thread in local mode. The reply lands in Shared::settings_reply; progress meanwhile in
    /// Shared::settings_progress.
    pub fn settings(&self, req: Value, ctx: &eframe::egui::Context) {
        self.cue(Cue::Click);
        let action = req["action"].as_str().unwrap_or("").to_string();
        {
            let mut sh = self.shared.lock().unwrap();
            sh.settings_busy = Some(action.clone());
            sh.settings_progress = None;
        }
        match self.target() {
            Target::Local => {
                let _ = self.req_tx.send(Req::Settings(req));
            }
            Target::Server(base) => {
                let (shared, ctx) = (self.shared.clone(), ctx.clone());
                std::thread::spawn(move || {
                    // A full restore can take several minutes on a real amp.
                    let r = ureq::post(&format!("{base}/api/settings")).timeout(Duration::from_secs(20 * 60)).send_json(req);
                    let v: Value = match r {
                        Ok(r) => r.into_json().unwrap_or_default(),
                        Err(ureq::Error::Status(404, _)) => json!({ "ok": false, "error": "this server is too old for amp settings", "kind": "refused" }),
                        Err(ureq::Error::Status(_, r)) => r.into_json().unwrap_or_default(),
                        Err(e) => json!({ "ok": false, "error": e.to_string() }),
                    };
                    let mut sh = shared.lock().unwrap();
                    sh.settings_busy = None;
                    sh.settings_reply = Some((action, v));
                    drop(sh);
                    ctx.request_repaint();
                });
            }
        }
    }

    /// A fine-tuning request ("start", "stop", "history", "putback"), or with
    /// `sim` one for the simulated radio. The reply lands in Shared::fine_replies.
    pub fn fine_tune(&self, req: Value, sim: bool, ctx: &eframe::egui::Context) {
        let action = if sim { "sim".to_string() } else { vstr(&req["action"]) };
        match self.target() {
            Target::Local if sim => {
                let mut sh = self.shared.lock().unwrap();
                let port = sh.msg.as_ref().map(|m| vstr(&m["serialPort"])).unwrap_or_default();
                if spe_core::simamp::is_sim(&port) {
                    let v = spe_core::simamp::control(&port, &req);
                    sh.fine_replies.push((action, v));
                }
            }
            Target::Local => {
                let _ = self.req_tx.send(Req::FineTune(req));
            }
            Target::Server(base) => {
                let (shared, ctx) = (self.shared.clone(), ctx.clone());
                std::thread::spawn(move || {
                    let url = format!("{base}/api/{}", if sim { "sim" } else { "finetune" });
                    let v: Value = match ureq::post(&url).timeout(Duration::from_secs(5)).send_json(req) {
                        Ok(r) => r.into_json().unwrap_or_default(),
                        Err(ureq::Error::Status(404, _)) => json!({ "ok": false, "error": "this server is too old for fine-tuning" }),
                        Err(ureq::Error::Status(_, r)) => r.into_json().unwrap_or_default(),
                        Err(e) => json!({ "ok": false, "error": e.to_string() }),
                    };
                    shared.lock().unwrap().fine_replies.push((action, v));
                    ctx.request_repaint();
                });
            }
        }
    }

    /// POST to the server's API; a refusal or failure is shown as a flash message.
    fn post(&self, base: String, what: &'static str, body: Value, fail: &'static str, ctx: &eframe::egui::Context) {
        let (shared, ctx) = (self.shared.clone(), ctx.clone());
        std::thread::spawn(move || {
            let r = ureq::post(&format!("{base}/api/{what}")).timeout(Duration::from_secs(5)).send_json(body);
            let v: Value = match r {
                Ok(r) => r.into_json().unwrap_or_default(),
                Err(ureq::Error::Status(_, r)) => r.into_json().unwrap_or_default(),
                Err(e) => json!({ "ok": false, "error": e.to_string() }),
            };
            if v["ok"] != true {
                let err = v["error"].as_str().unwrap_or(fail).to_string();
                shared.lock().unwrap().flash = Some((err, Instant::now()));
            } else if let Some(w) = v["warning"].as_str() {
                shared.lock().unwrap().flash = Some((w.to_string(), Instant::now()));
            }
            ctx.request_repaint();
        });
    }
}

/// Names this app in the fine-tunings it starts.
pub fn window_id() -> &'static str {
    static ID: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    ID.get_or_init(|| {
        let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default();
        format!("app-{:x}-{:x}", t.as_nanos(), std::process::id())
    })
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

/// What the connection thread works with.
struct Conn {
    shared: Arc<Mutex<Shared>>,
    target: Arc<Mutex<Target>>,
    req_rx: Receiver<Req>,
    settings: Arc<Settings>,
    snd: Sender<Cue>,
    ctx: eframe::egui::Context,
}

impl Conn {
    fn is(&self, t: &Target) -> bool {
        *self.target.lock().unwrap() == *t
    }
    fn up(&self) {
        let mut sh = self.shared.lock().unwrap();
        sh.ws_up = true;
        sh.link.clear();
        sh.ever_up = true;
        drop(sh);
        self.ctx.request_repaint();
    }
    fn flash(&self, err: String) {
        self.shared.lock().unwrap().flash = Some((err, Instant::now()));
        self.ctx.request_repaint();
    }
    fn key_failed(&self, err: String) {
        let mut sh = self.shared.lock().unwrap();
        sh.key_fail = (sh.key_fail.0 + 1, err.clone());
        drop(sh);
        self.flash(err);
    }
}

/// Audio cues and the tune tracker for one connection; the same for a server and local mode.
#[derive(Default)]
struct Session {
    cues: Cues,
    tune: Tune,
    /// When a fine-tuning was last told that this app is still here.
    watched: Option<Instant>,
}

impl Session {
    /// A key pressed in this window, before it is sent.
    fn key(&mut self, c: &str, l: &Conn) {
        if c == "operate" {
            self.cues.user_operate = Some(Instant::now());
        }
        if c == "tune" {
            self.tune.on_key();
            self.cues.user_operate = Some(Instant::now());
            self.tune.publish(None, &mut l.shared.lock().unwrap(), &l.settings, &l.snd);
            l.ctx.request_repaint();
        }
    }

    /// A message from the amp side: {type:'status'} or a {type:'cmd'} reply.
    fn message(&mut self, v: Value, l: &Conn) {
        if v["type"] == "status" {
            // The amp drops to STANDBY for a tune: not an alert.
            if self.tune.active() {
                self.cues.user_operate = Some(Instant::now());
            }
            let ev = self.tune.on_status(&v, l.settings.thr());
            if self.tune.active() {
                self.cues.tuned_at = Some(Instant::now());
            }
            // Trial settings read high now and then: no SWR warnings while fine-tuning either.
            if v["fineTune"]["running"] == true {
                self.cues.user_operate = Some(Instant::now());
                self.cues.tuned_at = Some(Instant::now());
            }
            self.cues.on_status(&v, &l.settings, &l.snd);
            let mut sh = l.shared.lock().unwrap();
            self.tune.publish(ev, &mut sh, &l.settings, &l.snd);
            sh.link.add(&v["stats"], Instant::now());
            // The status is also resent every few seconds (fresh counters):
            // "last change" is when anything but the counters changed.
            if sh.msg.as_ref().is_none_or(|m| !same_but_counters(m, &v)) {
                sh.last_change = Some(chrono::Local::now());
            }
            sh.msg = Some(v);
        } else if v["type"] == "settingsProgress" {
            let mut sh = l.shared.lock().unwrap();
            sh.settings_progress = if v["finished"] == true {
                None
            } else {
                // Another window's job still running ahead of ours (ours waits in line behind it).
                let other = v["action"].as_str().is_some_and(|a| sh.settings_busy.as_deref().is_some_and(|b| b != a));
                let what = if other { format!("finishing a job started elsewhere: {}", vstr(&v["what"])) } else { vstr(&v["what"]) };
                Some((what, v["done"].as_u64().unwrap_or(0) as usize, v["total"].as_u64().unwrap_or(1) as usize))
            };
        } else if v["type"] == "cmd" && v["ok"] == false {
            let err = v["error"].as_str().unwrap_or("command failed").to_string();
            l.key_failed(err);
        }
        l.ctx.request_repaint();
    }

    /// A fine-tuning started here stops unsaved unless it hears from this app all the time. Sent from
    /// this thread, so it goes on while the window is minimised.
    fn watch(&mut self, v: &Value) -> Option<Value> {
        let f = &v["fineTune"];
        if f["running"] != true || f["window"] != window_id() || self.watched.is_some_and(|t| t.elapsed() < Duration::from_secs(1)) {
            return None;
        }
        self.watched = Some(Instant::now());
        Some(json!({ "action": "watch", "window": window_id() }))
    }

    fn tick(&mut self, l: &Conn) {
        self.cues.tick(&l.settings, &l.snd);
        if let Some(r) = self.tune.tick() {
            self.tune.publish(Some(r), &mut l.shared.lock().unwrap(), &l.settings, &l.snd);
            l.ctx.request_repaint();
        }
    }
}

fn conn_loop(l: Conn) {
    crate::pace::keep_this_thread_prompt();
    let mut retry = 0u32;
    loop {
        let target = l.target.lock().unwrap().clone();
        let was_up = match &target {
            Target::Server(base) => run_ws(base, &target, &l),
            Target::Local => local::run(&target, &l),
        };
        if was_up {
            retry = 0;
        }
        // Drop key presses made while disconnected: they're toggles, and a late one is a surprise.
        while l.req_rx.try_recv().is_ok() {}
        {
            let mut sh = l.shared.lock().unwrap();
            sh.ws_up = false;
            sh.tune = TuneView::Idle;
            if !l.is(&target) {
                // Another server, or local mode: nothing from the old one carries over.
                sh.msg = None;
                sh.ports.clear();
                sh.ports_note = None;
                sh.ever_up = false;
            }
        }
        l.ctx.request_repaint();
        let wait = Duration::from_millis((500u64 << retry.min(4)).min(5000));
        retry += 1;
        let t0 = Instant::now();
        while t0.elapsed() < wait && l.is(&target) {
            std::thread::sleep(Duration::from_millis(100));
        }
    }
}

/// One WebSocket connection to a server, until it drops or the target changes.
/// Returns whether it connected.
fn run_ws(base: &str, target: &Target, l: &Conn) -> bool {
    let Some(mut ws) = connect(base) else { return false };
    let _ = ws.get_mut().set_read_timeout(Some(Duration::from_millis(100)));
    l.up();
    let mut s = Session::default();
    while l.is(target) {
        while let Ok(r) = l.req_rx.try_recv() {
            // Port and unit changes go to a server over HTTP, not through here.
            if let Req::Cmd(c) = r {
                s.key(&c, l);
                let _ = ws.send(Message::Text(json!({ "cmd": c }).to_string()));
            }
        }
        match ws.read() {
            Ok(Message::Text(t)) => {
                if let Ok(v) = serde_json::from_str::<Value>(&t) {
                    if let Some(w) = s.watch(&v) {
                        let url = format!("{base}/api/finetune");
                        std::thread::spawn(move || ureq::post(&url).timeout(Duration::from_secs(3)).send_json(w));
                    }
                    s.message(v, l);
                }
            }
            Ok(_) => {}
            Err(tungstenite::Error::Io(e)) if matches!(e.kind(), std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut) => {}
            Err(_) => break,
        }
        s.tick(l);
    }
    true
}

/// Local mode: the amp's serial link (the server's own code, from spe-core) runs in this app.
pub mod local {
    use super::{Conn, Req, Session, Target};
    use serde_json::{json, Value};
    use spe_core::amp::{self, Ctl, Host, Out};
    use spe_core::{broadcast, config, oneshot};
    use std::io::Write;
    use std::path::PathBuf;
    use std::sync::{Arc, Mutex, OnceLock};
    use std::time::Duration;

    /// The local link's settings: the server's config.json keys (serialPort, baudRate, ampProtocol,
    /// tempUnit, ...), kept with the app's other settings.
    pub fn config_path() -> Option<PathBuf> {
        eframe::storage_dir("spe-dash").map(|d| d.join("local.json"))
    }

    /// Saves the serial port for local mode (--local=PORT), to be opened even if it was released.
    pub fn save_port(port: &str) -> Result<(), String> {
        let path = config_path().ok_or("no settings folder")?;
        if !path.exists() {
            config::load(&path)?; // writes the defaults first
        }
        config::save_serial_port(&path, port)?;
        config::save_port_released(&path, false)
    }

    // ---------- log: local.log next to local.json (the previous run's kept as local.old.log) ----------

    static LOG: OnceLock<Mutex<Option<std::fs::File>>> = OnceLock::new();

    pub fn log_line(msg: &str) {
        let ms = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or(0);
        let t = (ms % 86_400_000) as u64;
        let line = format!("{:02}:{:02}:{:02}.{:03} {msg}", t / 3_600_000, t / 60_000 % 60, t / 1000 % 60, t % 1000);
        let f = LOG.get_or_init(|| {
            let path = config_path().map(|p| p.with_file_name("local.log"));
            Mutex::new(path.and_then(|p| {
                let _ = std::fs::create_dir_all(p.parent()?);
                let _ = std::fs::rename(&p, p.with_file_name("local.old.log"));
                std::fs::File::create(p).ok()
            }))
        });
        if let Some(f) = f.lock().unwrap().as_mut() {
            let _ = writeln!(f, "{line}");
        }
    }

    /// Runs the serial link until the target changes (closing the port) or the link stops.
    /// Returns whether it started.
    pub(super) fn run(target: &Target, l: &Conn) -> bool {
        let Some(path) = config_path() else {
            l.flash("local mode: no settings folder".into());
            return false;
        };
        let (cfg, note) = match config::load(&path) {
            Ok(v) => v,
            Err(e) => {
                l.flash(format!("local mode: {e}"));
                return false;
            }
        };
        spe_core::log!("SPE Dash {} local mode: {note}", env!("CARGO_PKG_VERSION"));
        let (feed, _) = broadcast::channel(256);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let mut rx = out.feed.subscribe();
        let about = json!({ "version": env!("CARGO_PKG_VERSION"), "built": env!("BUILD_DATE"), "local": true });
        let (ctl, thread) = amp::spawn(cfg, path, out.clone(), Host { about, service: false });
        crate::pace::keep_prompt(&thread);
        l.up();
        let mut s = Session::default();
        let mut waiting: Vec<(String, oneshot::Receiver<Value>)> = Vec::new();
        while l.is(target) && !thread.is_finished() {
            while let Ok(r) = l.req_rx.try_recv() {
                let (tx, reply) = oneshot::channel();
                let (what, c) = match r {
                    Req::Cmd(c) => {
                        s.key(&c, l);
                        (c.clone(), Ctl::Cmd(c, tx))
                    }
                    Req::Port(p) => ("port".to_string(), Ctl::SwitchPort(p, tx)),
                    Req::ReleasePort(on) => ("port release".to_string(), Ctl::ReleasePort(on, tx)),
                    Req::TempUnit(u) => ("tempUnit".to_string(), Ctl::TempUnit(u, tx)),
                    Req::Settings(v) => (format!("settings:{}", v["action"].as_str().unwrap_or("")), Ctl::Settings(v, tx)),
                    Req::FineTune(v) => (format!("fine:{}", v["action"].as_str().unwrap_or("")), Ctl::FineTune(v, tx)),
                };
                if ctl.send(c).is_ok() {
                    waiting.push((what, reply));
                }
            }
            waiting.retain_mut(|(what, reply)| match reply.try_recv() {
                Ok(v) if what.starts_with("settings:") => {
                    let mut sh = l.shared.lock().unwrap();
                    sh.settings_busy = None;
                    sh.settings_reply = Some((what["settings:".len()..].to_string(), v));
                    drop(sh);
                    l.ctx.request_repaint();
                    false
                }
                Ok(v) if what.starts_with("fine:") => {
                    l.shared.lock().unwrap().fine_replies.push((what["fine:".len()..].to_string(), v));
                    l.ctx.request_repaint();
                    false
                }
                Ok(v) => {
                    if v["ok"] == false {
                        let err = v["error"].as_str().map(String::from).unwrap_or(format!("{what} failed"));
                        l.key_failed(err);
                    } else if let Some(w) = v["warning"].as_str() {
                        l.flash(w.to_string());
                    }
                    false
                }
                Err(oneshot::error::TryRecvError::Empty) => true,
                Err(_) => false,
            });
            let mut got = false;
            loop {
                match rx.try_recv() {
                    Ok(t) => {
                        got = true;
                        if let Ok(v) = serde_json::from_str::<Value>(&t) {
                            if let Some(w) = s.watch(&v) {
                                let _ = ctl.send(Ctl::FineTune(w, oneshot::channel().0));
                            }
                            s.message(v, l);
                        }
                    }
                    Err(broadcast::error::TryRecvError::Lagged(_)) => {
                        let t = out.latest.lock().unwrap().clone();
                        if let Ok(v) = serde_json::from_str::<Value>(&t) {
                            s.message(v, l);
                        }
                    }
                    Err(_) => break,
                }
            }
            s.tick(l);
            if !got {
                std::thread::sleep(Duration::from_millis(15));
            }
        }
        if thread.is_finished() {
            spe_core::log!("serial link stopped");
        }
        // Closes the port before another server or local run can want it.
        drop(ctl);
        let _ = thread.join();
        true
    }
}

/// Models whose POWER key toggles HALF / FULL instead of L / M / H (1K-FA, 1K-FA Taurus).
pub fn half_full(model: &str) -> bool {
    matches!(model, "10K" | "10T")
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

/// SWR at the user's ATU warning level, or the antenna's fixed one.
pub fn swr_over(st: &Value, thr: f32) -> bool {
    vnum(&st["swrAtu"]) >= thr || vnum(&st["swrAnt"]) >= ANT_SWR_LIMIT
}

/// The amp's own SWR warning. The newer amps give it in STANDBY from a fixed SWR of about 1.7, so
/// it only counts from the user's level up; the 1K-FA's means too much reverse power.
pub fn amp_swr_warning(st: &Value, thr: f32) -> bool {
    st["warning"] == "S" && (st["model"] == "10K" || swr_over(st, thr))
}

/// An SWR reading as text; the server sends 99.99 for infinite.
pub fn swr_text(v: f32) -> String {
    if v >= 99.0 { "\u{221e}".into() } else { format!("{v:.2}") }
}

/// Same rules as the web page (app.js).
#[derive(Default)]
struct Cues {
    prev_live: Option<bool>,
    port_opened_at: Option<Instant>,
    prev_band: Option<String>,
    swr_high: bool,
    /// When a tune was last running. A high SWR is normal then: no SWR warning (until a second
    /// later, as the SWR and the TUNE LED are read separately).
    tuned_at: Option<Instant>,
    last_warn: Option<Instant>,
    prev_operate: Option<bool>,
    /// When this client last pressed the OPERATE/STANDBY key.
    pub user_operate: Option<Instant>,
    /// `at` of the latest alarm event already sounded (None until the first status).
    alarm_heard: Option<u64>,
    last_alarm_tone: Option<Instant>,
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
            if self.prev_band.as_ref().is_some_and(|p| *p != b) && !set.pressed_recently() {
                play(Cue::Click);
            }
            self.prev_band = Some(b);
        }
        // A new alarm kept by the server (not one from before this connection): the alarm tone.
        let ev = &m["alarmEvent"];
        let at = ev["at"].as_u64().unwrap_or(0);
        if self.alarm_heard.is_some_and(|h| h != at) && ev["kind"] == "alarm" {
            play(Cue::Alarm);
            self.last_alarm_tone = Some(Instant::now());
        }
        self.alarm_heard = Some(at);
        // OPERATE -> STANDBY while the amp stays on, unless this client just pressed the key
        // (or the alarm tone just said why).
        if !live {
            self.prev_operate = None;
        } else {
            let op = st["operate"] == true;
            let mine = self.user_operate.is_some_and(|t| t.elapsed() < Duration::from_secs(5))
                || self.last_alarm_tone.is_some_and(|t| t.elapsed() < Duration::from_secs(3));
            if self.prev_operate == Some(true) && !op && !mine {
                play(Cue::Standby);
            }
            self.prev_operate = Some(op);
        }
        // High SWR while transmitting: ATU SWR at the chosen threshold, antenna SWR at 5.0,
        // or the amp's own SWR warning/alarm. While tuning only the amp's alarm counts.
        let tuning = self.tuned_at.is_some_and(|t| t.elapsed() < Duration::from_secs(1));
        let tx = st["tx"] == true;
        let high = live
            && (!tuning
                && (tx && swr_over(st, set.thr()) || amp_swr_warning(st, set.thr()))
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
                    ev("TUNE TIMED OUT: NO CARRIER DETECTED", false, true)
                };
                *self = Tune { led_mode: true, ..Default::default() };
                r
            }
            _ => None,
        }
    }

    /// How a tune that saw TX ended; `tx_now` = carrier still on when the LED went off.
    fn result(&self, thr: f32, tx_now: bool) -> Option<TuneEv> {
        let (atu, ant) = (swr_text(self.swr.0), swr_text(self.swr.1));
        if !self.rf || self.no_power {
            return ev("TUNE FAILED: NO POWER FROM THE RADIO", false, true);
        }
        let stop = if tx_now { " \u{b7} STOP TRANSMITTING" } else { "" };
        if self.swr.0 >= thr {
            ev(format!("TUNE ENDED \u{b7} SWR ATU {atu} TOO HIGH{stop}"), false, true)
        } else {
            ev(format!("TUNE DONE{stop} \u{b7} SWR ATU {atu} \u{b7} ANT {ant}"), true, true)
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
                return ev(format!("STILL TUNING AFTER {} S \u{b7} SWR ATU {}", TUNE_LONG.as_secs(), swr_text(self.swr.0)), false, false);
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
    fn led_armed_timeout_is_no_carrier() {
        let mut t = Tune::default();
        t.on_key();
        t.on_status(&led(false, 0.0, 0.0, Some(true)), 2.0);
        let e = t.on_status(&led(false, 0.0, 0.0, Some(false)), 2.0).unwrap();
        assert!(!e.quiet && !e.ok && e.text.contains("NO CARRIER"), "{e:?}");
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
    fn tune_with_infinite_swr_is_too_high() {
        let mut t = Tune::default();
        t.on_status(&led(true, 20.0, 99.99, Some(true)), 2.0);
        let e = t.on_status(&led(true, 20.0, 99.99, Some(false)), 2.0).unwrap();
        assert!(!e.ok && e.text.contains("\u{221e} TOO HIGH"), "{e:?}");
    }

    #[test]
    fn no_swr_warning_while_tuning() {
        let set = Settings::new(true, 2.0);
        let (snd, _rx) = std::sync::mpsc::channel();
        let mut c = Cues { tuned_at: Some(Instant::now()), ..Default::default() };
        for w in ["N", "S"] {
            c.on_status(&st(true, 20.0, 99.99, 9.0, w), &set, &snd);
            assert!(!c.swr_high);
        }
        // The amp's own alarm still counts.
        let mut alarm = st(true, 20.0, 99.99, 9.0, "S");
        alarm["status"]["alarm"] = json!("S");
        c.on_status(&alarm, &set, &snd);
        assert!(c.swr_high);
        // Over a second after the tune: warned again.
        c.tuned_at = Instant::now().checked_sub(Duration::from_secs(2));
        c.on_status(&st(true, 20.0, 99.99, 9.0, "N"), &set, &snd);
        assert!(c.swr_high);
    }

    #[test]
    fn amp_swr_warning_follows_the_threshold() {
        let set = Settings::new(true, 2.5);
        let (snd, _rx) = std::sync::mpsc::channel();
        let mut c = Cues::default();
        c.on_status(&st(true, 20.0, 2.0, 2.1, "S"), &set, &snd);
        assert!(!c.swr_high); // the amp warns from 1.7
        c.on_status(&st(false, 0.0, 0.0, 0.0, "S"), &set, &snd);
        assert!(!c.swr_high); // back in RX, its warning still up
        c.on_status(&st(true, 20.0, 2.5, 2.1, "S"), &set, &snd);
        assert!(c.swr_high);
        // The 1K-FA's is about reverse power.
        let mut k1 = st(false, 0.0, 0.0, 0.0, "S");
        k1["status"]["model"] = json!("10K");
        assert!(amp_swr_warning(&k1["status"], 2.5));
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
