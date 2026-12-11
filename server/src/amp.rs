//! The serial side: one thread owns the port and runs the request loop (a port of the Node
//! server's). One request is outstanding at a time: a STATUS poll (answered by a STATUS frame)
//! or a key (answered by an ACK echoing the key code). While KTerm keeps the LCD stream on, the
//! amp drops a share of requests: STATUS polls are retried, keys never are (they're toggles,
//! and the amp sometimes runs a key but drops only its ACK).

use crate::config::{self, Config};
use crate::log;
use crate::protocol::{self, Frame, Parser, Status};
use serde::Serialize;
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::io::{Read, Write};
use std::path::PathBuf;
use std::sync::mpsc::{Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tokio::sync::{broadcast, oneshot};

/// Requests from the web side; each gets a JSON reply ({ok:true} or {ok:false,error}).
pub enum Ctl {
    Cmd(String, oneshot::Sender<Value>),
    SwitchPort(String, oneshot::Sender<Value>),
}

/// What the web side reads: the latest status message, and a feed of every message.
pub struct Out {
    pub latest: Mutex<String>,
    pub feed: broadcast::Sender<String>,
}

#[derive(Default, Serialize)]
#[serde(rename_all = "camelCase")]
struct Stats {
    frames: u64,
    bad_frames: u64,
    acks: u64,
    missed: u64,
    rx_bytes: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    last_ack_ms: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    no_ack: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    lcd_frames: Option<u64>,
    /// Writes the port didn't take (e.g. VSPE not passing data on while the amp is off).
    #[serde(skip_serializing_if = "Option::is_none")]
    write_fails: Option<u64>,
}

#[derive(PartialEq)]
enum Kind {
    Status,
    Cmd,
}

struct Pending {
    kind: Kind,
    code: u8,
    name: String,
    tries: u32,
    sent_at: Instant,
    deadline: Instant,
}

pub fn spawn(cfg: Config, cfg_path: PathBuf, out: Arc<Out>) -> Sender<Ctl> {
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::Builder::new()
        .name("serial".into())
        .spawn(move || Amp::new(cfg, cfg_path, out).run(rx))
        .expect("serial thread");
    tx
}

fn epoch_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}

fn reply(ok: Result<(), String>) -> Value {
    match ok {
        Ok(()) => json!({ "ok": true }),
        Err(e) => json!({ "ok": false, "error": e }),
    }
}

struct Amp {
    cfg: Config,
    cfg_path: PathBuf,
    out: Arc<Out>,
    port: Option<Box<dyn serialport::SerialPort>>,
    port_open: bool,
    port_error: String,
    reopen_at: Option<Instant>,
    online: bool,
    status: Option<Status>,
    last_seen: u64,
    last_seen_at: Option<Instant>,
    stats: Stats,
    parser: Parser,
    pending: Option<Pending>,
    poll_at: Option<Instant>,
    queue: VecDeque<(u8, String)>,
    /// After SWITCH OFF: watch for the amp refusing it (warning R).
    off_watch_until: Option<Instant>,
    /// Power-on pulse steps still to apply: (when, DTR, RTS).
    power_steps: VecDeque<(Instant, bool, bool)>,
    /// Front-panel TUNE LED from LCD frames (see watch_lcd); None while not watching.
    tune_led: Option<bool>,
    lcd_until: Option<Instant>,
    lcd_at: Option<Instant>,
    next_watchdog: Instant,
    /// Last status message sent: one is resent every REFRESH even without a change, so the
    /// clients' link counters (stats) stay current while the amp sits idle.
    last_broadcast: Instant,
    /// Current run of failed writes: (count, since). Logged at the start and the end only.
    write_fail_run: Option<(u64, Instant)>,
}

const REFRESH: Duration = Duration::from_secs(5);

impl Amp {
    fn new(cfg: Config, cfg_path: PathBuf, out: Arc<Out>) -> Self {
        Self {
            cfg,
            cfg_path,
            out,
            port: None,
            port_open: false,
            port_error: String::new(),
            reopen_at: None,
            online: false,
            status: None,
            last_seen: 0,
            last_seen_at: None,
            stats: Stats::default(),
            parser: Parser::default(),
            pending: None,
            poll_at: None,
            queue: VecDeque::new(),
            off_watch_until: None,
            power_steps: VecDeque::new(),
            tune_led: None,
            lcd_until: None,
            lcd_at: None,
            next_watchdog: Instant::now(),
            last_broadcast: Instant::now(),
            write_fail_run: None,
        }
    }

    fn run(mut self, rx: Receiver<Ctl>) {
        self.broadcast_status();
        let mut buf = [0u8; 1024];
        loop {
            while let Ok(c) = rx.try_recv() {
                match c {
                    Ctl::Cmd(name, r) => {
                        let v = reply(self.run_command(&name));
                        let _ = r.send(v);
                    }
                    Ctl::SwitchPort(path, r) => {
                        let v = reply(self.switch_port(&path));
                        let _ = r.send(v);
                    }
                }
            }
            let now = Instant::now();
            if self.port.is_none() {
                if self.reopen_at.is_none_or(|t| now >= t) {
                    self.open_port();
                } else {
                    std::thread::sleep(Duration::from_millis(20));
                }
                continue;
            }
            // Reads block for up to the port timeout (10 ms): the loop's tick.
            let res = self.port.as_mut().unwrap().read(&mut buf);
            match res {
                Ok(n) if n > 0 => {
                    self.stats.rx_bytes += n as u64;
                    let mut frames = Vec::new();
                    self.parser.push(&buf[..n], &mut frames);
                    for f in frames {
                        self.on_frame(f);
                    }
                }
                Ok(_) => {}
                Err(e) if matches!(e.kind(), std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => {}
                Err(e) => {
                    log!("serial error: {e}");
                    self.closed();
                    continue;
                }
            }
            self.timers(Instant::now());
        }
    }

    // ---------- port ----------

    fn open_port(&mut self) {
        let path = self.cfg.serial_port.clone();
        match serialport::new(&path, self.cfg.baud_rate).timeout(Duration::from_millis(10)).open() {
            Err(e) => {
                // Retried every 3 s: logged once per new error, not on every retry.
                if e.description != self.port_error {
                    log!("cannot open {path}: {} (retrying every 3 s)", e.description);
                    self.port_error = e.description;
                    self.broadcast_status();
                }
                self.port_open = false;
                self.reopen_at = Some(Instant::now() + Duration::from_secs(3));
            }
            Ok(mut p) => {
                // The OS may raise DTR on open; lower DTR/RTS so we never hold the amp on
                // (a held line makes it refuse SWITCH OFF with warning R).
                let _ = p.write_data_terminal_ready(false);
                let _ = p.write_request_to_send(false);
                self.port = Some(p);
                self.port_open = true;
                self.port_error.clear();
                log!("opened {path} @ {}", self.cfg.baud_rate);
                if self.cfg.disable_rcu_on_connect {
                    self.write(&protocol::packet(protocol::RCU_OFF));
                }
                self.broadcast_status();
                self.schedule_poll(Some(50));
            }
        }
    }

    fn closed(&mut self) {
        log!("serial closed");
        self.port = None;
        self.write_fail_run = None;
        self.port_open = false;
        self.pending = None;
        self.set_offline();
        self.broadcast_status();
        self.reopen_at = Some(Instant::now() + Duration::from_secs(3));
    }

    fn write(&mut self, bytes: &[u8]) -> bool {
        let Some(p) = self.port.as_mut() else { return false };
        match p.write_all(bytes) {
            Ok(()) => {
                if let Some((n, since)) = self.write_fail_run.take() {
                    log!("serial writes working again ({n} failed over {} s)", since.elapsed().as_secs());
                }
                true
            }
            Err(e) => {
                // Drop whatever is stuck in the output buffer: stale polls must not reach the
                // amp in a burst once the line moves again.
                let _ = p.clear(serialport::ClearBuffer::Output);
                *self.stats.write_fails.get_or_insert(0) += 1;
                match &mut self.write_fail_run {
                    Some((n, _)) => *n += 1,
                    None => {
                        log!("serial write failed: {e}. The port isn't taking data (with VSPE: its other port isn't passing it on); logged again when writes work");
                        self.write_fail_run = Some((1, Instant::now()));
                    }
                }
                false
            }
        }
    }

    /// Switch to another serial port and remember it in the settings file.
    fn switch_port(&mut self, path: &str) -> Result<(), String> {
        let valid = {
            let up = path.to_ascii_uppercase();
            (up.starts_with("COM") && (4..=6).contains(&path.len()) && path[3..].bytes().all(|b| b.is_ascii_digit()))
                || (path.starts_with("/dev/")
                    && path.len() > 5
                    && path[5..].bytes().all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b)))
        };
        if !valid {
            return Err("invalid port name".into());
        }
        if path == self.cfg.serial_port && self.port_open {
            return Ok(());
        }
        log!("switching serial port {} -> {path}", self.cfg.serial_port);
        self.port = None; // closes it
        self.write_fail_run = None;
        self.pending = None;
        self.poll_at = None;
        self.queue.clear();
        self.parser.clear();
        self.port_open = false;
        self.online = false;
        self.status = None;
        self.last_seen = 0;
        self.last_seen_at = None;
        self.port_error.clear();
        self.tune_led = None;
        self.lcd_until = None;
        self.lcd_at = None;
        self.cfg.serial_port = path.to_string();
        if let Err(e) = config::save_serial_port(&self.cfg_path, path) {
            log!("could not save the settings file: {e}");
        }
        self.broadcast_status();
        // give the OS a moment to release the old handle
        self.reopen_at = Some(Instant::now() + Duration::from_millis(300));
        Ok(())
    }

    // ---------- requests ----------

    fn interval(&self) -> u64 {
        let p = &self.cfg.poll_ms;
        match &self.status {
            _ if !self.online => p.offline,
            Some(s) if s.tx => p.tx,
            Some(s) if s.operate => p.operate,
            _ => p.standby,
        }
    }

    fn schedule_poll(&mut self, ms: Option<u64>) {
        let ms = ms.unwrap_or_else(|| self.interval());
        self.poll_at = Some(Instant::now() + Duration::from_millis(ms));
    }

    /// Send the next request: queued keys take priority over STATUS polls.
    fn next(&mut self) {
        self.poll_at = None;
        if !self.port_open || self.pending.is_some() {
            return;
        }
        if self.last_seen_at.is_some_and(|t| t.elapsed() > Duration::from_millis(self.cfg.offline_after_ms)) {
            self.set_offline();
        }
        let (kind, code, name) = match self.queue.pop_front() {
            Some((code, name)) => (Kind::Cmd, code, name),
            None => (Kind::Status, protocol::STATUS, "status".to_string()),
        };
        let now = Instant::now();
        self.send(Pending { kind, code, name, tries: 0, sent_at: now, deadline: now });
    }

    fn send(&mut self, mut req: Pending) {
        req.tries += 1;
        req.sent_at = Instant::now();
        let t = if req.kind == Kind::Cmd { self.cfg.cmd_ack_timeout_ms } else { self.cfg.response_timeout_ms };
        req.deadline = req.sent_at + Duration::from_millis(t);
        self.write(&protocol::packet(req.code));
        self.pending = Some(req);
    }

    fn timed_out(&mut self) {
        let req = self.pending.take().unwrap();
        if req.kind == Kind::Cmd {
            if req.tries < self.cfg.cmd_tries {
                return self.send(req);
            }
            // Not necessarily lost: the amp may have run the key and dropped only the ACK.
            *self.stats.no_ack.get_or_insert(0) += 1;
            log!("cmd {} no ACK after {} tries", req.name, req.tries);
            return self.schedule_poll(Some(0));
        }
        // Missed reply (the amp drops some requests while streaming LCD frames): retry quickly.
        // Not while it's offline (off): the next poll comes soon enough, and a missed reply
        // then says nothing about the link.
        if !self.online {
            return self.schedule_poll(None);
        }
        self.stats.missed += 1;
        if req.tries < self.cfg.max_retries + 1 {
            return self.send(req);
        }
        self.schedule_poll(None);
    }

    fn run_command(&mut self, name: &str) -> Result<(), String> {
        if name == "power_on" {
            return self.power_on();
        }
        let Some(code) = protocol::key_code(name) else { return Err(format!("unknown command {name}")) };
        if !self.port_open {
            return Err("serial port not open".into());
        }
        log!("cmd {name}");
        self.queue.push_back((code, name.to_string()));
        if name == "tune" {
            self.watch_lcd(4000);
        }
        // OFF is refused while something holds power on (warning R), e.g. KTerm or a remote controller.
        if name == "switch_off" {
            self.off_watch_until = Some(Instant::now() + Duration::from_millis(2500));
        }
        if self.pending.is_none() {
            self.schedule_poll(Some(0)); // otherwise sent as soon as the current reply arrives
        }
        Ok(())
    }

    /// Power ON: no serial command exists; pulse the port's control lines (the sequence KTerm
    /// uses), then release both so nothing holds the amp on. The amp answers ~1-3 s later.
    fn power_on(&mut self) -> Result<(), String> {
        if !self.port_open {
            return Err("serial port not open".into());
        }
        if self.online {
            return Err("amplifier is already on".into());
        }
        if !self.power_steps.is_empty() {
            return Ok(());
        }
        log!("cmd power_on (DTR/RTS pulse)");
        let t = Instant::now();
        self.power_steps.extend([
            (t, true, false),
            (t, false, true),
            (t + Duration::from_millis(1000), true, false),
            (t + Duration::from_millis(3000), false, false),
        ]);
        Ok(())
    }

    fn set_offline(&mut self) {
        if self.online {
            self.online = false;
            log!("amplifier not responding");
            self.broadcast_status();
        }
    }

    // ---------- TUNE LED ----------
    // The STATUS reply has no tune flag; the front-panel TUNE LED (in the LCD frame) is on while
    // the ATU is armed (waiting for a carrier) or tuning, and goes off when the tune ends — while
    // the carrier is still on. The amp sends one LCD frame per RCU_ON request, so they're
    // requested only while a tune is possible: after a TUNE key, while the LED is on, and while
    // the amp transmits in STANDBY (or always in STANDBY with watchTuneLedInStandby).

    fn watch_lcd(&mut self, ms: u64) {
        let until = Instant::now() + Duration::from_millis(ms);
        self.lcd_until = Some(self.lcd_until.map_or(until, |u| u.max(until)));
        if self.lcd_at.is_none() {
            self.lcd_at = Some(Instant::now());
        }
    }

    fn lcd_tick(&mut self) {
        self.lcd_at = None;
        let now = Instant::now();
        if !self.port_open || !self.online || self.lcd_until.is_none_or(|u| now > u) {
            if self.tune_led.take().is_some() {
                self.broadcast_status();
            }
            return;
        }
        // Between requests only, so it never collides with a STATUS reply or key ACK.
        let busy = self.pending.is_some();
        if !busy {
            self.write(&protocol::packet(protocol::RCU_ON));
        }
        self.lcd_at = Some(now + Duration::from_millis(if busy { 50 } else { self.cfg.lcd_tick_ms }));
    }

    // ---------- incoming ----------

    fn on_frame(&mut self, f: Frame) {
        match f {
            Frame::Status(st) => self.on_status(st),
            Frame::Ack(code) => {
                self.stats.acks += 1;
                if self.pending.as_ref().is_some_and(|p| p.kind == Kind::Cmd && p.code == code) {
                    let p = self.pending.take().unwrap();
                    let ms = p.sent_at.elapsed().as_millis() as u64;
                    self.stats.last_ack_ms = Some(ms);
                    log!("cmd {} ack in {ms} ms (try {})", p.name, p.tries);
                    self.schedule_poll(Some(self.cfg.after_cmd_ms)); // read back the effect of the key
                }
            }
            Frame::Lcd { tune_led, text } => {
                *self.stats.lcd_frames.get_or_insert(0) += 1;
                if tune_led {
                    self.watch_lcd(5000); // keep watching while armed or tuning
                }
                let watching = self.lcd_until.is_some_and(|u| Instant::now() < u);
                if watching && self.tune_led != Some(tune_led) {
                    self.tune_led = Some(tune_led);
                    let txrx = if self.status.as_ref().is_some_and(|s| s.tx) { "TX" } else { "RX" };
                    let short: String = text.chars().take(80).collect();
                    log!("TUNE LED {} ({txrx}): {short}", if tune_led { "on" } else { "off" });
                    self.broadcast_status();
                }
            }
            Frame::Bad(why, bytes) => {
                self.stats.bad_frames += 1;
                if self.cfg.debug {
                    let hex: Vec<String> = bytes.iter().map(|b| format!("{b:02x}")).collect();
                    log!("[dbg] bad frame ({why}): {}", hex.join(" "));
                }
            }
        }
    }

    fn on_status(&mut self, st: Status) {
        self.stats.frames += 1;
        self.last_seen = epoch_ms();
        self.last_seen_at = Some(Instant::now());
        if self.pending.as_ref().is_some_and(|p| p.kind == Kind::Status) {
            self.pending = None;
        }
        let changed = self.status.as_ref().is_none_or(|s| s.raw != st.raw) || !self.online;
        if self.off_watch_until.is_some_and(|t| Instant::now() < t) && st.warning == "R" {
            self.off_watch_until = None;
            log!("switch_off refused: power held by remote device");
            self.send_all(json!({ "type": "cmd", "cmd": "switch_off", "ok": false,
                "error": "OFF refused: power is held on by the remote controller (other amp port)" }));
        }
        if !self.online {
            self.online = true;
            log!("amplifier online: {} ({}){}", st.profile.name, st.model, if st.profile.known { "" } else { ", unknown model: meter scales guessed" });
        }
        if !st.operate && (st.tx || self.cfg.watch_tune_led_in_standby) {
            // transmitting in STANDBY: a tune may be running
            let ms = if st.tx { 3000 } else { self.cfg.poll_ms.standby * 2 + 500 };
            self.watch_lcd(ms);
        }
        self.status = Some(st);
        if changed {
            self.broadcast_status();
        }
        if self.pending.is_none() {
            let ms = if self.queue.is_empty() { None } else { Some(0) };
            self.schedule_poll(ms);
        }
    }

    fn timers(&mut self, now: Instant) {
        while self.power_steps.front().is_some_and(|s| now >= s.0) {
            let (_, dtr, rts) = self.power_steps.pop_front().unwrap();
            if let Some(p) = self.port.as_mut() {
                if let Err(e) = p.write_data_terminal_ready(dtr).and_then(|_| p.write_request_to_send(rts)) {
                    log!("line set failed: {e}");
                }
            }
            if self.power_steps.is_empty() {
                self.schedule_poll(Some(0));
            }
        }
        if self.pending.as_ref().is_some_and(|p| now >= p.deadline) {
            self.timed_out();
        }
        if self.poll_at.is_some_and(|t| now >= t) {
            self.next();
        }
        if self.lcd_at.is_some_and(|t| now >= t) {
            self.lcd_tick();
        }
        // Offline watchdog, independent of polling.
        if now >= self.next_watchdog {
            self.next_watchdog = now + Duration::from_secs(1);
            if self.online && self.last_seen_at.is_some_and(|t| t.elapsed() > Duration::from_millis(self.cfg.offline_after_ms)) {
                self.set_offline();
            }
            if self.last_broadcast.elapsed() >= REFRESH {
                self.broadcast_status();
            }
        }
    }

    // ---------- out ----------

    fn snapshot(&self) -> Value {
        json!({
            "type": "status",
            "online": self.online,
            "portOpen": self.port_open,
            "portError": self.port_error,
            "serialPort": self.cfg.serial_port,
            "lastSeen": self.last_seen,
            "status": self.status,
            "stats": self.stats,
            "tuneLed": self.tune_led,
            "server": { "version": env!("CARGO_PKG_VERSION"), "built": env!("BUILD_DATE") },
        })
    }

    fn broadcast_status(&mut self) {
        self.last_broadcast = Instant::now();
        let s = self.snapshot().to_string();
        *self.out.latest.lock().unwrap() = s.clone();
        let _ = self.out.feed.send(s);
    }

    fn send_all(&self, v: Value) {
        let _ = self.out.feed.send(v.to_string());
    }
}
