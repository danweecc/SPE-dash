//! The serial side: one thread owns the port and runs the request loop (a port of the Node
//! server's). One request is outstanding at a time: a STATUS poll (answered by a STATUS frame)
//! or a key (answered by an ACK echoing the key code). While KTerm keeps the LCD stream on, the
//! amp drops a share of requests: STATUS polls are retried, keys never are (they're toggles,
//! and the amp sometimes runs a key but drops only its ACK).

use crate::menu::library::Tested;
use crate::config::{self, Config};
use crate::log;
use crate::proto1k;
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

mod atu_rows;
mod finetune;

/// Requests from the web side; each gets a JSON reply ({ok:true} or {ok:false,error}).
pub enum Ctl {
    Cmd(String, oneshot::Sender<Value>),
    /// Use this port (saved); also connects a released one.
    SwitchPort(String, oneshot::Sender<Value>),
    /// true: close the port and leave it closed, for another program to use; false: connect again.
    ReleasePort(bool, oneshot::Sender<Value>),
    /// Temperature unit setting: "auto", "C" or "F".
    TempUnit(String, oneshot::Sender<Value>),
    /// A settings job for the menu engine (see crate::menu::jobs). Runs to completion; status
    /// polling pauses meanwhile and progress goes out as "settingsProgress" messages.
    Settings(Value, oneshot::Sender<Value>),
    /// Fine-tune the ATU match (see amp/finetune.rs).
    FineTune(Value, oneshot::Sender<Value>),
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

/// Which program runs the link.
#[derive(Clone)]
pub struct Host {
    /// Sent to the dashboards as "server" in every status message (version, built, ...).
    pub about: Value,
    /// Runs as a system service (spe-server) rather than as the logged-in user (the app's local
    /// mode): changes the advice given when the port can't be opened.
    pub service: bool,
}

/// Starts the serial thread. It stops (closing the port) once every Sender<Ctl> is dropped;
/// join the handle to wait for that.
pub fn spawn(cfg: Config, cfg_path: PathBuf, out: Arc<Out>, host: Host) -> (Sender<Ctl>, std::thread::JoinHandle<()>) {
    let (tx, rx) = std::sync::mpsc::channel();
    let h = std::thread::Builder::new()
        .name("serial".into())
        .spawn(move || Amp::new(cfg, cfg_path, out, host).run(rx))
        .expect("serial thread");
    (tx, h)
}

fn epoch_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}

/// The configured protocol: Some(true) = 1K-FA, Some(false) = the newer models, None = auto.
fn cfg_proto(cfg: &Config) -> Option<bool> {
    match cfg.amp_protocol.to_ascii_lowercase().as_str() {
        "1k" => Some(true),
        "fa" => Some(false),
        _ => None,
    }
}

fn proto_name(one_k: bool) -> &'static str {
    if one_k { "1K-FA protocol" } else { "1.3K/1.5K/2K-FA protocol" }
}

fn reply(ok: Result<(), String>) -> Value {
    match ok {
        Ok(()) => json!({ "ok": true }),
        Err(e) => json!({ "ok": false, "error": e }),
    }
}

/// The reply to a port change that worked, with a warning for the user when it couldn't be saved.
fn port_reply(done: Result<Option<String>, String>) -> Value {
    match done {
        Ok(Some(w)) => json!({ "ok": true, "warning": w }),
        r => reply(r.map(|_| ())),
    }
}

// FA can still answer STATUS during the farewell. A wake that overlaps
// ON_ALIM release can keep the old CPU in its terminal loop.
#[derive(Default)]
struct Shutdown {
    sent: Option<Instant>,
    wake: bool,
    lcd_guard: bool,
}
const OFF_GUARD: Duration = Duration::from_secs(5);
const OFF_QUIET: Duration = Duration::from_secs(3);
const OFF_LIMIT: Duration = Duration::from_secs(12);

// FA fallback after a queued wake. Never fabricate dashboard telemetry.
#[derive(Default)]
struct BootLcd {
    request: Option<Instant>,
    sample: Option<Instant>,
    confirmed: bool,
}

impl BootLcd {
    fn valid(raw: &[u8]) -> bool {
        raw.len() == protocol::LCD_FRAME_LEN
            && raw.starts_with(&[0xaa,0xaa,0xaa,0x6a,1,0x95,0xfe,1])
            && raw[7..369].iter().fold(0u16, |a,&b| a.wrapping_add(b as u16))
                == u16::from_le_bytes([raw[369],raw[370]])
    }

    fn standby(raw: &[u8]) -> bool {
        if !Self::valid(raw) { return false; }
        let text = protocol::lcd_text(&raw[9..329]).to_ascii_uppercase();
        text.contains("EXPERT 2K-FA") && text.contains("STANDBY")
            && text.contains("BAND") && text.contains("SWR") && !text.contains("SHUTDOWN")
    }

    fn accept(&mut self, now: Instant, raw: &[u8]) {
        let Some(sent) = self.request.take() else { return };
        if now.saturating_duration_since(sent) > Duration::from_millis(750)
            || !Self::standby(raw) { return; }
        if let Some(first) = self.sample {
            let age = now.saturating_duration_since(first);
            if age < Duration::from_millis(300) { return; }
            self.confirmed = age <= Duration::from_secs(4);
        }
        self.sample = Some(now);
    }
}

struct Amp {
    boot_lcd: BootLcd,
    shutdown: Option<Shutdown>,
    // A queued wake requires two distinct polls on the new session.
    confirming_boot: bool,
    unconfirmed: bool,
    boot_sample: Option<Instant>,
    cfg: Config,
    cfg_path: PathBuf,
    out: Arc<Out>,
    host: Host,
    port: Option<Box<dyn serialport::SerialPort>>,
    port_open: bool,
    port_error: String,
    /// What to do about port_error, when we can tell (permissions, port in use).
    port_hint: String,
    reopen_at: Option<Instant>,
    /// When the port was opened, until an amp answers on it (see connecting).
    opened_at: Option<Instant>,
    /// "connecting" as last sent to the clients.
    connecting_sent: bool,
    power_sent: &'static str,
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
    /// The radio's drive limit in %, while the amp shows it after an arrow key (FLEX-RADIO CAT).
    drive_limit: Option<u8>,
    /// The home screen shows CAT ERROR (from LCD frames or a settings job), until a home screen
    /// without it is seen. Settings jobs refuse to start meanwhile; the clients retry after it.
    cat_error: bool,
    cat_error_logged: Option<Instant>,
    next_watchdog: Instant,
    /// Last status message sent: one is resent every REFRESH even without a change, so the
    /// clients' link counters (stats) stay current while the amp sits idle.
    last_broadcast: Instant,
    /// Current run of failed writes: (count, since). Logged at the start and the end only.
    write_fail_run: Option<(u64, Instant)>,
    /// Talking the original 1K-FA's protocol (9600 baud, binary STATUS) instead of the newer one.
    one_k: bool,
    /// The protocol an amp last answered on (`one_k`), from ampProtocol; None ("auto") until one
    /// has. While no amp answers, the other one is tried too, in the gaps (see timed_out).
    known: Option<bool>,
    /// The last unanswered request on the home protocol was followed by a try on the other.
    tried_other: bool,
    /// DTR is up since POWER ON and keeps a second-series 1K-FA on: until SWITCH OFF, the port
    /// closes, or nothing answers.
    dtr_held: bool,
    /// Until when an amp switched on by POWER ON is expected to answer.
    power_on_until: Option<Instant>,
    /// When to try the other type's power-on sequence, if the amp hasn't answered by then.
    power_retry: Option<Instant>,
    /// That second try is under way: listen on both protocols.
    power_retrying: bool,
    /// Each protocol's first auto try is logged; later rounds (amp off) are not.
    auto_logged: [bool; 2],
    /// The amp's temperature unit ('C'/'F') guessed from the first reading since it came online.
    temp_guess: Option<char>,
    /// Opens the serial port (a simulated amp in the tests).
    clock: crate::lab::Clock,
    opener: Opener,
    /// After a dashboard OPERATE from STANDBY: see check_operate.
    operate_watch: Option<OperateWatch>,
    /// How long OPERATE gets to show in STATUS, and how long DISPLAY gets to close a menu.
    operate_wait: Duration,
    menu_exit_wait: Duration,
    /// From the latest LCD frame: a SET menu page is open. Cleared before each check.
    lcd_menu: Option<bool>,
    /// The running or last fine-tuning, as sent to the dashboards.
    fine_tune: Option<Value>,
    fine_before: finetune::Before,
    /// Firmware found on SYSTEM INFO by the settings engine; read once per amp (see settings).
    menu_firmware: Option<(String, crate::menu::jobs::Ident)>,
    /// Latest alarm or trip (see AlarmEvent); sent to the clients with every status.
    alarm_event: Option<AlarmEvent>,
    /// The amp left OPERATE by itself: polling fast and reading the screen until then.
    trip_until: Option<Instant>,
    /// The event a trip replaced, put back if the "trip" turns out to be a tune.
    trip_prev: Option<Option<AlarmEvent>>,
    /// OPERATE, TUNE or OFF was sent: leaving OPERATE before then is not a trip.
    mode_cmd_until: Option<Instant>,
    /// When each warning letter was last logged (see WARN_LOG_QUIET).
    warn_logged: Vec<(String, Instant)>,
    /// `at` of the event the last trip capture went to.
    trip_event_at: u64,
    /// The tune in progress (TUNE LED on), for its log lines.
    tune_run: Option<TuneRun>,
    /// When a client last sent TUNE: tells a dashboard tune from a front-panel or KTerm one.
    tune_cmd_at: Option<Instant>,
    /// When the amp last came online (see STARTUP_GRACE).
    online_at: Option<Instant>,
}

/// Stuck-in-menu failsafe. While one of the amp's menus (SET) or info pages (CAT) is open, it
/// ignores OPERATE; a DISPLAY press closes them (and in STANDBY only flips the display page).
#[derive(Clone, Copy, Debug, PartialEq)]
enum OperateWatch {
    /// OPERATE queued; STATUS should show OPERATE by then.
    Waiting(Instant),
    /// Still STANDBY: an LCD frame was asked for, to see whether a menu is open (newer models).
    Checking(Instant),
    /// DISPLAY queued to close a menu; OPERATE goes again at this time.
    Display(Instant),
    /// OPERATE resent; if STATUS still shows STANDBY by then, give up and tell the clients.
    Retried(Instant),
}

/// The latest amp alarm, or the amp leaving OPERATE by itself (a protection trip), kept until a
/// newer one replaces it: an alarm can flash and clear between two looks at the dashboard.
#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AlarmEvent {
    /// When it happened (epoch ms); also identifies the event for the clients.
    pub at: u64,
    /// "alarm" (the amp reported an alarm) or "trip" (it left OPERATE with no alarm reported).
    pub kind: &'static str,
    /// Alarm letter, "" for a trip.
    pub code: String,
    pub text: String,
    /// Warnings the amp reported around it.
    pub warnings: Vec<String>,
    /// Text on the amp's screen just after it left OPERATE (newer models; not the 1K-FA).
    pub screen: Vec<String>,
    /// The message the amp showed above its mode line (e.g. "CAT ERROR"), "" if none was seen.
    pub message: String,
}

impl AlarmEvent {
    fn new(kind: &'static str, code: &str, text: &str) -> Self {
        Self { at: epoch_ms(), kind, code: code.into(), text: text.into(), warnings: Vec::new(), screen: Vec::new(), message: String::new() }
    }
}

/// After the amp leaves OPERATE by itself: how long STATUS is polled fast and the screen read.
const TRIP_CAPTURE: Duration = Duration::from_millis(3000);
/// An alarm this recent when the amp leaves OPERATE is taken as the cause of the trip.
const TRIP_CAUSE_WINDOW: u64 = 3000;
/// Screen texts kept per event, and the longest kept.
const SCREEN_LINES: usize = 4;
const SCREEN_CHARS: usize = 160;
/// After the amp comes online it may leave OPERATE while its CAT link to the radio settles
/// ("CAT ERROR" at power-on): logged, not treated as a trip, for this long.
const STARTUP_GRACE: Duration = Duration::from_secs(30);
/// While the amp shows CAT ERROR, its screen is read for this long after each sighting, so the
/// clients learn when it clears (even with followTuneLedInStandby off).
const CAT_ERROR_WATCH_MS: u64 = 3000;
/// After an arrow key the screen is read this long: with a FLEX-RADIO CAT the amp shows the
/// radio's drive limit for about 3 s.
const DRIVE_WATCH_MS: u64 = 4500;
/// The same warning isn't logged again within this time (an SWR warning can flicker each poll).
const WARN_LOG_QUIET: Duration = Duration::from_secs(10);

/// LCD text (`lcd_text`) of the normal screen: it has the mode line ("Standby" / "Operate").
fn is_home_text(text: &str) -> bool {
    text.split(" / ").map(str::trim).any(|r| r.eq_ignore_ascii_case("standby") || r.eq_ignore_ascii_case("operate"))
}

/// The message on the amp's normal screen, from LCD text (`lcd_text`): the runs above the mode
/// line ("Standby" / "Operate"), less the usual title ("EXPERT 1.3K-FA / Solid State / Fully
/// Automatic"). "CAT ERROR / Standby / BAND ..." gives "CAT ERROR"; a menu page gives "".
fn screen_message(text: &str) -> String {
    let runs: Vec<&str> = text.split(" / ").map(str::trim).collect();
    let Some(mode) = runs.iter().position(|r| r.eq_ignore_ascii_case("standby") || r.eq_ignore_ascii_case("operate")) else {
        return String::new();
    };
    runs[..mode]
        .iter()
        .filter(|r| !(r.starts_with("EXPERT") || r.eq_ignore_ascii_case("solid state") || r.eq_ignore_ascii_case("fully automatic")))
        .copied()
        .collect::<Vec<_>>()
        .join(" / ")
}

/// The alarm on the amp's SYSTEM WARNING page, from LCD text (`lcd_text`), without the input:
/// "SYSTEM WARNING / IN1: INPUT OVERDRIVING / DISPLAY / :QUIT" gives "INPUT OVERDRIVING". Empty
/// for any other screen, and until the page's last row is drawn.
fn alarm_page(text: &str) -> String {
    let runs: Vec<&str> = text.split(" / ").map(str::trim).collect();
    let (Some(top), Some(end)) = (runs.iter().position(|r| *r == "SYSTEM WARNING"), runs.iter().position(|r| r.starts_with("DISPLAY"))) else {
        return String::new();
    };
    let msg = runs.get(top + 1..end).unwrap_or_default().join(" / ");
    ["IN1:", "IN2:"].iter().find_map(|p| msg.strip_prefix(p)).unwrap_or(&msg).trim().to_string()
}

/// A tune in progress, from TUNE LED on to off.
struct TuneRun {
    since: Instant,
    /// The amp transmitted (a carrier arrived), with power, with warning W (tuning with no power).
    tx: bool,
    rf: bool,
    no_power: bool,
    /// Latest SWR at the ATU and the antenna while transmitting.
    swr: (f64, f64),
}

type Opener = fn(&str, u32, &mut crate::lab::Clock) -> serialport::Result<Box<dyn serialport::SerialPort>>;

fn open_serial(path: &str, baud: u32, clock: &mut crate::lab::Clock) -> serialport::Result<Box<dyn serialport::SerialPort>> {
    if path == "LAB" { return crate::lab::open(baud, clock); }
    if crate::simamp::is_sim(path) {
        return crate::simamp::open(path);
    }
    if crate::d2xx::serial_of(path).is_some() {
        return crate::d2xx::open(path, baud);
    }
    serialport::new(path, baud).timeout(Duration::from_millis(10)).open()
}

/// After POWER ON: how long to poll at POWER_ON_POLL_MS, on the amp's own protocol only. It
/// answers about 1-5 s after the start of the pulse.
const POWER_ON_WAIT: Duration = Duration::from_secs(10);
const POWER_ON_POLL_MS: u64 = 250;
/// No answer this long after the start of POWER ON's lines sequence: try the other amp type's.
const POWER_RETRY_AFTER: Duration = Duration::from_millis(9000);

/// The control lines (time, DTR, RTS) that switch an amp on, as SPE's own programs drive them.
/// Newer models: Term's sequence. 1K-FA (Expert Console): DTR alone. The first series wants a
/// 200 ms pulse; for the second, DTR is the power switch (off for 500 ms = amp off), so it stays
/// up after the last step: see `dtr_held`. `first_series` only when a STATUS said so.
fn power_on_steps(one_k: bool, first_series: bool, t: Instant) -> Vec<(Instant, bool, bool)> {
    let at = |ms| t + Duration::from_millis(ms);
    match (one_k, first_series) {
        (false, _) => vec![(t, true, false), (t, false, true), (at(1000), true, false), (at(3000), false, false)],
        (true, true) => vec![(t, true, false), (at(200), false, false)],
        (true, false) => vec![(t, true, false)],
    }
}

/// An amp we hold on with DTR that has been silent this long is gone (mains off): let go of DTR,
/// so it doesn't start by itself when the mains return, and look for other amps again.
const HOLD_SILENT: Duration = Duration::from_secs(30);

/// How long after opening the port the clients show CONNECTING while no amp answers; then they
/// show it as switched off (the search goes on either way).
const CONNECT_WAIT: Duration = Duration::from_secs(5);

const REFRESH: Duration = Duration::from_secs(5);

impl Amp {
    fn new(cfg: Config, cfg_path: PathBuf, out: Arc<Out>, host: Host) -> Self {
        Self {
            cfg_path,
            out,
            host,
            port: None,
            port_open: false,
            port_error: String::new(),
            port_hint: String::new(),
            reopen_at: None,
            opened_at: None,
            connecting_sent: false,
            power_sent: "",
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
            boot_lcd: BootLcd::default(),
            shutdown: None,
            confirming_boot: false,
            unconfirmed: false,
            boot_sample: None,
            power_steps: VecDeque::new(),
            dtr_held: false,
            tune_led: None,
            lcd_until: None,
            lcd_at: None,
            drive_limit: None,
            cat_error: false,
            cat_error_logged: None,
            next_watchdog: Instant::now(),
            last_broadcast: Instant::now(),
            write_fail_run: None,
            one_k: cfg_proto(&cfg) == Some(true),
            known: cfg_proto(&cfg),
            tried_other: false,
            power_on_until: None,
            power_retry: None,
            power_retrying: false,
            auto_logged: [false; 2],
            temp_guess: None,
            clock: Default::default(),
            opener: open_serial,
            operate_watch: None,
            operate_wait: Duration::from_millis(2500),
            menu_exit_wait: Duration::from_millis(800),
            lcd_menu: None,
            fine_tune: None,
            fine_before: Default::default(),
            menu_firmware: None,
            alarm_event: None,
            trip_until: None,
            trip_prev: None,
            mode_cmd_until: None,
            warn_logged: Vec::new(),
            trip_event_at: 0,
            tune_run: None,
            tune_cmd_at: None,
            online_at: None,
            cfg,
        }
    }

    fn baud_of(&self, one_k: bool) -> u32 {
        if one_k { proto1k::BAUD } else { self.cfg.baud_rate }
    }

    /// The protocol to listen on: the last amp's, or the newer models' until one has answered.
    /// `one_k` differs from it only for the short tries on the other one.
    fn home(&self) -> bool {
        self.known.unwrap_or(false)
    }

    fn baud(&self) -> u32 {
        self.baud_of(self.one_k)
    }

    fn proto_name(&self) -> &'static str {
        proto_name(self.one_k)
    }

    fn run(mut self, rx: Receiver<Ctl>) {
        if self.cfg.port_released {
            log!("{} is released (portReleased in the settings): not opening it until a dashboard connects it again", self.cfg.serial_port);
        }
        self.broadcast_status();
        let mut buf = [0u8; 1024];
        loop {
            loop {
                let c = match rx.try_recv() {
                    Ok(c) => c,
                    Err(std::sync::mpsc::TryRecvError::Empty) => break,
                    // Every sender is gone: stop, closing the port.
                    Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                        self.release_lines();
                        return;
                    }
                };
                match c {
                    Ctl::Cmd(name, r) => {
                        let v = reply(self.run_command(&name));
                        let _ = r.send(v);
                    }
                    Ctl::SwitchPort(path, r) => {
                        let v = port_reply(self.switch_port(&path));
                        let _ = r.send(v);
                    }
                    Ctl::ReleasePort(on, r) => {
                        let v = port_reply(Ok(self.release_port(on)));
                        let _ = r.send(v);
                    }
                    Ctl::TempUnit(unit, r) => {
                        let v = reply(self.set_temp_unit(&unit));
                        let _ = r.send(v);
                    }
                    Ctl::Settings(req, r) => {
                        let v = self.settings(req);
                        let _ = r.send(v);
                    }
                    Ctl::FineTune(req, r) => self.fine_tune(req, r, &rx),
                }
            }
            self.tick(&mut buf);
        }
    }

    /// One turn of the loop: open the port if due, read what arrived (blocking for up to the
    /// port timeout, 10 ms), run the timers.
    fn tick(&mut self, buf: &mut [u8]) {
        let now = Instant::now();
        if self.port.is_none() {
            if !self.cfg.port_released && self.reopen_at.is_none_or(|t| now >= t) {
                self.open_port();
            } else {
                std::thread::sleep(Duration::from_millis(20));
            }
            return;
        }
        let res = self.port.as_mut().unwrap().read(buf);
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
                return;
            }
        }
        self.timers(Instant::now());
    }

    // ---------- port ----------

    fn open_port(&mut self) {
        let path = self.cfg.serial_port.clone();
        self.clock = Default::default();
        match (self.opener)(&path, self.baud(), &mut self.clock) {
            Err(e) => {
                // Retried every 3 s: logged once per new error, not on every retry.
                if e.description != self.port_error {
                    self.port_hint = open_hint(&path, &e.description, self.host.service);
                    let hint = if self.port_hint.is_empty() { String::new() } else { format!(". {}", self.port_hint) };
                    log!("cannot open {path}: {} (retrying every 3 s){hint}", e.description);
                    self.port_error = e.description;
                    self.broadcast_status();
                }
                self.port_open = false;
                self.reopen_at = Some(Instant::now() + Duration::from_secs(3));
            }
            Ok(mut p) => {
                // The OS may raise DTR on open; lower DTR/RTS so we never hold the amp on
                // (a held line makes it refuse SWITCH OFF with warning R).
                // Clear RTS first. Dropping DTR while RTS is asserted can wake FA.
                let _ = p.write_request_to_send(false);
                let _ = p.write_data_terminal_ready(false);
                self.port = Some(p);
                self.port_open = true;
                self.opened_at = Some(Instant::now());
                self.port_error.clear();
                self.port_hint.clear();
                log!("opened {path} @ {} ({}{})", self.baud(), self.proto_name(), if self.known.is_none() { ", detecting" } else { "" });
                if self.cfg.disable_rcu_on_connect {
                    self.write(&protocol::packet(protocol::RCU_OFF));
                }
                self.broadcast_status();
                self.schedule_poll(Some(50));
            }
        }
    }

    fn forget_power(&mut self) {
        self.boot_lcd = BootLcd::default();
        self.unconfirmed = false;
        self.shutdown = None;
        self.confirming_boot = false;
        self.boot_sample = None;
        self.off_watch_until = None;
        self.power_steps.clear();
        self.power_retry = None;
        self.power_on_until = None;
        self.queue.retain(|(_, name)| name != "switch_off");
    }

    fn closed(&mut self) {
        self.forget_power();
        log!("serial closed");
        if self.clock.active() {
            // A replacement rig starts a different timeline. Never replay old keys or edges.
            self.close_port();
            self.clock = Default::default();
        }
        self.port = None;
        self.dtr_held = false;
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

    /// Switch to another serial port and remember it in the settings file. The switch works even
    /// when it can't be saved: then this returns a warning for the user.
    fn switch_port(&mut self, path: &str) -> Result<Option<String>, String> {
        let valid = {
            let up = path.to_ascii_uppercase();
            (up.starts_with("COM") && (4..=6).contains(&path.len()) && path[3..].bytes().all(|b| b.is_ascii_digit()))
                || (path.starts_with("/dev/")
                    && path.len() > 5
                    && path[5..].bytes().all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b)))
                || crate::d2xx::serial_of(path).is_some()
        };
        if !valid {
            return Err("invalid port name".into());
        }
        if path == self.cfg.serial_port {
            if self.port_open {
                return Ok(None);
            }
            if self.cfg.port_released {
                return Ok(self.release_port(false));
            }
        }
        log!("switching serial port {} -> {path}", self.cfg.serial_port);
        self.close_port();
        self.cfg.serial_port = path.to_string();
        let unsaved = self.port_saved(config::save_serial_port(&self.cfg_path, path));
        let unsaved = self.set_released(false).or(unsaved);
        self.broadcast_status();
        // give the OS a moment to release the old handle
        self.reopen_at = Some(Instant::now() + Duration::from_millis(300));
        Ok(unsaved)
    }

    /// Release the port so another program can use it (`on`), or connect to it again. Returns a
    /// warning for the user when that couldn't be saved.
    fn release_port(&mut self, on: bool) -> Option<String> {
        if on == self.cfg.port_released {
            return None;
        }
        let path = &self.cfg.serial_port;
        if on {
            log!("releasing {path}: it stays closed until a dashboard connects it again");
            self.close_port();
        } else {
            log!("connecting {path} again");
        }
        let unsaved = self.set_released(on);
        self.reopen_at = None;
        self.broadcast_status();
        unsaved
    }

    /// Remembered in the settings file, so a restart doesn't take the port back.
    fn set_released(&mut self, on: bool) -> Option<String> {
        if on == self.cfg.port_released {
            return None;
        }
        self.cfg.port_released = on;
        self.port_saved(config::save_port_released(&self.cfg_path, on))
    }

    /// Logs a port choice that couldn't be saved, and words it for the user.
    fn port_saved(&self, saved: Result<(), String>) -> Option<String> {
        let e = saved.err()?;
        log!("could not save the settings file: {e}");
        Some(format!("Port choice not saved, so it will be lost at the next start: {e}"))
    }

    /// POWER ON is using the control lines: the port's speed must not change now, as that can
    /// reset them.
    fn lines_busy(&self) -> bool {
        self.dtr_held || !self.power_steps.is_empty()
    }

    /// End a power-on sequence that is still running, or let go of a held DTR.
    fn release_lines(&mut self) {
        if !self.lines_busy() {
            return;
        }
        self.power_steps.clear();
        self.dtr_held = false;
        if let Some(p) = self.port.as_mut() {
            // Clear RTS first. Dropping DTR while RTS is asserted can wake FA.
            let _ = p.write_request_to_send(false);
            let _ = p.write_data_terminal_ready(false);
        }
    }

    /// Close the port on request and forget everything about the amp on it.
    fn close_port(&mut self) {
        self.release_lines();
        self.forget_power();
        self.power_on_until = None;
        self.power_retry = None;
        self.operate_watch = None;
        self.off_watch_until = None;
        // The amp may come back with other firmware (an update by the other program).
        self.menu_firmware = None;
        self.port = None; // closes it
        self.write_fail_run = None;
        self.pending = None;
        self.poll_at = None;
        self.queue.clear();
        self.parser.clear();
        self.port_open = false;
        self.boot_lcd = BootLcd::default();
        self.online = false;
        self.status = None;
        self.last_seen = 0;
        self.last_seen_at = None;
        self.port_error.clear();
        self.port_hint.clear();
        self.tune_led = None;
        self.lcd_until = None;
        self.lcd_at = None;
        self.drive_limit = None;
        self.cat_error = false;
    }

    /// Trying to reach the amp: the port is about to be opened, was opened a moment ago or POWER
    /// ON was just sent, and nothing has answered yet.
    fn connecting(&self) -> bool {
        if self.cfg.port_released || self.online || self.boot_lcd.confirmed {
            return false;
        }
        if !self.port_open {
            return self.port_error.is_empty();
        }
        self.opened_at.is_some_and(|t| t.elapsed() < CONNECT_WAIT) || self.power_on_until.is_some_and(|t| self.clock.now() < t)
    }

    /// Why the port isn't open, for a refused key.
    fn not_open(&self) -> String {
        if self.cfg.port_released { "not connected: pick the amp's port first" } else { "serial port not open" }.into()
    }

    /// tempUnit from the settings: "auto", "C" or "F".
    fn cfg_temp_unit(&self) -> &'static str {
        config::temp_unit_setting(&self.cfg.temp_unit).unwrap_or("auto")
    }

    /// The unit the amp's temperatures are in: the setting, else the guess (None: no reading yet).
    fn temp_unit(&self) -> Option<char> {
        match self.cfg_temp_unit() {
            "C" => Some('C'),
            "F" => Some('F'),
            _ => self.temp_guess,
        }
    }

    /// Change the temperature unit setting and remember it in the settings file.
    fn set_temp_unit(&mut self, unit: &str) -> Result<(), String> {
        let u = config::temp_unit_setting(unit).ok_or("temperature unit must be auto, C or F")?;
        if u != self.cfg_temp_unit() {
            log!("temperature unit setting: {u}");
            self.cfg.temp_unit = u.into();
            if let Err(e) = config::save_temp_unit(&self.cfg_path, u) {
                log!("could not save the settings file: {e}");
            }
        }
        self.broadcast_status();
        Ok(())
    }

    // ---------- requests ----------

    fn interval(&self) -> u64 {
        let p = &self.cfg.poll_ms;
        match &self.status {
            _ if !self.online && self.power_on_until.is_some_and(|t| self.clock.now() < t) => POWER_ON_POLL_MS.min(p.offline),
            // Twice per interval: every second request also tries the other protocol.
            _ if !self.online => (p.offline / 2).max(1),
            _ if self.trip_until.is_some() => p.tx,
            Some(s) if s.tx => p.tx,
            Some(s) if s.operate => p.operate,
            _ => p.standby,
        }
    }

    fn schedule_poll(&mut self, ms: Option<u64>) {
        let ms = ms.unwrap_or_else(|| self.interval());
        self.poll_at = Some(self.clock.now() + Duration::from_millis(ms));
    }

    /// Send the next request: queued keys take priority over STATUS polls.
    fn next(&mut self) {
        self.poll_at = None;
        if !self.port_open || self.pending.is_some() {
            return;
        }
        if self.last_seen_at.is_some_and(|t| self.clock.now().saturating_duration_since(t) > Duration::from_millis(crate::lab::offline_after(&self.cfg.serial_port, self.cfg.offline_after_ms))) {
            self.set_offline();
        }
        let now = self.clock.now();
        let fallback = (self.confirming_boot || (self.known == Some(false) && !self.online && !self.power_retrying))
            && self.boot_sample.is_none()
            && self.power_on_until.is_some_and(|d| d > now && d.saturating_duration_since(now) <= Duration::from_secs(5));
        let check_refusal = self.shutdown.as_ref().is_some_and(|s| s.lcd_guard &&
            s.sent.is_some_and(|t| now.saturating_duration_since(t) >= Duration::from_millis(400)));
        if (fallback || check_refusal || self.boot_lcd.confirmed) && self.queue.is_empty() && !self.one_k
            && self.boot_lcd.request.is_none_or(|t| now.saturating_duration_since(t) >= Duration::from_millis(750))
            && self.boot_lcd.sample.is_none_or(|t| now.saturating_duration_since(t) >= Duration::from_millis(500)) {
            if self.write(&protocol::packet(protocol::RCU_ON)) {
                self.boot_lcd.request = Some(now);
                self.schedule_poll(Some(800));
                return;
            }
        }
        // Keys are for the home protocol: they wait for a try on the other one to end.
        let key = if self.one_k == self.home() { self.queue.pop_front() } else { None };
        let (kind, code, name) = match key {
            Some((code, name)) => (Kind::Cmd, code, name),
            None => (Kind::Status, if self.one_k { proto1k::POLL } else { protocol::STATUS }, "status".to_string()),
        };
        let now = Instant::now();
        self.send(Pending { kind, code, name, tries: 0, sent_at: now, deadline: now });
    }

    fn send(&mut self, mut req: Pending) {
        if req.name == "switch_off" {
            let now = self.clock.now();
            if let Some(shutdown) = &mut self.shutdown {
                shutdown.sent = Some(now);
            }
            self.off_watch_until = Some(now + Duration::from_millis(2500));
        }
        req.tries += 1;
        req.sent_at = Instant::now();
        let t = if req.kind == Kind::Cmd { self.cfg.cmd_ack_timeout_ms } else { self.cfg.response_timeout_ms };
        let t = crate::lab::timeout(&self.cfg.serial_port, t, req.kind == Kind::Cmd);
        req.deadline = self.clock.at(req.sent_at) + Duration::from_millis(t);
        let written = if self.one_k && req.kind == Kind::Cmd {
            self.write(&proto1k::key_packet(req.code))
        } else {
            self.write(&protocol::packet(req.code))
        };
        if !written && req.name == "switch_off" {
            self.shutdown = None;
            self.off_watch_until = None;
            self.schedule_poll(None);
            self.broadcast_status();
            self.send_all(json!({"type":"cmd","cmd":"switch_off","ok":false,
                "error":"OFF write failed. Pending wake cancelled."}));
            return;
        }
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
        if self.shutdown.is_some() && self.queue.is_empty() {
            return self.schedule_poll(Some(250));
        }
        // Missed reply (the amp drops some requests while streaming LCD frames): retry quickly.
        // Not while it's offline (off): the next poll comes soon enough, and a missed reply
        // then says nothing about the link.
        if !self.online {
            // Every second request without an answer is followed at once by one on the other
            // protocol, then back: the home protocol is never kept waiting, and a different
            // amp is found about as fast. Not during a power-on: changing the speed could
            // disturb its control lines, and the amp's own protocol should catch the start.
            if self.one_k != self.home() {
                if self.lines_busy() {
                    return self.schedule_poll(None); // the other type's power-on (see timers)
                }
                self.switch_protocol();
                return self.schedule_poll(if self.queue.is_empty() { None } else { Some(0) });
            }
            // Some early 2K boards answer LCD requests but never send STATUS.
            // Probe only after a failed STATUS, without delaying protocol selection indefinitely.
            let now = self.clock.now();
            if !self.one_k && !self.home() && self.queue.is_empty() && !self.lines_busy()
                && self.power_on_until.is_none() && !self.boot_lcd.confirmed
                && self.boot_lcd.request.is_none_or(|t| now.saturating_duration_since(t) >= Duration::from_secs(3))
                && self.boot_lcd.sample.is_none_or(|t| now.saturating_duration_since(t) >= Duration::from_millis(300))
                && self.write(&protocol::packet(protocol::RCU_ON)) {
                self.boot_lcd.request = Some(now);
                self.schedule_poll(Some(800));
                return;
            }
            let sampling = self.boot_lcd.sample.is_some_and(|t|
                now.saturating_duration_since(t) < Duration::from_secs(4));
            let starting = sampling || self.boot_lcd.confirmed || self.confirming_boot || ((self.clock.active() || self.known.is_some())
                && !self.power_retrying && self.power_on_until.is_some_and(|t| self.clock.now() < t));
            self.tried_other = !self.tried_other && !starting && !self.lines_busy();
            if self.tried_other {
                self.switch_protocol();
                return self.schedule_poll(Some(20));
            }
            return self.schedule_poll(None);
        }
        self.stats.missed += 1;
        if req.tries < self.cfg.max_retries + 1 {
            return self.send(req);
        }
        self.schedule_poll(None);
    }

    fn run_command(&mut self, name: &str) -> Result<(), String> {
        if let Some(off) = &mut self.shutdown {
            match name {
                "power_on" => off.wake = true,
                "switch_off" | "cancel_power_on" => off.wake = false,
                _ => return Err("Wait for shutdown to finish".into()),
            }
            self.broadcast_status();
            return Ok(());
        }
        if self.boot_lcd.confirmed && name != "switch_off" {
            return Err("LCD only. No live STATUS telemetry.".into());
        }
        if name == "cancel_power_on" {
            return Err("No queued power-on request".into());
        }
        if self.confirming_boot {
            return if name == "power_on" { Ok(()) } else { Err("Waiting for startup confirmation".into()) };
        }
        if name == "power_on" {
            // A front-panel OFF may first become visible as a loss of replies.
            if self.port_open && !self.online && !self.home() && self.last_seen_at.is_some_and(
                |t| self.clock.now().saturating_duration_since(t) < OFF_QUIET) {
                self.begin_shutdown(self.last_seen_at);
                self.shutdown.as_mut().unwrap().wake = true;
                self.broadcast_status();
                return Ok(());
            }
            return self.power_on();
        }
        // The amp's menus aren't shown by the dashboards, and while one is open the amp ignores
        // OPERATE and the other keys, so clients may not open them (older clients still offer them).
        if matches!(name, "set" | "cat") {
            return Err(format!(
                "{} is not available: the amp's menus aren't supported here (use SPE's Term software)",
                name.to_uppercase()
            ));
        }
        let code = if self.home() { proto1k::key_code(name) } else { protocol::key_code(name) };
        let Some(code) = code else {
            return Err(if self.home() && protocol::key_code(name).is_some() {
                format!("{name} is not available on the 1K-FA")
            } else {
                format!("unknown command {name}")
            });
        };
        if !self.port_open {
            return Err(self.not_open());
        }
        log!("cmd {name}");
        self.queue.push_back((code, name.to_string()));
        // The amp leaving OPERATE after these is expected (a tune runs in STANDBY), not a trip.
        let quiet = match name {
            "operate" | "switch_off" => Some(5),
            "tune" => Some(20),
            _ => None,
        };
        if let Some(s) = quiet {
            self.mode_cmd_until = Some(Instant::now() + Duration::from_secs(s));
        }
        if name == "operate" {
            let standby = self.status.as_ref().is_some_and(|s| !s.operate);
            self.operate_watch = standby.then(|| OperateWatch::Waiting(Instant::now() + self.operate_wait));
        }
        if name == "tune" {
            self.tune_cmd_at = Some(Instant::now());
            self.watch_lcd(4000);
        }
        if name == "left" || name == "right" {
            self.watch_lcd(DRIVE_WATCH_MS);
        }
        // OFF is refused while something holds power on (warning R), e.g. KTerm or a remote controller.
        if name == "switch_off" {
            // Holding DTR since POWER ON: the amp would refuse to switch off.
            self.release_lines();
            if !self.home() {
                self.begin_shutdown(None);
            }
        }
        if self.pending.is_none() {
            self.schedule_poll(Some(0)); // otherwise sent as soon as the current reply arrives
        }
        Ok(())
    }

    /// Power ON: no serial command exists; pulse the port's control lines (the sequence KTerm
    /// uses), then release both so nothing holds the amp on. The amp answers ~1-3 s later.
    /// Only a second-series 1K-FA needs DTR held to stay on.
    fn power_on(&mut self) -> Result<(), String> {
        if !self.port_open {
            return Err(self.not_open());
        }
        if self.online {
            return Err("amplifier is already on".into());
        }
        if self.lines_busy() {
            return Ok(());
        }
        self.boot_lcd = BootLcd::default();
        self.unconfirmed = false;
        log!("cmd power_on (DTR/RTS sequence for the {})", proto_name(self.home()));
        // The amp is about to answer: poll fast, on its own protocol.
        if self.one_k != self.home() {
            self.switch_protocol();
        }
        // Both Startup Lab targets use FA. Slow guest startup can exceed the
        // physical retry deadline, so don't pulse the legacy 1K lines in LAB.
        let lab = self.cfg.serial_port == "LAB";
        self.power_on_until = Some(self.clock.now() + POWER_ON_WAIT);
        if self.pending.is_none() {
            self.schedule_poll(None);
        }
        let t = Instant::now();
        self.power_steps.extend(power_on_steps(self.home(), self.first_series(), self.clock.at(t)));
        self.power_retry = (!lab).then_some(t + POWER_RETRY_AFTER);
        self.power_retrying = false;
        Ok(())
    }

    /// The last amp seen was a first-series 1K-FA (STATUS code 0x80).
    fn first_series(&self) -> bool {
        self.home() && self.status.as_ref().is_some_and(|s| s.raw.starts_with("80"))
    }

    /// POWER ON got no answer: the amp may be of the other type (swapped while off, or never seen
    /// yet), which needs another sequence.
    fn power_on_other(&mut self, now: Instant) {
        self.boot_lcd = BootLcd::default();
        self.power_retry = None;
        if self.online || !self.port_open || !self.power_steps.is_empty() {
            return;
        }
        self.release_lines();
        // The speed first: changing it can reset the lines.
        if self.one_k == self.home() {
            self.switch_protocol();
        }
        if self.port.is_none() {
            return;
        }
        log!("no answer to power_on: trying the DTR/RTS sequence for the {}", self.proto_name());
        self.power_retrying = true;
        self.power_on_until = Some(now + POWER_ON_WAIT);
        self.power_steps.extend(power_on_steps(self.one_k, false, now));
        self.pending = None;
        self.schedule_poll(None);
    }

    /// Queue a key the clients may not send themselves (DISPLAY, OPERATE for the failsafe).
    fn queue_key(&mut self, name: &str) {
        let code = if self.home() { proto1k::key_code(name) } else { protocol::key_code(name) };
        if let Some(code) = code {
            self.queue.push_back((code, name.to_string()));
            if self.pending.is_none() {
                self.schedule_poll(Some(0));
            }
        }
    }

    /// The stuck-in-menu failsafe: OPERATE from a dashboard left the amp in STANDBY. If it is
    /// showing a menu (opened on the front panel or by KTerm), it ignores OPERATE: press DISPLAY
    /// once to close it, then OPERATE once more. DISPLAY is pressed only when a menu is seen (LCD
    /// frame, or the 1K-FA's display context) or the amp sends no LCD frame to check, because
    /// outside a menu it flips the display page. If OPERATE still fails, tell the clients.
    fn check_operate(&mut self, now: Instant) {
        let Some(w) = self.operate_watch else { return };
        if !self.online || !self.port_open {
            self.operate_watch = None;
            return;
        }
        let st = self.status.as_ref();
        let in_standby = st.is_some_and(|s| !s.operate);
        // 1K-FA STATUS code and display context (bytes 0 and 2): 0x1F is "WAIT" while switching to
        // OPERATE (not stuck); proto1k::in_menu knows the info and setup pages.
        let byte = |i: usize| st.filter(|_| self.one_k).and_then(|s| s.raw.split(' ').nth(i)).and_then(|h| u8::from_str_radix(h, 16).ok());
        let (code, ctx) = (byte(0).unwrap_or(0x80), byte(2));
        if ctx == Some(0x1f) {
            match w {
                OperateWatch::Waiting(_) => self.operate_watch = Some(OperateWatch::Waiting(now + self.operate_wait)),
                OperateWatch::Retried(_) => self.operate_watch = Some(OperateWatch::Retried(now + self.operate_wait)),
                _ => {}
            }
            return;
        }
        if !in_standby {
            if !matches!(w, OperateWatch::Display(_)) || self.queue.is_empty() {
                self.operate_watch = None;
            }
            return;
        }
        match w {
            OperateWatch::Waiting(t) if now >= t && self.queue.is_empty() => {
                if self.one_k {
                    if ctx.is_some_and(|c| proto1k::in_menu(code, c)) {
                        self.press_display(now, &format!("display page 0x{:02x}", ctx.unwrap()));
                    } else {
                        self.refuse_operate("no menu open");
                    }
                } else {
                    self.lcd_menu = None;
                    self.watch_lcd(1500);
                    self.operate_watch = Some(OperateWatch::Checking(now + Duration::from_millis(1500)));
                }
            }
            OperateWatch::Checking(t) => match self.lcd_menu {
                Some(true) => self.press_display(now, "LCD shows a menu"),
                Some(false) => self.refuse_operate("no menu open"),
                None if now >= t => self.press_display(now, "no LCD frame to check"),
                None => {}
            },
            OperateWatch::Display(t) if now >= t && self.queue.is_empty() && self.pending.is_none() => {
                log!("cmd operate (retry after DISPLAY)");
                self.mode_cmd_until = Some(now + Duration::from_secs(5));
                self.queue_key("operate");
                self.operate_watch = Some(OperateWatch::Retried(now + self.operate_wait));
            }
            OperateWatch::Retried(t) if now >= t && self.queue.is_empty() => {
                self.refuse_operate("also after DISPLAY");
            }
            _ => {}
        }
    }

    fn press_display(&mut self, now: Instant, why: &str) {
        log!("OPERATE ignored ({why}): pressing DISPLAY to leave the menu, then OPERATE again");
        self.queue_key("display");
        self.operate_watch = Some(OperateWatch::Display(now + self.menu_exit_wait));
    }

    fn refuse_operate(&mut self, why: &str) {
        self.operate_watch = None;
        log!("OPERATE refused: the amp stayed in STANDBY ({why})");
        self.send_all(json!({ "type": "cmd", "cmd": "operate", "ok": false,
            "error": "OPERATE refused: the amp stayed in STANDBY (check its front panel)" }));
    }

    fn set_cat_error(&mut self, on: bool) {
        if self.cat_error == on {
            return;
        }
        self.cat_error = on;
        // A CAT link that comes and goes would log every few seconds: once per WARN_LOG_QUIET.
        if self.cat_error_logged.is_none_or(|t| t.elapsed() > WARN_LOG_QUIET) {
            self.cat_error_logged = Some(Instant::now());
            log!("{}", if on { "the amp shows CAT ERROR (settings jobs wait until it clears)" } else { "CAT ERROR cleared" });
        }
        self.broadcast_status();
    }

    fn set_offline(&mut self) {
        self.cat_error = false;
        self.drive_limit = None;
        if self.online {
            if self.trip_until.is_some() {
                self.switched_off();
            }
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
    // the amp transmits in STANDBY (or always in STANDBY with followTuneLedInStandby).

    fn watch_lcd(&mut self, ms: u64) {
        if self.one_k {
            return; // the 1K-FA's STATUS carries the TUNE flag itself
        }
        let until = self.clock.now() + Duration::from_millis(ms);
        self.lcd_until = Some(self.lcd_until.map_or(until, |u| u.max(until)));
        if self.lcd_at.is_none() {
            self.lcd_at = Some(self.clock.now());
        }
    }

    fn lcd_tick(&mut self) {
        self.lcd_at = None;
        let now = self.clock.now();
        if !self.port_open || !self.online || self.lcd_until.is_none_or(|u| now > u) {
            let drive = self.drive_limit.take().is_some();
            if self.tune_led.take().is_some() || drive {
                if self.tune_run.take().is_some() {
                    log!("tune: no longer followed (the amp went offline or left STANDBY)");
                }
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

    /// The TUNE LED went on or off: log the tune and how it ended (the clients work out the same
    /// result from tuneLed and STATUS for their banners).
    fn tune_changed(&mut self, on: bool) {
        if on {
            let ours = self.tune_cmd_at.is_some_and(|t| t.elapsed() < Duration::from_secs(5));
            log!("tune armed ({}): waiting for a carrier", if ours { "TUNE from a dashboard" } else { "front panel or another program" });
            self.tune_run = Some(TuneRun { since: Instant::now(), tx: false, rf: false, no_power: false, swr: (0.0, 0.0) });
            if let Some(st) = self.status.clone() {
                self.tune_track(&st);
            }
        } else if let Some(r) = self.tune_run.take() {
            let secs = r.since.elapsed().as_secs_f32();
            if !r.tx {
                log!("tune ended after {secs:.1} s with no carrier (timed out or cancelled)");
            } else if !r.rf || r.no_power {
                log!("tune failed after {secs:.1} s: no power from the radio");
            } else {
                log!("tune ended after {secs:.1} s: SWR ATU {:.2}, ANT {:.2}", r.swr.0, r.swr.1);
            }
        }
    }

    /// While a tune runs: note the carrier and the latest SWR.
    fn tune_track(&mut self, st: &Status) {
        let Some(r) = self.tune_run.as_mut() else { return };
        if !st.tx {
            return;
        }
        if !r.tx {
            r.tx = true;
            log!("tune: carrier on, tuning");
        }
        if st.warning == "W" {
            r.no_power = true;
        }
        if st.power > 0.0 {
            r.rf = true;
            r.swr = (st.swr_atu, st.swr_ant);
        }
    }

    // ---------- incoming ----------

    /// Go to the other protocol, at its baud rate. The speed is changed on the open
    /// port: opening it again could pulse DTR, which switches a 1K-FA on.
    fn switch_protocol(&mut self) {
        self.one_k = !self.one_k;
        let i = self.one_k as usize;
        if self.known.is_none() && !self.auto_logged[i] {
            self.auto_logged[i] = true;
            log!("no answer: also trying the {} at {} baud", self.proto_name(), self.baud());
        }
        self.parser.clear();
        self.pending = None;
        self.poll_at = None;
        let baud = self.baud();
        let Some(p) = self.port.as_mut() else { return };
        if let Err(e) = p.set_baud_rate(baud) {
            log!("cannot change the port to {baud} baud: {e}; opening it again");
            self.port = None; // closes it
            self.port_open = false;
            self.reopen_at = Some(Instant::now() + Duration::from_millis(200));
            return;
        }
        let _ = p.clear(serialport::ClearBuffer::Input); // noise received at the old speed
    }

    fn on_frame(&mut self, f: Frame) {
        match f {
            Frame::Status(st) => self.on_status(st),
            Frame::Ack(code) => {
                self.stats.acks += 1;
                let one_k = self.one_k;
                if self.pending.as_ref().is_some_and(|p| p.kind == Kind::Cmd && (p.code == code || (one_k && code == proto1k::ACK))) {
                    let p = self.pending.take().unwrap();
                    let ms = p.sent_at.elapsed().as_millis() as u64;
                    self.stats.last_ack_ms = Some(ms);
                    log!("cmd {} ack in {ms} ms (try {})", p.name, p.tries);
                    self.schedule_poll(Some(self.cfg.after_cmd_ms)); // read back the effect of the key
                }
            }
            Frame::Lcd { tune_led, menu, text, raw } => {
                *self.stats.lcd_frames.get_or_insert(0) += 1;
                if self.shutdown.as_ref().is_some_and(|s| s.lcd_guard) && BootLcd::valid(&raw) {
                    if text.contains("POWER HELD BY REMOTE") {
                        self.shutdown = None;
                        self.off_watch_until = None;
                        self.boot_lcd = BootLcd::default();
                        self.unconfirmed = true;
                        self.send_all(json!({"type":"cmd","cmd":"switch_off","ok":false,
                            "error":"Power held by remote device. Pending wake cancelled."}));
                        self.broadcast_status();
                        return;
                    }
                    // A still-responsive standby screen is evidence against shutdown.
                    if text.contains("Standby") && !text.contains("SHUTDOWN") {
                        self.last_seen_at = Some(self.clock.now());
                    }
                }
                if self.boot_lcd.request.is_some() {
                    self.boot_lcd.accept(self.clock.now(), &raw);
                    if self.boot_lcd.confirmed && self.power_on_until.is_some() {
                        self.power_retry = None;
                        self.confirming_boot = false;
                        self.power_on_until = None;
                        self.broadcast_status();
                    }
                    self.schedule_poll(Some(50));
                }
                if !self.one_k && self.shutdown.is_none() && !self.confirming_boot
                    && text.contains("SHUTDOWN") {
                    self.begin_shutdown(Some(self.clock.now()));
                }
                self.lcd_menu = Some(menu);
                self.trip_screen(tune_led, &text);
                if screen_message(&text).contains("CAT ERROR") {
                    self.set_cat_error(true);
                    self.watch_lcd(CAT_ERROR_WATCH_MS);
                } else if is_home_text(&text) {
                    self.set_cat_error(false);
                }
                let drive = protocol::lcd_drive_limit(raw.get(4..).unwrap_or_default());
                if drive.is_some() {
                    self.watch_lcd(1500); // until the amp takes it off its screen
                }
                if drive != self.drive_limit {
                    self.drive_limit = drive;
                    self.broadcast_status();
                }
                if tune_led {
                    self.watch_lcd(5000); // keep watching while armed or tuning
                }
                let watching = self.lcd_until.is_some_and(|u| self.clock.now() < u);
                if watching && self.tune_led != Some(tune_led) {
                    self.tune_led = Some(tune_led);
                    self.tune_changed(tune_led);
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
        self.unconfirmed = false;
        self.boot_lcd = BootLcd::default();
        self.stats.frames += 1;
        self.last_seen = epoch_ms();
        self.last_seen_at = Some(self.clock.now());
        if self.confirming_boot {
            if !self.pending.as_ref().is_some_and(|p| p.kind == Kind::Status) { return; }
            let now = self.clock.now();
            if self.boot_sample.is_none_or(|first| now.saturating_duration_since(first) < Duration::from_millis(150)) {
                self.boot_sample.get_or_insert(now);
                self.pending = None;
                self.schedule_poll(Some(200));
                return;
            }
            self.confirming_boot = false;
            self.boot_sample = None;
        }
        if self.pending.as_ref().is_some_and(|p| p.kind == Kind::Status) {
            self.pending = None;
        } else if self.one_k && self.pending.as_ref().is_some_and(|p| p.kind == Kind::Cmd) {
            // With the console update off, the 1K-FA answers a key with STATUS, not an ACK.
            let p = self.pending.take().unwrap();
            self.stats.acks += 1;
            let ms = p.sent_at.elapsed().as_millis() as u64;
            self.stats.last_ack_ms = Some(ms);
            log!("cmd {} answered in {ms} ms (try {})", p.name, p.tries);
        }
        let is_1k = st.tune.is_some();
        if self.known != Some(is_1k) && is_1k == self.one_k {
            self.known = Some(is_1k);
            let proto = if self.one_k { "1k" } else { "fa" };
            log!("detected the {} (saved as ampProtocol \"{proto}\")", self.proto_name());
            if let Err(e) = config::save_amp_protocol(&self.cfg_path, proto) {
                log!("could not save the settings file: {e}");
            }
        }
        // The first series only needs the pulse, and stays on without DTR.
        if self.dtr_held && self.one_k && st.raw.starts_with("80") {
            self.release_lines();
        }
        self.watch_alarms(&st);
        self.tune_track(&st);
        if let Some(t) = st.tune {
            if t && self.trip_until.is_some() {
                self.not_a_trip();
            }
            if self.tune_led != Some(t) {
                self.tune_led = Some(t);
                self.tune_changed(t);
                log!("TUNE {}", if t { "on" } else { "off" });
            }
        }
        let changed = self.status.as_ref().is_none_or(|s| s.raw != st.raw) || !self.online;
        if (self.shutdown.as_ref().is_some_and(|s| s.sent.is_some()) ||
            self.off_watch_until.is_some_and(|t| self.clock.now() < t)) && st.warning == "R" {
            self.shutdown = None;
            self.broadcast_status();
            self.off_watch_until = None;
            log!("switch_off refused: power held by remote device");
            self.send_all(json!({ "type": "cmd", "cmd": "switch_off", "ok": false,
                "error": "OFF refused: power is held on by the remote controller (other amp port)" }));
        }
        if !self.online {
            self.temp_guess = None; // the amp may have been switched to the other unit meanwhile
        }
        if st.temp_unit.is_some() {
            self.temp_guess = st.temp_unit; // a second-series 1K-FA says which: nothing to guess
        } else if self.temp_guess.is_none() {
            self.temp_guess = protocol::guess_temp_unit(&st);
            if let Some(u) = self.temp_guess {
                let t = st.temp_upper.max(st.temp_lower).max(st.temp_combiner);
                let used = if self.cfg_temp_unit() == "auto" { "" } else { "; not used: tempUnit is set" };
                log!("temperature unit: °{u}, guessed from the first reading ({t}){used}");
            }
        }
        if st.operate {
            if matches!(self.operate_watch, Some(OperateWatch::Retried(_))) {
                log!("OPERATE worked after DISPLAY (the amp was in a menu)");
            }
            self.operate_watch = None;
        }
        if !self.online {
            self.online = true;
            self.opened_at = None;
            self.online_at = Some(Instant::now());
            log!("amplifier online: {} ({}){}", st.profile.name, st.model, if st.profile.known { "" } else { ", unknown model: meter scales guessed" });
        }
        if !self.one_k && !st.operate && (st.tx || self.cfg.follow_tune_led_in_standby) {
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

    fn begin_shutdown(&mut self, sent: Option<Instant>) {
        let lcd_guard = self.boot_lcd.confirmed;
        self.boot_lcd = BootLcd::default();
        self.shutdown = Some(Shutdown { sent, wake: false, lcd_guard });
        self.power_retry = None;
        self.power_on_until = None;
        self.operate_watch = None;
        self.lcd_at = None;
        self.lcd_until = None;
        self.broadcast_status();
    }

    fn power_state(&self) -> &'static str {
        if !self.port_open { return "disconnected"; }
        if let Some(off) = &self.shutdown {
            return if off.sent.is_some_and(|t| self.clock.now().saturating_duration_since(t) >= OFF_QUIET) {
                "waiting_off"
            } else { "shutting_down" };
        }
        if self.boot_lcd.confirmed { return "lcd_only"; }
        if self.unconfirmed { return "unconfirmed"; }
        if self.confirming_boot || (!self.online && self.connecting()) { return "starting"; }
        if self.online { "running" } else { "off" }
    }

    fn power_tick(&mut self, now: Instant) {
        if self.boot_lcd.confirmed && self.boot_lcd.sample.is_some_and(|t|
                now.saturating_duration_since(t) > Duration::from_secs(4)) {
            self.boot_lcd = BootLcd::default();
            self.unconfirmed = true;
        }
        if self.confirming_boot && self.power_on_until.is_some_and(|d| now >= d) {
            self.boot_lcd = BootLcd::default();
            self.confirming_boot = false;
            self.boot_sample = None;
            self.unconfirmed = true;
            self.send_all(json!({"type":"cmd","cmd":"power_on","ok":false,
                "error":"Startup could not be confirmed. Check the amplifier and other wake sources."}));
            self.broadcast_status();
        }
        let Some(off) = &self.shutdown else { return };
        let Some(sent) = off.sent else { return };
        let elapsed = now.saturating_duration_since(sent);
        let quiet = now.saturating_duration_since(self.last_seen_at.unwrap_or(sent).max(sent));
        if elapsed >= OFF_LIMIT {
            self.shutdown = None;
            self.send_all(json!({"type":"cmd","cmd":"switch_off","ok":false,
                "error":"Shutdown unconfirmed. Pending wake cancelled."}));
            self.broadcast_status();
        } else if elapsed >= OFF_GUARD && quiet >= OFF_QUIET {
            let wake = off.wake;
            self.shutdown = None;
            self.set_offline();
            self.pending = None;
            self.parser.clear();
            self.schedule_poll(Some(0));
            if wake && self.port_open && self.power_on().is_ok() {
                // Never fall back to another model's DTR pattern on a queued wake.
                self.power_retry = None;
                self.confirming_boot = true;
                self.boot_sample = None;
            }
            self.broadcast_status();
        }
    }

    fn timers(&mut self, now: Instant) {
        let device_now = self.clock.at(now);
        self.power_tick(device_now);
        while self.power_steps.front().is_some_and(|s| device_now >= s.0) {
            let (_, dtr, rts) = self.power_steps.pop_front().unwrap();
            if let Some(p) = self.port.as_mut() {
                if let Err(e) = p.write_data_terminal_ready(dtr).and_then(|_| p.write_request_to_send(rts)) {
                    log!("line set failed: {e}");
                }
            }
            if self.power_steps.is_empty() {
                self.dtr_held = dtr;
                self.schedule_poll(Some(0));
            }
        }
        if self.dtr_held && !self.online && self.power_retry.is_none() && self.power_on_until.is_none_or(|t| self.clock.at(now) >= t)
            && self.last_seen_at.is_none_or(|t| device_now.saturating_duration_since(t) >= HOLD_SILENT)
        {
            log!("no answer from the amp: releasing DTR");
            self.release_lines();
        }
        if self.power_retry.is_some_and(|t| now >= t) {
            self.power_on_other(now);
        }
        if self.pending.as_ref().is_some_and(|p| device_now >= p.deadline) {
            self.timed_out();
        }
        if self.poll_at.is_some_and(|t| device_now >= t) {
            self.next();
        }
        if self.lcd_at.is_some_and(|t| device_now >= t) {
            self.lcd_tick();
        }
        self.check_operate(now);
        // A trip is confirmed only while the amp still answers: one switched off (from Term,
        // KTerm or its front panel) also leaves OPERATE, then goes silent.
        if self.trip_until.is_some_and(|t| now >= t) {
            if !self.online {
                self.switched_off();
            } else if self.last_seen_at.is_some_and(|t| self.clock.now().saturating_duration_since(t) < Duration::from_millis(500)) {
                self.trip_done();
            }
        }
        if self.connecting() != self.connecting_sent || self.power_state() != self.power_sent {
            self.broadcast_status();
        }
        // Offline watchdog, independent of polling.
        if now >= self.next_watchdog {
            self.next_watchdog = now + Duration::from_secs(1);
            if self.online && self.last_seen_at.is_some_and(|t| self.clock.now().saturating_duration_since(t) > Duration::from_millis(crate::lab::offline_after(&self.cfg.serial_port, self.cfg.offline_after_ms))) {
                self.set_offline();
            }
            if self.last_broadcast.elapsed() >= REFRESH {
                self.broadcast_status();
            }
        }
    }

    // ---------- out ----------

    fn snapshot(&self) -> Value {
        let unit = self.temp_unit();
        // While the amp is off, its own protocol, not the one being tried at the moment.
        let shown = if self.online { self.one_k } else { self.home() };
        json!({
            "type": "status",
            "online": self.online,
            "portOpen": self.port_open,
            // Clients that don't know portReleased show the error text.
            "portError": if self.cfg.port_released { "not connected (left free for other programs)" } else { self.port_error.as_str() },
            // Closed on request (see release_port), not because of an error.
            "portReleased": self.cfg.port_released,
            // Trying to reach the amp (see connecting); false once it answers or seems to be off.
            "connecting": self.connecting(),
            "powerState": self.power_state(),
            "powerOnQueued": self.shutdown.as_ref().is_some_and(|off| off.wake),
            "portHint": self.port_hint,
            "serialPort": self.cfg.serial_port,
            "baud": self.baud_of(shown),
            "protocol": proto_name(shown),
            "lastSeen": self.last_seen,
            "status": self.status.as_ref().map(|st| {
                let mut st = st.clone();
                if unit == Some('F') {
                    st.profile = st.profile.in_fahrenheit();
                }
                st
            }),
            // "C", "F" or null (auto and no reading yet); tempUnitSetting: "auto", "C" or "F".
            "tempUnit": unit.map(String::from),
            "tempUnitSetting": self.cfg_temp_unit(),
            "stats": self.stats,
            "tuneLed": self.tune_led,
            // The amp shows CAT ERROR: settings jobs wait until it clears.
            "catError": self.cat_error,
            // % while the amp shows it (after an arrow key, FLEX-RADIO CAT only), else null.
            "driveLimit": self.drive_limit,
            "alarmEvent": self.shown_alarm_event(),
            "server": self.host.about,
            "fineTune": self.fine_tune,
            // Firmware, series and IP address from SYSTEM INFO, once a settings job has read it.
            "ampInfo": self.menu_firmware.as_ref().filter(|(m, _)| self.status.as_ref().is_some_and(|s| s.model == *m) || (self.boot_lcd.confirmed && m == "20K")).map(|(_, f)| f.json()),
        })
    }

    // ---------- alarms and trips ----------
    // STATUS carries the amp's current warning and alarm. Every new one is logged, and an alarm
    // is kept as the latest AlarmEvent. When the amp leaves OPERATE without being told to (a
    // protection trip), STATUS is polled fast for a few seconds and the screen is read, so the
    // event records what the amp reported and showed even if it was only there for a moment.

    fn watch_alarms(&mut self, st: &Status) {
        let now = Instant::now();
        let prev = self.status.as_ref().filter(|_| self.online);
        let (prev_alarm, prev_warn, prev_operate) =
            prev.map_or((String::new(), String::new(), false), |p| (p.alarm_text.clone(), p.warning_text.clone(), p.operate));
        let mut changed = false;
        if !st.alarm_text.is_empty() && st.alarm_text != prev_alarm {
            log!("amp ALARM: {} ({})", st.alarm_text, st.alarm);
            let recent = self.alarm_event.as_mut().filter(|e| self.trip_until.is_some() && e.kind == "trip");
            if let Some(e) = recent {
                // Reported just after the amp left OPERATE: the cause of this trip.
                e.kind = "alarm";
                e.code = st.alarm.clone();
                e.text = st.alarm_text.clone();
            } else {
                self.alarm_event = Some(AlarmEvent::new("alarm", &st.alarm, &st.alarm_text));
            }
            changed = true;
        } else if st.alarm_text.is_empty() && !prev_alarm.is_empty() {
            log!("amp alarm cleared");
        }
        if !st.warning_text.is_empty() && st.warning_text != prev_warn {
            self.warn_logged.retain(|(_, t)| t.elapsed() < WARN_LOG_QUIET);
            if !self.warn_logged.iter().any(|(w, _)| *w == st.warning) {
                log!("amp warning: {} ({})", st.warning_text, st.warning);
                self.warn_logged.push((st.warning.clone(), now));
            }
        }
        // Once the amp has followed OPERATE, only a second press just after it can still be on its
        // way. Any later drop to STANDBY is the amp's own.
        if st.operate && !prev_operate {
            self.mode_cmd_until = self.mode_cmd_until.map(|t| t.min(now + Duration::from_millis(1500)));
        }
        let commanded = self.mode_cmd_until.is_some_and(|t| now < t) || self.tune_led == Some(true);
        let starting = self.online_at.is_some_and(|t| now.duration_since(t) < STARTUP_GRACE);
        if prev_operate && !st.operate && !commanded && starting {
            log!("amp left OPERATE {} s after coming online: not treated as a trip (start-up)", self.online_at.map_or(0, |t| now.duration_since(t).as_secs()));
        } else if prev_operate && !st.operate && !commanded && self.trip_until.is_none() {
            // An alarm reported in the last few seconds, and not already tied to an earlier trip.
            let cause = self.alarm_event.as_ref().is_some_and(|e| {
                e.kind == "alarm" && e.at != self.trip_event_at && epoch_ms().saturating_sub(e.at) < TRIP_CAUSE_WINDOW
            });
            if cause {
                self.trip_prev = None;
            } else {
                self.trip_prev = Some(self.alarm_event.take());
                self.alarm_event = Some(AlarmEvent::new("trip", "", "Left OPERATE with no alarm reported"));
            }
            log!(
                "amp left OPERATE by itself (warning {}, alarm {}): polling fast and reading its screen for {} s",
                st.warning,
                st.alarm,
                TRIP_CAPTURE.as_secs()
            );
            self.trip_event_at = self.alarm_event.as_ref().map_or(0, |e| e.at);
            self.trip_until = Some(now + TRIP_CAPTURE);
            self.watch_lcd(TRIP_CAPTURE.as_millis() as u64);
            changed = true;
        }
        if self.trip_until.is_some() && !st.warning_text.is_empty() {
            if let Some(e) = self.alarm_event.as_mut().filter(|e| !e.warnings.contains(&st.warning_text)) {
                e.warnings.push(st.warning_text.clone());
                changed = true;
            }
        }
        if changed {
            self.broadcast_status();
        }
    }

    /// An LCD frame: while capturing a trip, keep what the screen says.
    fn trip_screen(&mut self, tune_led: bool, text: &str) {
        if self.trip_until.is_none() {
            return;
        }
        if tune_led {
            return self.not_a_trip();
        }
        // Tidy: one space between words, and no stray status-row characters ("C L") at the end.
        let t: String = text
            .split(" / ")
            .map(|r| r.split_whitespace().collect::<Vec<_>>().join(" "))
            .filter(|r| r.chars().filter(|c| !c.is_whitespace()).count() >= 3)
            .collect::<Vec<_>>()
            .join(" / ")
            .chars()
            .take(SCREEN_CHARS)
            .collect();
        if t.is_empty() {
            return;
        }
        let msg = screen_message(&t);
        let page = alarm_page(&t);
        if let Some(e) = self.alarm_event.as_mut() {
            let mut changed = false;
            // STATUS can keep reporting the first alarm until the amp is switched off, so a later
            // one of another kind (or the same again) is only on the amp's screen.
            if e.kind == "trip" && !page.is_empty() {
                log!("amp ALARM: {page} (from its screen)");
                e.kind = "alarm";
                e.text = page;
                changed = true;
            }
            if e.message.is_empty() && !msg.is_empty() {
                log!("amp screen message: {msg}");
                e.message = msg;
                changed = true;
            }
            if e.screen.len() < SCREEN_LINES && !e.screen.contains(&t) {
                e.screen.push(t);
                changed = true;
            }
            if changed {
                self.broadcast_status();
            }
        }
    }

    /// The amp left OPERATE for a tune started on its front panel: drop the trip event.
    fn not_a_trip(&mut self) {
        self.trip_until = None;
        if let Some(prev) = self.trip_prev.take() {
            self.alarm_event = prev;
            self.trip_event_at = self.alarm_event.as_ref().map_or(0, |e| e.at);
            log!("(it was a tune, not a trip)");
            self.broadcast_status();
        }
    }

    /// The event the clients see: a trip with no alarm is held back until it is confirmed (see
    /// timers), so switching the amp off doesn't flash a banner.
    fn shown_alarm_event(&self) -> Option<&AlarmEvent> {
        match &self.trip_prev {
            Some(prev) if self.trip_until.is_some() && self.alarm_event.as_ref().is_some_and(|e| e.kind == "trip") => prev.as_ref(),
            _ => self.alarm_event.as_ref(),
        }
    }

    /// The amp stopped answering during a trip capture: it was switched off, not tripped.
    fn switched_off(&mut self) {
        self.trip_until = None;
        if let Some(prev) = self.trip_prev.take() {
            if self.alarm_event.as_ref().is_some_and(|e| e.kind == "trip") {
                self.alarm_event = prev;
                // An alarm put back here isn't the cause of a later trip.
                self.trip_event_at = self.alarm_event.as_ref().map_or(0, |e| e.at);
                log!("(the amp stopped answering: switched off, not a trip)");
                self.broadcast_status();
            }
        }
    }

    fn trip_done(&mut self) {
        self.trip_until = None;
        self.trip_prev = None;
        if let Some(e) = &self.alarm_event {
            let warnings = if e.warnings.is_empty() { "none".to_string() } else { e.warnings.join(", ") };
            let screen = if e.screen.is_empty() { "not read".to_string() } else { e.screen.join(" | ") };
            let msg = if e.message.is_empty() { String::new() } else { format!("; message: {}", e.message) };
            log!("amp trip: {}{msg}; warnings: {warnings}; screen: {screen}", e.text);
        }
        self.broadcast_status();
    }

    fn broadcast_status(&mut self) {
        self.last_broadcast = Instant::now();
        self.connecting_sent = self.connecting();
        self.power_sent = self.power_state();
        let s = self.snapshot().to_string();
        *self.out.latest.lock().unwrap() = s.clone();
        let _ = self.out.feed.send(s);
    }

    fn send_all(&self, v: Value) {
        let _ = self.out.feed.send(v.to_string());
    }

    // ---------- settings (menu engine) ----------

    /// Remember how a release did in the compatibility test, also after a restart.
    fn remember_tested(&mut self, t: Tested) {
        let list = &mut self.cfg.tested_firmware;
        if list.contains(&t) {
            return;
        }
        list.retain(|x| (&x.model, &x.firmware) != (&t.model, &t.firmware));
        list.push(t);
        if let Err(e) = config::save_tested_firmware(&self.cfg_path, list) {
            log!("could not save the settings file: {e}");
        }
    }

    /// Run one settings job (crate::menu::jobs) with the amp's keys and LCD. Only in STANDBY:
    /// the amp's menus do not open in OPERATE, and a menu must never be open while transmitting.
    fn settings(&mut self, mut req: Value) -> Value {
        let fail = |e: &str| json!({ "ok": false, "error": e, "kind": "refused" });
        if req["action"] == "clearFirmware" {
            // A dashboard found this release on the list of cleared ones (menu::library::CLEARED_URL).
            return match serde_json::from_value::<Tested>(req) {
                Ok(t) => {
                    self.remember_tested(Tested { safe: true, ..t });
                    json!({ "ok": true })
                }
                Err(e) => fail(&format!("not a firmware version: {e}")),
            };
        }
        req["tested"] = json!(self.cfg.tested_firmware);
        if self.shutdown.is_some() || self.confirming_boot {
            return fail("Wait for the power transition to finish");
        }
        let lcd_only = !self.online && !self.one_k && self.boot_lcd.confirmed
            && self.boot_lcd.sample.is_some_and(|t| self.clock.now().saturating_duration_since(t) <= Duration::from_secs(4));
        if self.port.is_none() || (!self.online && !lcd_only) {
            return fail("the amp is not connected");
        }
        if self.clock.active() && !self.power_steps.is_empty() {
            return fail("wait for the simulated power-on sequence to finish");
        }
        if self.one_k && req["action"] != "identify" {
            return fail("reading settings through the menus is not available for the 1K-FA yet");
        }
        match &self.status {
            Some(st) if st.tx => return fail("the amp is transmitting"),
            Some(st) if st.operate => return fail("put the amp in STANDBY first: its menus do not open in OPERATE"),
            None if !lcd_only => return fail("no status from the amp yet"),
            _ => {}
        }
        // A different amp on the port (model in STATUS changed): identify the firmware again.
        let model = if lcd_only { "20K".to_string() } else { self.status.as_ref().map(|s| s.model.clone()).unwrap_or_default() };
        log!("settings: {} ({model})", req["action"].as_str().unwrap_or("?"));
        self.pending = None;
        self.poll_at = None;
        let out = self.out.clone();
        // The action goes with each message, so a window opened while a job runs can say what it is.
        let action = req["action"].as_str().unwrap_or("").to_string();
        let progress = move |what: &str, done: usize, total: usize| {
            let msg = json!({ "type": "settingsProgress", "action": action, "what": what, "done": done, "total": total });
            let _ = out.feed.send(msg.to_string());
        };
        let mut fw = self.menu_firmware.take().filter(|(m, _)| *m == model).map(|(_, f)| f);
        let started = Instant::now();
        let one_k = self.one_k;
        let mut dev = AmpDev { amp: self, frame: Vec::new(), keys: 0 };
        dev.drain();
        // Check a fresh settled standby screen before sending even the first key.
        // No fabricated telemetry. Re-identify the firmware on every LCD-only request.
        let mut v = if lcd_only {
            fw = None;
            match dev.settle() {
                Ok(f) if BootLcd::standby(&f) => {
                    req["_lcdOnly"] = json!(true);
                    crate::menu::jobs::run(&mut dev, &req, &mut fw, progress)
                }
                _ => fail("LCD only: fresh 2K-FA standby screen required"),
            }
        } else if one_k { dev.identify_1k(&req, &mut fw) } else { crate::menu::jobs::run(&mut dev, &req, &mut fw, progress) };
        let last = std::mem::take(&mut dev.frame);
        drop(dev);
        if lcd_only {
            self.boot_lcd = BootLcd::default();
            if BootLcd::standby(&last) {
                self.boot_lcd.sample = Some(self.clock.now());
                self.boot_lcd.confirmed = true;
            }
        }
        self.menu_firmware = fw.map(|f| (model, f));
        if v["ok"] != true && !last.is_empty() {
            // What the amp showed when the job stopped, for the log.
            let rows: Vec<String> = crate::menu::screen::rows(&last).iter().map(|r| r.split_whitespace().collect::<Vec<_>>().join(" ")).filter(|r| !r.is_empty()).collect();
            log!("settings: the amp showed: {}", rows.join(" / "));
        }
        if v["ok"] == true && req["action"] == "compat" {
            if let (Some(model), Some(firmware), Some(menus)) = (v["model"].as_str(), v["firmware"].as_str(), v["nearest"].as_str()) {
                let safe = v["result"] == "safe";
                log!("settings: firmware {firmware} on the {model} compared with {menus}: {}", if safe { "the same" } else { "differs in places" });
                self.remember_tested(Tested { model: model.into(), firmware: firmware.into(), menus: menus.into(), safe });
            }
        }
        if v["kind"] == "caterror" {
            // Watch the screen until the error clears, so the clients can read again by themselves.
            self.set_cat_error(true);
            self.watch_lcd(CAT_ERROR_WATCH_MS);
        }
        log!(
            "settings: {} in {:.1} s{}",
            if v["ok"] == true { "done" } else { "stopped" },
            started.elapsed().as_secs_f64(),
            v["error"].as_str().map(|e| format!(": {e}")).unwrap_or_default()
        );
        self.send_all(json!({ "type": "settingsProgress", "done": 1, "total": 1, "finished": true }));
        // The job stopped because nothing answered (power cut, cable pulled): show the amp offline
        // now instead of after the watchdog's delay, so a new job is refused at once.
        if v["ok"] != true && self.last_seen_at.is_some_and(|t| self.clock.now().saturating_duration_since(t) > Duration::from_millis(1000)) {
            self.set_offline();
            v["error"] = json!("the amp stopped answering (power or cable?)");
        }
        self.parser = Parser::default();
        self.schedule_poll(Some(0));
        self.broadcast_status();
        v
    }
}

/// How long a key may take to show on the LCD before "the screen did not change" is believed.
const KEY_REDRAW_MS: u64 = 1000;

/// The key showed on the LCD. On the home screen the live values (power, SWR, temperature) change
/// by themselves, so only leaving it counts; elsewhere any change (page, highlight, value) does.
fn screen_changed(before: &[u8], after: &[u8]) -> bool {
    use crate::menu::screen::title;
    if title(before) == "HOME" {
        title(after) != "HOME"
    } else {
        before != after
    }
}

/// The amp as a menu engine device: press a key (wait for its ACK), then poll LCD frames until two
/// in a row are identical, so the engine never reads half a redraw. Waits are bounded by the
/// configured timeouts, not by assumed key timings.
struct AmpDev<'a> {
    amp: &'a mut Amp,
    frame: Vec<u8>,
    keys: u64,
}

impl AmpDev<'_> {
    fn delay(&mut self, ms: u64) -> crate::menu::Result<()> {
        if self.amp.clock.active() {
            // Keep receiving clock ticks while waiting for the guest to redraw.
            self.wait(ms, |_| false)?;
        } else {
            std::thread::sleep(Duration::from_millis(ms));
        }
        Ok(())
    }

    fn wait(&mut self, ms: u64, want: impl Fn(&Frame) -> bool) -> crate::menu::Result<Option<Frame>> {
        let until = self.amp.clock.now() + Duration::from_millis(ms);
        let mut buf = [0u8; 1024];
        while self.amp.clock.now() < until {
            let Some(port) = self.amp.port.as_mut() else {
                return Err(crate::menu::MenuError::Abort("serial port closed".into()));
            };
            match port.read(&mut buf) {
                Ok(n) if n > 0 => {
                    self.amp.stats.rx_bytes += n as u64;
                    let mut frames = Vec::new();
                    self.amp.parser.push(&buf[..n], &mut frames);
                    if !frames.is_empty() {
                        // The amp is answering: keep it online through a long settings job.
                        self.amp.last_seen = epoch_ms();
                        self.amp.last_seen_at = Some(self.amp.clock.now());
                    }
                    for f in frames {
                        if want(&f) {
                            return Ok(Some(f));
                        }
                    }
                }
                Ok(_) => {}
                Err(e) if matches!(e.kind(), std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => {}
                Err(e) => return Err(crate::menu::MenuError::Abort(format!("serial error: {e}"))),
            }
        }
        Ok(None)
    }

    /// Throw away what the amp is still sending: until nothing has come for 60 ms (at most 600 ms).
    /// Before a job, an LCD frame asked for by the TUNE LED watch can still be on its way. Taken as
    /// the reply to the job's own request, it put every screen one step behind ("CAT showed HOME,
    /// not the CAT report"; "expected SYSTEM INFO, got CAT SETTING REPORT").
    fn drain(&mut self) {
        let start = self.amp.clock.now();
        let mut last = start;
        let mut buf = [0u8; 1024];
        while self.amp.clock.now().duration_since(last) < Duration::from_millis(60) && self.amp.clock.now().duration_since(start) < Duration::from_millis(600) {
            let Some(port) = self.amp.port.as_mut() else { return };
            match port.read(&mut buf) {
                Ok(n) if n > 0 => {
                    self.amp.stats.rx_bytes += n as u64;
                    last = self.amp.clock.now();
                }
                Ok(_) => std::thread::sleep(Duration::from_millis(5)),
                Err(e) if matches!(e.kind(), std::io::ErrorKind::TimedOut | std::io::ErrorKind::WouldBlock) => {}
                Err(_) => return,
            }
        }
        self.amp.parser = Parser::default();
    }

    fn poll(&mut self) -> crate::menu::Result<Vec<u8>> {
        let t = crate::lab::timeout(&self.amp.cfg.serial_port, self.amp.cfg.response_timeout_ms, false).max(300);
        for i in 0..4 {
            if i > 0 {
                // The last request timed out: its frame may still come, and would then be taken
                // as the answer to this one (every screen one step behind).
                self.drain();
            }
            if !self.amp.write(&protocol::packet(protocol::RCU_ON)) {
                return Err(crate::menu::MenuError::Abort("serial write failed".into()));
            }
            if let Some(Frame::Lcd { raw, .. }) = self.wait(t, |f| matches!(f, Frame::Lcd { .. }))? {
                if self.amp.boot_lcd.confirmed && !BootLcd::valid(&raw) {
                    return Err(crate::menu::MenuError::Abort("invalid LCD-only reply".into()));
                }
                *self.amp.stats.lcd_frames.get_or_insert(0) += 1;
                return Ok(raw);
            }
        }
        Err(crate::menu::MenuError::Abort("the amp sent no LCD frame".into()))
    }

    fn settle(&mut self) -> crate::menu::Result<Vec<u8>> {
        let until = self.amp.clock.now() + Duration::from_millis(4000);
        let mut a = self.poll()?;
        while self.amp.clock.now() < until {
            let b = self.poll()?;
            if a == b {
                self.frame = b;
                return Ok(self.frame.clone());
            }
            a = b;
        }
        Err(crate::menu::MenuError::Abort("the LCD did not settle".into()))
    }
}

/// The 1K-FA's CAT report must show within this time after the CAT key.
const REPORT_1K_MS: u64 = 2000;
/// How long the report gets to close by itself before CAT is pressed again.
const REPORT_1K_HOLD_MS: u64 = 1000;
/// Between STATUS requests: SPE asks for no more than 8 a second.
const POLL_1K_MS: u64 = 130;

/// The original 1K-FA sends no LCD frames, but STATUS carries its firmware release while the CAT
/// report shows (proto1k::release).
impl AmpDev<'_> {
    /// identify for the 1K-FA: `{ok, info, note?}`, like jobs::run's. `fw` keeps the answer.
    fn identify_1k(&mut self, req: &Value, fw: &mut Option<crate::menu::jobs::Ident>) -> Value {
        if req["refresh"] == true {
            *fw = None;
        }
        let mut note = None;
        if fw.is_none() {
            match self.read_1k() {
                Ok((ident, n)) => (*fw, note) = (Some(ident), n),
                Err(e) => return json!({ "ok": false, "error": e.msg(), "kind": "stopped" }),
            }
        }
        let mut v = json!({ "ok": true, "info": fw.as_ref().map(|f| f.json()) });
        if let Some(n) = note {
            log!("settings: {n}");
            v["note"] = json!(n);
        }
        v
    }

    /// Open the CAT report, read the release, and see that the amp is back on its home screen.
    /// The second value is a note for the user when it isn't.
    fn read_1k(&mut self) -> crate::menu::Result<(crate::menu::jobs::Ident, Option<String>)> {
        let abort = |m: String| crate::menu::MenuError::Abort(m);
        let ident = |d: &[u8], release: String| crate::menu::jobs::Ident {
            firmware: release,
            model: proto1k::MODEL.into(),
            known: false, // its settings aren't supported
            info: vec!["EXPERT 1K-FA".into(), proto1k::series(d[0]).into()],
        };
        let d = self.status_1k()?;
        if let Some(r) = proto1k::release(&d) {
            return Ok((ident(&d, r), None)); // opened on the front panel: left as it is
        }
        if d[2] != proto1k::CTX_HOME {
            return Err(abort(if proto1k::in_menu(d[0], d[2]) {
                "a menu is open on the amp: close it first".into()
            } else {
                format!("the amp is not on its home screen (display {:02X}): try again once it is", d[2])
            }));
        }
        // The key is sent once: if its answer is lost, the amp may still have acted on it.
        let mut reply = self.cat_1k()?;
        let until = Instant::now() + Duration::from_millis(REPORT_1K_MS);
        let mut unreadable = None;
        let found = loop {
            let d = match reply.take() {
                Some(d) => d,
                None => self.status_1k()?,
            };
            if let Some(r) = proto1k::release(&d) {
                break Some(ident(&d, r));
            }
            if d[2] == proto1k::CTX_CAT {
                unreadable = Some(format!("{:02X} {:02X} {:02X} {:02X}", d[9], d[10], d[11], d[12]));
            } else if d[2] != proto1k::CTX_HOME && !proto1k::in_between(d[2]) {
                return Err(abort(format!("CAT did not open the CAT report (display {:02X})", d[2])));
            }
            if Instant::now() >= until {
                break None;
            }
            std::thread::sleep(Duration::from_millis(POLL_1K_MS));
        };
        let closed = if found.is_some() || unreadable.is_some() { self.close_1k() } else { Ok(()) };
        let note = closed.err().map(|e| format!("The amp may still show its CAT report ({}). Press CAT on the amp to close it.", e.msg()));
        match (found, unreadable) {
            (Some(i), _) => Ok((i, note)),
            (None, Some(b)) => Err(abort(format!("the CAT report has no valid firmware release ({b}). {}", note.unwrap_or_default()).trim_end().to_string())),
            (None, None) => Err(abort("the amp did not show its CAT report".into())),
        }
    }

    /// Wait for the home screen. On the front panel the report shows only while CAT is held down
    /// (series III manual), so it may close by itself; if it stays, CAT steps on through the
    /// release page to home. Pressed only while STATUS still says CAT report.
    fn close_1k(&mut self) -> crate::menu::Result<()> {
        for press in 0..=3 {
            if press > 0 {
                self.cat_1k()?;
            }
            let until = Instant::now() + Duration::from_millis(REPORT_1K_HOLD_MS);
            loop {
                std::thread::sleep(Duration::from_millis(POLL_1K_MS));
                let d = self.status_1k()?;
                if d[2] == proto1k::CTX_HOME {
                    return Ok(());
                }
                if d[2] != proto1k::CTX_CAT && !proto1k::in_between(d[2]) {
                    return Err(crate::menu::MenuError::Abort(format!("unexpected display {:02X}", d[2])));
                }
                if d[2] == proto1k::CTX_CAT && Instant::now() >= until {
                    break;
                }
                if Instant::now() >= until + Duration::from_millis(REPORT_1K_MS) {
                    return Err(crate::menu::MenuError::Abort(format!("display stays at {:02X}", d[2])));
                }
            }
        }
        Err(crate::menu::MenuError::Abort("it stayed open".into()))
    }

    /// Press CAT. The STATUS that answers it, or None (an ACK, or no answer).
    fn cat_1k(&mut self) -> crate::menu::Result<Option<Vec<u8>>> {
        let code = proto1k::key_code("cat").expect("CAT key");
        if !self.amp.write(&proto1k::key_packet(code)) {
            return Err(crate::menu::MenuError::Abort("serial write failed".into()));
        }
        self.keys += 1;
        match self.wait(crate::lab::timeout(&self.amp.cfg.serial_port, self.amp.cfg.cmd_ack_timeout_ms, true), |f| matches!(f, Frame::Status(_) | Frame::Ack(proto1k::ACK)))? {
            Some(Frame::Status(st)) => Self::standby_1k(&st).map(Some),
            Some(_) => Ok(None),
            None => {
                *self.amp.stats.no_ack.get_or_insert(0) += 1;
                self.drain();
                Ok(None)
            }
        }
    }

    /// Ask for STATUS (which changes nothing on the amp) and return its 30 data bytes.
    fn status_1k(&mut self) -> crate::menu::Result<Vec<u8>> {
        let t = crate::lab::timeout(&self.amp.cfg.serial_port, self.amp.cfg.response_timeout_ms, false).max(300);
        for i in 0..4 {
            if i > 0 {
                self.drain(); // a late reply must not answer the next request
            }
            if !self.amp.write(&protocol::packet(proto1k::POLL)) {
                return Err(crate::menu::MenuError::Abort("serial write failed".into()));
            }
            if let Some(Frame::Status(st)) = self.wait(t, |f| matches!(f, Frame::Status(_)))? {
                return Self::standby_1k(&st);
            }
        }
        Err(crate::menu::MenuError::Abort("the amp sent no STATUS".into()))
    }

    /// The data bytes of a STATUS, as long as the amp is still in STANDBY and receiving.
    fn standby_1k(st: &Status) -> crate::menu::Result<Vec<u8>> {
        if st.tx || st.operate {
            return Err(crate::menu::MenuError::Abort("the amp left STANDBY".into()));
        }
        let d: Vec<u8> = st.raw.split(' ').filter_map(|h| u8::from_str_radix(h, 16).ok()).collect();
        if d.len() != 30 {
            return Err(crate::menu::MenuError::Abort("not a 1K-FA STATUS".into()));
        }
        Ok(d)
    }
}

impl crate::menu::Device for AmpDev<'_> {
    fn press(&mut self, key: u8) -> crate::menu::Result<Vec<u8>> {
        if !crate::menu::keys::ALLOWED.contains(&key) {
            return Err(crate::menu::MenuError::Abort(format!("key {key:#04x} refused")));
        }
        let before = std::mem::take(&mut self.frame);
        if !self.amp.write(&protocol::packet(key)) {
            return Err(crate::menu::MenuError::Abort("serial write failed".into()));
        }
        self.keys += 1;
        // The ACK is sometimes dropped although the key acted: the screen is what counts.
        if self.amp.boot_lcd.confirmed {
            // These revisions do not acknowledge keys. Still require two settled frames.
            self.delay(105)?;
        } else if self.wait(crate::lab::timeout(&self.amp.cfg.serial_port, self.amp.cfg.cmd_ack_timeout_ms, true),
                            |f| *f == Frame::Ack(key))?.is_none() {
            *self.amp.stats.no_ack.get_or_insert(0) += 1;
        }
        let mut f = self.settle()?;
        // The amp ACKs a key when it arrives and acts on it later; right after power-on the screen
        // was seen to change only after two steady frames of the old one. So when nothing seems to
        // have changed, look again for a while before taking that as the answer. The key is never
        // sent again: a late first press would then act twice.
        let until = self.amp.clock.now() + Duration::from_millis(KEY_REDRAW_MS);
        while !before.is_empty() && !screen_changed(&before, &f) && self.amp.clock.now() < until {
            self.delay(50)?;
            f = self.settle()?;
        }
        Ok(f)
    }

    fn screen(&mut self) -> crate::menu::Result<Vec<u8>> {
        if self.frame.is_empty() {
            self.settle()?;
        }
        Ok(self.frame.clone())
    }

    fn after_store(&mut self) -> crate::menu::Result<Vec<u8>> {
        for _ in 0..75 {
            self.delay(200)?;
            let f = self.poll()?;
            if !crate::menu::screen::rows(&f).concat().contains("STORING DATA") {
                return self.settle();
            }
        }
        Err(crate::menu::MenuError::Abort("STORING DATA did not finish".into()))
    }
}

#[cfg(test)]
mod tests {
    //! The request loop against a simulated 1K-FA on a fake serial port.
    use super::*;
    use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, StopBits};

    /// What the simulated amp has received and will send back.
    #[derive(Default)]
    struct Sim {
        baud: u32,
        /// STATUS_CODE it answers with: 0x80 first series, 0xA0 / 0xA1 second.
        code: u8,
        operate: bool,
        rx: Vec<u8>,
        tx: VecDeque<u8>,
        keys: Vec<u8>,
        /// A menu is open: OPERATE is ignored until DISPLAY.
        menu: bool,
        /// A newer model instead, behind a splitter that ignores the speed asked for.
        newer: bool,
        /// DTR changes, in order.
        dtr: Vec<bool>,
        /// Switched off: hears and answers nothing.
        off: bool,
        opens: u32,
        /// OPERATE is ignored for another reason (no menu: DISPLAY must not be pressed).
        refuse: bool,
        /// Pages of the CAT report still to step through (2 = report, 1 = release, 0 = closed).
        report: u8,
        /// The report closes by itself after so many STATUS replies, as when the key is let go.
        report_closes: Option<u8>,
        report_shown: u8,
        /// The release bytes the report carries.
        release: [u8; 4],
        /// CAT does nothing / leads to a setup page instead.
        cat_dead: bool,
        cat_strays: bool,
    }
    static SIM: Mutex<Option<Sim>> = Mutex::new(None);

    fn status(code: u8, operate: bool, menu: bool) -> Vec<u8> {
        let second = code != 0x80;
        let setup = if second { 0x06 } else { 0x07 }; // SETUP OPTIONS
        let ctx = if menu { setup } else if operate { 0x01 } else { 0x00 };
        let flags = if operate { 0x12 } else { 0x10 } | if second { 0x80 } else { 0 }; // 0x80: °C
        let p = crate::proto1k::tests::status_packet(flags, ctx, 4, 0, 0, 0, 30, 0, 0, 0, 0);
        if second { crate::proto1k::tests::rev2(p, code) } else { p }
    }

    fn sim_status(s: &Sim) -> Vec<u8> {
        let mut p = status(s.code, s.operate, s.menu);
        if s.report > 0 {
            p[6] = 0x03;
            p[13..17].copy_from_slice(&s.release);
            p[34] = p[4..34].iter().fold(0u8, |a, &b| a.wrapping_add(b));
        }
        p
    }

    struct FakePort;
    impl Read for FakePort {
        fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
            let mut g = SIM.lock().unwrap();
            let s = g.as_mut().unwrap();
            if s.tx.is_empty() {
                drop(g);
                std::thread::sleep(Duration::from_millis(2));
                return Err(std::io::ErrorKind::TimedOut.into());
            }
            let n = buf.len().min(s.tx.len());
            for b in buf.iter_mut().take(n) {
                *b = s.tx.pop_front().unwrap();
            }
            Ok(n)
        }
    }
    impl Write for FakePort {
        fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
            let mut g = SIM.lock().unwrap();
            let s = g.as_mut().unwrap();
            if s.off || (!s.newer && s.baud != crate::proto1k::BAUD) {
                return Ok(b.len()); // a 1K-FA hears only noise at another baud rate
            }
            s.rx.extend_from_slice(b);
            // 55 55 55 CNT DATA.. CHK
            while s.rx.len() >= 4 && s.rx.len() >= 5 + s.rx[3] as usize {
                let n = s.rx[3] as usize;
                let data: Vec<u8> = s.rx[4..4 + n].to_vec();
                s.rx.drain(..5 + n);
                if s.newer {
                    match data.as_slice() {
                        [protocol::STATUS] => s.tx.extend(protocol::tests::status_frame(protocol::tests::RAW)),
                        [k] => s.tx.extend([0xaa, 0xaa, 0xaa, 0x01, *k, *k]),
                        _ => {}
                    }
                    continue;
                }
                match data.as_slice() {
                    [0x81] => {}
                    [0x10, k] => {
                        s.keys.push(*k);
                        if *k == 0x2c && !s.cat_dead {
                            // The answer to the key shows the screen from before it.
                            s.tx.extend(sim_status(s));
                            if s.cat_strays {
                                s.menu = true;
                            } else {
                                s.report = if s.report == 0 { 2 } else { s.report - 1 };
                                s.report_shown = 0;
                            }
                            continue;
                        }
                        if *k == 0x1b {
                            s.menu = false;
                        } else if *k == 0x1c && !s.menu && !s.refuse {
                            s.operate = !s.operate;
                        }
                    }
                    _ => continue,
                }
                let st = sim_status(s);
                s.tx.extend(st);
                if s.report > 0 {
                    s.report_shown += 1;
                    if s.report_closes.is_some_and(|n| s.report_shown >= n) {
                        s.report = 0;
                    }
                }
            }
            Ok(b.len())
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }
    impl SerialPort for FakePort {
        fn name(&self) -> Option<String> { Some("SIM".into()) }
        fn baud_rate(&self) -> serialport::Result<u32> { Ok(SIM.lock().unwrap().as_ref().unwrap().baud) }
        fn data_bits(&self) -> serialport::Result<DataBits> { Ok(DataBits::Eight) }
        fn flow_control(&self) -> serialport::Result<FlowControl> { Ok(FlowControl::None) }
        fn parity(&self) -> serialport::Result<Parity> { Ok(Parity::None) }
        fn stop_bits(&self) -> serialport::Result<StopBits> { Ok(StopBits::One) }
        fn timeout(&self) -> Duration { Duration::from_millis(10) }
        fn set_baud_rate(&mut self, baud: u32) -> serialport::Result<()> {
            SIM.lock().unwrap().as_mut().unwrap().baud = baud;
            Ok(())
        }
        fn set_data_bits(&mut self, _: DataBits) -> serialport::Result<()> { Ok(()) }
        fn set_flow_control(&mut self, _: FlowControl) -> serialport::Result<()> { Ok(()) }
        fn set_parity(&mut self, _: Parity) -> serialport::Result<()> { Ok(()) }
        fn set_stop_bits(&mut self, _: StopBits) -> serialport::Result<()> { Ok(()) }
        fn set_timeout(&mut self, _: Duration) -> serialport::Result<()> { Ok(()) }
        fn write_request_to_send(&mut self, _: bool) -> serialport::Result<()> { Ok(()) }
        fn write_data_terminal_ready(&mut self, on: bool) -> serialport::Result<()> {
            SIM.lock().unwrap().as_mut().unwrap().dtr.push(on);
            Ok(())
        }
        fn read_clear_to_send(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_data_set_ready(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_ring_indicator(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_carrier_detect(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn bytes_to_read(&self) -> serialport::Result<u32> { Ok(0) }
        fn bytes_to_write(&self) -> serialport::Result<u32> { Ok(0) }
        fn clear(&self, _: ClearBuffer) -> serialport::Result<()> { Ok(()) }
        fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> { Ok(Box::new(FakePort)) }
        fn set_break(&self) -> serialport::Result<()> { Ok(()) }
        fn clear_break(&self) -> serialport::Result<()> { Ok(()) }
    }

    fn open_sim(_: &str, baud: u32, _: &mut crate::lab::Clock) -> serialport::Result<Box<dyn SerialPort>> {
        let mut g = SIM.lock().unwrap();
        let s = g.as_mut().unwrap();
        (s.baud, s.opens) = (baud, s.opens + 1);
        Ok(Box::new(FakePort))
    }

    #[test]
    fn stops_when_the_senders_are_dropped() {
        let dir = std::env::temp_dir().join(format!("spe-amp-stop-{}", std::process::id()));
        let mut cfg = Config::default();
        cfg.serial_port = if cfg!(windows) { "COM250" } else { "/dev/spe-no-such-port" }.into();
        let (feed, _) = broadcast::channel(64);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let host = Host { about: json!({ "version": "test", "local": true }), service: false };
        let (tx, h) = spawn(cfg, dir.join("local.json"), out.clone(), host);
        std::thread::sleep(Duration::from_millis(100));
        let first: Value = serde_json::from_str(&out.latest.lock().unwrap()).unwrap();
        assert_eq!((first["portOpen"].as_bool(), first["server"]["local"].as_bool()), (Some(false), Some(true)));
        drop(tx);
        let t = Instant::now();
        while !h.is_finished() {
            assert!(t.elapsed() < Duration::from_secs(2), "serial thread still running");
            std::thread::sleep(Duration::from_millis(10));
        }
    }

    fn test_amp(name: &str) -> Amp {
        let dir = std::env::temp_dir().join(format!("spe-amp-{name}-{}", std::process::id()));
        let (feed, _) = broadcast::channel(64);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let host = Host { about: json!({ "version": "test" }), service: true };
        let mut cfg = Config::default();
        cfg.amp_protocol = "fa".into();
        Amp::new(cfg, dir.join("config.json"), out, host)
    }

    // Called by tools/power-lab.py on a disposable loopback simulator.
    #[test]
    #[ignore]
    fn farewell_lab() {
        let mut amp = test_amp("farewell");
        amp.cfg.serial_port = "LAB".into();
        amp.opener = |_, baud, clock| {
            let port = std::env::var("SPE_TEST_PORT").unwrap().parse().unwrap();
            crate::lab::open_at(baud, clock, port)
        };
        let offset: u64 = std::env::var("SPE_TEST_DELAY").unwrap().parse().unwrap();
        let legacy = std::env::var_os("SPE_TEST_NO_STATUS").is_some();
        let mut buf = [0u8; 4096];
        amp.open_port();
        assert!(amp.port_open && amp.clock.active());
        let limit = Instant::now() + Duration::from_secs(90);
        let start = amp.clock.now();
        let case = std::env::var("SPE_TEST_CASE").unwrap_or_default();
        let mut reconnected = None;
        let mut requested = matches!(case.as_str(), "direct" | "refusal");
        if requested {
            amp.run_command("power_on").unwrap();
        }
        let mut off = None;
        loop {
            amp.tick(&mut buf);
            if case == "usb" && requested && !amp.port_open && reconnected.is_none() {
                assert!(amp.shutdown.is_none() && amp.power_steps.is_empty());
                amp.open_port();
                reconnected = Some(amp.clock.now());
            }
            assert!(amp.port_open && Instant::now() < limit);
            if let Some(t) = reconnected {
                assert!(amp.shutdown.is_none() && amp.power_steps.is_empty());
                if amp.clock.now().saturating_duration_since(t) >= Duration::from_secs(7) {
                    assert!(!amp.online);
                    println!("FINISHED disconnected");
                    break;
                }
                continue;
            }
            let now = amp.clock.now();
            if case == "refusal" {
                if now.duration_since(start) >= Duration::from_secs(16) {
                    if requested {
                        assert!(amp.boot_lcd.confirmed);
                        amp.run_command("switch_off").unwrap();
                        amp.run_command("power_on").unwrap();
                        requested = false;
                    } else if amp.shutdown.is_none() {
                        assert!(amp.unconfirmed && !amp.confirming_boot && amp.power_steps.is_empty());
                        println!("FINISHED refused");
                        break;
                    }
                }
                assert!(now.duration_since(start) < Duration::from_secs(21));
                continue;
            }
            if case == "direct" {
                if now.duration_since(start) >= Duration::from_secs(16) {
                    assert_eq!(amp.power_state(), "lcd_only");
                    assert!(!amp.online);
                    println!("FINISHED lcd_only");
                    break;
                }
                continue;
            }
            if off.is_none() && (amp.online || legacy) && amp.shutdown.is_none() {
                amp.run_command("switch_off").unwrap();
            }
            if let Some(sent) = amp.shutdown.as_ref().and_then(|s| s.sent) {
                off = Some(sent);
                if !requested && now >= sent + Duration::from_millis(offset) {
                    amp.run_command("power_on").unwrap();
                    amp.run_command("power_on").unwrap();
                    assert_eq!(amp.snapshot()["powerOnQueued"], true);
                    assert!(amp.power_steps.is_empty());
                    println!("QUEUED {}", now.duration_since(start).as_micros());
                    requested = true;
                }
            }
            if requested && amp.shutdown.is_none() && !amp.confirming_boot {
                if legacy && !matches!(case.as_str(), "late" | "overlap") && now.duration_since(start) < Duration::from_secs(16) {
                    assert!(amp.boot_lcd.confirmed);
                    continue;
                }
                let missing = legacy || matches!(case.as_str(), "overlap" | "late");
                assert_eq!(amp.online, !missing);
                assert_eq!(amp.power_state(), if !missing { "running" } else if matches!(case.as_str(), "overlap" | "late") { "unconfirmed" } else { "lcd_only" });
                println!("FINISHED {}",amp.power_state());
                break;
            }
            assert!(now.duration_since(start) < Duration::from_secs(24));
        }
    }

    #[test]
    fn lab_uses_guest_time_for_power_and_keys() {
        use std::sync::atomic::Ordering;
        let mut amp = test_amp("clock");
        let (clock, ticks) = crate::lab::Clock::controlled();
        amp.clock = clock;
        amp.cfg.serial_port = "LAB".into();
        amp.port_open = true;
        amp.port = Some(crate::simamp::open("SIM:lab-clock").unwrap());
        amp.power_on().unwrap();
        let later = Instant::now() + Duration::from_secs(30);
        amp.timers(later);
        assert_eq!(amp.power_steps.len(), 2);
        ticks.store(999_999, Ordering::Relaxed);
        amp.timers(later);
        assert_eq!(amp.power_steps.len(), 2);
        ticks.store(1_000_000, Ordering::Relaxed);
        amp.timers(later);
        assert_eq!(amp.power_steps.len(), 1);
        ticks.store(3_000_000, Ordering::Relaxed);
        amp.timers(later);
        assert!(amp.power_steps.is_empty());
        amp.pending = None;
        amp.queue.push_back((4, "antenna".into()));
        amp.schedule_poll(Some(60));
        amp.timers(later);
        assert!(amp.pending.is_none());
        ticks.store(3_060_000, Ordering::Relaxed);
        amp.timers(later);
        assert_eq!(amp.pending.as_ref().unwrap().code, 4);
        amp.on_frame(Frame::Ack(4));
        assert_eq!(amp.poll_at.unwrap(), amp.clock.now() + Duration::from_millis(amp.cfg.after_cmd_ms));
        amp.closed();
        assert!(!amp.clock.active());
        assert!(amp.poll_at.is_none());
    }

    fn st13(op: &str, warn: &str, alarm: &str) -> Status {
        protocol::parse_status(&format!(",13K,{op},R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,{warn},{alarm},")).unwrap()
    }

    fn lcd(amp: &mut Amp, text: &str) {
        amp.on_frame(Frame::Lcd { tune_led: false, menu: false, text: text.into(), raw: Vec::new() });
    }

    fn power_fixture() -> (Amp, Arc<std::sync::atomic::AtomicU64>) {
        let mut amp = test_amp("power-guard");
        let (clock,ticks) = crate::lab::Clock::controlled();
        amp.clock = clock;
        amp.cfg.serial_port = "LAB".into();
        amp.port = Some(crate::simamp::open("SIM:power-guard").unwrap());
        amp.port_open = true;
        amp.on_status(st13("S","N","N"));
        amp.run_command("switch_off").unwrap();
        amp.run_command("power_on").unwrap();
        assert!(amp.power_steps.is_empty());
        amp.next();
        (amp,ticks)
    }

    #[test]
    fn farewell_waits_for_silence_then_two_new_polls() {
        use std::sync::atomic::Ordering::Relaxed;
        let (mut amp,t) = power_fixture();
        assert!(amp.run_command("operate").is_err());
        t.store(2_500_000,Relaxed);
        amp.on_status(st13("S","N","N"));
        t.store(5_000_000,Relaxed);
        amp.power_tick(amp.clock.now());
        assert_eq!(amp.power_state(),"waiting_off");
        assert!(amp.power_steps.is_empty());
        t.store(5_500_000,Relaxed);
        amp.power_tick(amp.clock.now());
        assert_eq!(amp.power_state(),"starting");
        assert!(amp.power_retry.is_none());
        amp.next();
        amp.on_status(st13("S","N","N"));
        assert!(!amp.online);
        t.store(6_000_000,Relaxed);
        amp.next();
        amp.on_status(st13("S","N","N"));
        assert_eq!(amp.power_state(),"running");
    }

    #[test]
    fn no_wake_after_cancel_refusal_disconnect_or_continuing_status() {
        use std::sync::atomic::Ordering::Relaxed;
        for case in 0..4 {
            let (mut amp,t) = power_fixture();
            match case {
                0 => amp.run_command("cancel_power_on").unwrap(),
                1 => amp.on_status(st13("S","R","N")),
                2 => amp.closed(),
                _ => { t.store(11_900_000,Relaxed); amp.on_status(st13("S","N","N")); }
            }
            t.store(if case == 3 {12_000_000} else {6_000_000},Relaxed);
            amp.power_tick(amp.clock.now());
            assert!(amp.shutdown.is_none() && amp.power_steps.is_empty() && !amp.confirming_boot);
        }
    }

    #[test]
    fn lcd_requires_two_valid_distinct_replies_and_expires() {
        let (mut amp,t) = power_fixture();
        amp.shutdown = None;
        amp.online = false;
        let mut frame = vec![0; protocol::LCD_FRAME_LEN];
        frame[..8].copy_from_slice(&[170,170,170,106,1,149,254,1]);
        for (i,b) in b"EXPERT 2K-FA Standby BAND SWR".iter().enumerate() { frame[10+i] = b-32; }
        let now = amp.clock.now();
        amp.boot_lcd.request = Some(now);
        amp.boot_lcd.accept(now,&frame);
        assert!(amp.boot_lcd.sample.is_none());
        let sum = frame[7..369].iter().map(|&v| v as u16).sum::<u16>();
        frame[369..].copy_from_slice(&sum.to_le_bytes());
        amp.boot_lcd.request = Some(now);
        amp.boot_lcd.accept(now,&frame);
        let later = now + Duration::from_secs(1);
        amp.boot_lcd.accept(later,&frame);
        assert!(!amp.boot_lcd.confirmed);
        amp.boot_lcd.request = Some(later);
        amp.boot_lcd.accept(later,&frame);
        assert_eq!(amp.power_state(),"lcd_only");
        assert!(amp.run_command("power_on").is_err());
        t.store(6_000_000,std::sync::atomic::Ordering::Relaxed);
        amp.power_tick(amp.clock.now());
        assert_eq!(amp.power_state(),"unconfirmed");
    }

    #[test]
    fn front_panel_farewell_queues_power() {
        let (mut amp,_) = power_fixture();
        amp.shutdown = None;
        lcd(&mut amp,"SHUTDOWN / STORING DATA!");
        amp.run_command("power_on").unwrap();
        assert_eq!(amp.snapshot()["powerOnQueued"],true);
    }

    #[test]
    fn follows_a_front_panel_tune_in_standby() {
        let mut amp = test_amp("tune");
        amp.on_status(st13("S", "N", "N"));
        assert!(amp.lcd_until.is_some(), "the TUNE LED is watched in STANDBY by default");
        let led = |amp: &mut Amp, on: bool| amp.on_frame(Frame::Lcd { tune_led: on, menu: false, text: "Standby".into(), raw: Vec::new() });
        led(&mut amp, false);
        assert_eq!(amp.tune_led, Some(false));
        led(&mut amp, true);
        assert!(amp.tune_run.as_ref().is_some_and(|r| !r.tx));
        let mut st = st13("S", "N", "N");
        st.tx = true;
        st.power = 40.0;
        st.swr_atu = 1.2;
        amp.on_status(st);
        assert!(amp.tune_run.as_ref().is_some_and(|r| r.tx && r.rf && r.swr.0 == 1.2));
        led(&mut amp, false);
        assert!(amp.tune_run.is_none());
    }

    #[test]
    fn shows_the_flex_drive_limit_after_an_arrow_key() {
        let mut amp = test_amp("drive");
        amp.port_open = true;
        amp.on_status(st13("O", "N", "N"));
        assert!(amp.lcd_until.is_none(), "the screen isn't read in OPERATE");
        amp.run_command("right").unwrap();
        let show = |amp: &mut Amp, t: &str| {
            let mut raw = vec![0xaa, 0xaa, 0xaa, 0x6a];
            raw.extend(t.bytes().map(|c| c - 0x20));
            amp.on_frame(Frame::Lcd { tune_led: false, menu: false, text: "Operate".into(), raw });
        };
        assert!(amp.lcd_until.is_some());
        show(&mut amp, "PC:031 BAND");
        assert_eq!(amp.snapshot()["driveLimit"], 31);
        show(&mut amp, "PC:032 BAND");
        assert_eq!(amp.snapshot()["driveLimit"], 32);
        show(&mut amp, "OPERATE BAND");
        assert!(amp.snapshot()["driveLimit"].is_null());
        // The screen is no longer read: the last value goes too.
        show(&mut amp, "PC:032 BAND");
        amp.lcd_until = None;
        amp.lcd_tick();
        assert!(amp.snapshot()["driveLimit"].is_null());
    }

    #[test]
    fn finds_the_screen_message() {
        let cat = "CAT ERROR / Standby / BAND / ANT / BNK / CAT / OUT / SWR / TEMP 1 / 20m / KENWD / LOW / --.-- / C L";
        assert_eq!(screen_message(cat), "CAT ERROR");
        let normal = "EXPERT 1.3K-FA / Solid State / Fully Automatic / Standby / BAND / ANT / 40m";
        assert_eq!(screen_message(normal), "");
        assert_eq!(screen_message("SETUP OPTIONS / BEEP / START"), "");
    }

    #[test]
    fn names_a_second_alarm_from_the_screen() {
        // As the firmware does in Startup Lab: STATUS still says S when the amp trips on overdrive.
        assert_eq!(alarm_page("SYSTEM WARNING / IN1: SWR ANTENNA EXCEEDING 5.00 / DISPLAY / :QUIT"), "SWR ANTENNA EXCEEDING 5.00");
        assert_eq!(alarm_page("SYSTEM WARNING / IN1: INPUT OV"), "", "half drawn");
        assert_eq!(alarm_page("CAT ERROR / Standby / BAND"), "");
        let mut amp = test_amp("second-alarm");
        amp.on_status(st13("O", "N", "S"));
        amp.online_at = Some(Instant::now() - STARTUP_GRACE);
        amp.alarm_event = None;
        amp.on_status(st13("S", "N", "S"));
        lcd(&mut amp, "SYSTEM WARNING");
        assert_eq!(amp.alarm_event.as_ref().unwrap().kind, "trip");
        lcd(&mut amp, "SYSTEM WARNING / IN1: INPUT OVERDRIVING / DISPLAY / :QUIT O");
        let e = amp.alarm_event.clone().unwrap();
        assert_eq!((e.kind, e.text.as_str()), ("alarm", "INPUT OVERDRIVING"));
        assert_eq!(amp.snapshot()["alarmEvent"]["text"], "INPUT OVERDRIVING");
    }

    #[test]
    fn a_trip_soon_after_operate_counts() {
        let mut amp = test_amp("early-trip");
        amp.on_status(st13("S", "N", "S"));
        amp.online_at = Some(Instant::now() - STARTUP_GRACE);
        amp.alarm_event = None;
        amp.mode_cmd_until = Some(Instant::now() + Duration::from_secs(5));
        amp.on_status(st13("O", "N", "S"));
        assert!(amp.mode_cmd_until.unwrap() <= Instant::now() + Duration::from_millis(1500));
        amp.on_status(st13("S", "N", "S"));
        assert!(amp.trip_until.is_none(), "a second press may still be on its way");
        amp.on_status(st13("O", "N", "S"));
        amp.mode_cmd_until = Some(Instant::now());
        amp.on_status(st13("S", "N", "S"));
        assert_eq!(amp.alarm_event.as_ref().unwrap().kind, "trip");
    }

    #[test]
    fn keeps_alarms_and_captures_trips() {
        let mut amp = test_amp("alarms");
        amp.on_status(st13("O", "N", "N"));
        // Leaving OPERATE just after coming online (CAT still settling) is not a trip.
        amp.on_status(st13("S", "N", "N"));
        assert!(amp.trip_until.is_none() && amp.alarm_event.is_none());
        amp.online_at = Some(Instant::now() - STARTUP_GRACE);
        amp.on_status(st13("O", "N", "N"));
        assert!(amp.alarm_event.is_none());
        // An alarm, then the drop to STANDBY: one alarm event, with the screen and warnings after it.
        amp.on_status(st13("O", "N", "D"));
        let at = amp.alarm_event.as_ref().unwrap().at;
        amp.on_status(st13("S", "M", "N"));
        assert!(amp.trip_until.is_some());
        assert_eq!(amp.interval(), amp.cfg.poll_ms.tx);
        lcd(&mut amp, "INPUT OVERDRIVING");
        lcd(&mut amp, "INPUT OVERDRIVING");
        let e = amp.alarm_event.clone().unwrap();
        assert_eq!((e.at, e.kind, e.code.as_str(), e.text.as_str()), (at, "alarm", "D", "INPUT OVERDRIVING"));
        assert_eq!((e.warnings, e.screen), (vec!["ALARM AMPLIFIER".to_string()], vec!["INPUT OVERDRIVING".to_string()]));
        amp.timers(Instant::now() + TRIP_CAPTURE);
        assert!(amp.trip_until.is_none());
        // Stays after the alarm clears, and goes to the clients.
        amp.on_status(st13("S", "N", "N"));
        assert_eq!(amp.snapshot()["alarmEvent"]["text"], "INPUT OVERDRIVING");

        // Leaving OPERATE with no alarm in STATUS: a trip; an alarm seen during the capture names it.
        amp.on_status(st13("O", "N", "N"));
        std::thread::sleep(Duration::from_millis(2));
        amp.on_status(st13("S", "N", "N"));
        let e = amp.alarm_event.clone().unwrap();
        assert!(e.at > at && e.kind == "trip" && e.code.is_empty());
        lcd(&mut amp, "CAT ERROR / Standby   / BAND / 20m / --.-- / C                L");
        let m = amp.alarm_event.clone().unwrap();
        assert_eq!((m.message.as_str(), m.screen[0].as_str()), ("CAT ERROR", "CAT ERROR / Standby / BAND / 20m / --.--"));
        amp.on_status(st13("S", "N", "S"));
        let e2 = amp.alarm_event.clone().unwrap();
        assert_eq!((e2.at, e2.kind, e2.text.as_str()), (e.at, "alarm", "SWR EXCEEDING LIMITS"));
        amp.timers(Instant::now() + TRIP_CAPTURE);
        amp.on_status(st13("S", "N", "N"));

        // STANDBY after OPERATE from a client is not a trip.
        amp.on_status(st13("O", "N", "N"));
        amp.mode_cmd_until = Some(Instant::now() + Duration::from_secs(5));
        amp.on_status(st13("S", "N", "N"));
        assert!(amp.trip_until.is_none());
        assert_eq!(amp.alarm_event.as_ref().unwrap().at, e.at);

        // Switched off (Term, front panel): STANDBY, then silence. Held back, then dropped.
        amp.mode_cmd_until = None;
        amp.on_status(st13("O", "N", "N"));
        amp.on_status(st13("S", "N", "N"));
        assert_eq!(amp.alarm_event.as_ref().unwrap().kind, "trip");
        assert_eq!(amp.snapshot()["alarmEvent"]["at"], e.at);
        amp.last_seen_at = Some(Instant::now() - Duration::from_secs(1));
        amp.timers(Instant::now() + TRIP_CAPTURE);
        assert!(amp.trip_until.is_some(), "waits for the amp to answer or go offline");
        amp.set_offline();
        assert!(amp.trip_until.is_none());
        assert_eq!(amp.alarm_event.as_ref().unwrap().at, e.at);
        amp.on_status(st13("S", "N", "N"));
        amp.online_at = Some(Instant::now() - STARTUP_GRACE);

        // A tune started on the front panel (TUNE LED on) puts the previous event back.
        amp.mode_cmd_until = None;
        amp.on_status(st13("O", "N", "N"));
        amp.on_status(st13("S", "N", "N"));
        assert_eq!(amp.alarm_event.as_ref().unwrap().kind, "trip");
        amp.on_frame(Frame::Lcd { tune_led: true, menu: false, text: "TUNING".into(), raw: Vec::new() });
        assert!(amp.trip_until.is_none());
        assert_eq!(amp.alarm_event.as_ref().unwrap().at, e.at);
    }

    #[test]
    fn auto_detects_a_1k_fa_and_runs_its_keys() {
        // Both series in one test: they share the simulated port.
        for code in [0x80, 0xa0, 0xa1] {
            detect_and_run_keys(code);
            reads_the_1k_release(code);
        }
        follows_a_swapped_amp();
        holds_dtr_for_a_second_series_1k_fa();
        releases_and_takes_back_the_port();
    }

    fn releases_and_takes_back_the_port() {
        *SIM.lock().unwrap() = Some(Sim { newer: true, ..Default::default() });
        let dir = std::env::temp_dir().join(format!("spe-amp-release-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let cfg_path = dir.join("config.json");
        std::fs::write(&cfg_path, r#"{ "serialPort": "SIM", "ampProtocol": "fa" }"#).unwrap();
        let start = || {
            let (mut cfg, _) = config::load(&cfg_path).unwrap();
            cfg.follow_tune_led_in_standby = false;
            let (feed, _) = broadcast::channel(64);
            let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
            let mut amp = Amp::new(cfg, cfg_path.clone(), out, Host { about: json!({}), service: true });
            amp.opener = open_sim;
            amp
        };
        let mut buf = [0u8; 256];
        let mut online = |amp: &mut Amp| {
            let t = Instant::now();
            while !amp.online {
                assert!(t.elapsed() < Duration::from_secs(5), "timed out");
                amp.tick(&mut buf);
            }
        };
        let connecting = |amp: &Amp| amp.snapshot()["connecting"].as_bool().unwrap();
        let opens = || SIM.lock().unwrap().as_ref().unwrap().opens;
        let mut buf2 = [0u8; 256];
        let mut amp = start();
        assert!(connecting(&amp));
        SIM.lock().unwrap().as_mut().unwrap().off = true;
        amp.tick(&mut buf2);
        assert!(amp.port_open && connecting(&amp) && amp.connecting_sent);
        // No answer for a while: it seems to be off, and the clients are told.
        amp.opened_at = Instant::now().checked_sub(CONNECT_WAIT);
        amp.tick(&mut buf2);
        assert!(!connecting(&amp) && !amp.connecting_sent);
        SIM.lock().unwrap().as_mut().unwrap().off = false;
        online(&mut amp);
        assert!(!connecting(&amp));
        // Released: closed at once, nothing left of the amp, keys refused, not opened again.
        amp.run_command("display").unwrap();
        amp.release_port(true);
        let s = amp.snapshot();
        assert!(!connecting(&amp) && amp.port.is_none() && amp.queue.is_empty() && amp.pending.is_none());
        assert_eq!((&s["portOpen"], &s["portReleased"], &s["online"], &s["status"]), (&json!(false), &json!(true), &json!(false), &Value::Null));
        assert!(amp.run_command("tune").unwrap_err().contains("not connected"));
        assert!(amp.run_command("power_on").unwrap_err().contains("not connected"));
        amp.reopen_at = Some(Instant::now());
        for _ in 0..10 {
            amp.tick(&mut buf2);
        }
        assert_eq!(opens(), 1);
        // Still released after a restart; the rest of the settings file is kept.
        let mut amp = start();
        for _ in 0..10 {
            amp.tick(&mut buf2);
        }
        assert_eq!((opens(), amp.cfg.serial_port.as_str(), amp.cfg.port_released), (1, "SIM", true));
        // Connected again, and remembered.
        amp.release_port(false);
        assert!(connecting(&amp));
        online(&mut amp);
        assert_eq!((opens(), amp.snapshot()["portReleased"].as_bool()), (2, Some(false)));
        assert!(!config::load(&cfg_path).unwrap().0.port_released);
        // Picking a port, the same or another, connects as well.
        for port in ["COM7", "COM7", "COM8"] {
            amp.release_port(true);
            amp.switch_port(port).unwrap();
            online(&mut amp);
            assert!(!amp.cfg.port_released && !config::load(&cfg_path).unwrap().0.port_released);
        }
        // A choice that can't be saved still works, and the user is told.
        let ok = port_reply(amp.switch_port("COM7"));
        assert_eq!((&ok["ok"], &ok["warning"]), (&json!(true), &Value::Null));
        amp.cfg_path = dir.clone(); // a folder: can't be written as a file
        for v in [port_reply(amp.switch_port("COM9")), port_reply(Ok(amp.release_port(true))), port_reply(amp.switch_port("COM9"))] {
            assert!(v["ok"] == true && v["warning"].as_str().unwrap().contains("not saved"), "{v}");
        }
        assert_eq!((amp.cfg.serial_port.as_str(), amp.cfg.port_released), ("COM9", false));
        assert!(port_reply(amp.switch_port("bad name"))["ok"] == false);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn power_on_lines_per_type() {
        let t = Instant::now();
        let ms = |one_k, first| power_on_steps(one_k, first, t).iter().map(|s| ((s.0 - t).as_millis(), s.1, s.2)).collect::<Vec<_>>();
        assert_eq!(ms(false, false), [(0, true, false), (0, false, true), (1000, true, false), (3000, false, false)]);
        // SPE's Expert Console: 200 ms for the first series, held for the second. RTS stays low.
        assert_eq!(ms(true, true), [(0, true, false), (200, false, false)]);
        assert_eq!(ms(true, false), [(0, true, false)]);
    }

    fn holds_dtr_for_a_second_series_1k_fa() {
        let dtr = || SIM.lock().unwrap().as_ref().unwrap().dtr.last().copied();
        let set = |f: &dyn Fn(&mut Sim)| f(SIM.lock().unwrap().as_mut().unwrap());
        let mut buf = [0u8; 256];
        // 0x80: the first series is let go as soon as it answers.
        for code in [0xa1, 0x80] {
            *SIM.lock().unwrap() = Some(Sim { code, off: true, ..Default::default() });
            let mut amp = test_amp("hold");
            amp.opener = open_sim;
            (amp.known, amp.one_k) = (Some(true), true);
            amp.cfg.response_timeout_ms = 15;
            amp.cfg.offline_after_ms = 60;
            amp.cfg.poll_ms = config::PollMs { tx: 20, operate: 20, standby: 20, offline: 10 };
            let mut run = |amp: &mut Amp, what: &dyn Fn(&Amp) -> bool| {
                let t = Instant::now();
                while !what(amp) {
                    assert!(t.elapsed() < Duration::from_secs(5), "timed out");
                    amp.tick(&mut buf);
                }
            };
            run(&mut amp, &|a| a.port_open && !a.one_k);
            amp.run_command("power_on").unwrap();
            run(&mut amp, &|a| a.dtr_held);
            assert_eq!(dtr(), Some(true));
            set(&|s| s.off = false);
            run(&mut amp, &|a| a.online);
            if code == 0x80 {
                assert_eq!((dtr(), amp.dtr_held), (Some(false), false));
                continue;
            }
            // Past the start, and through a short silence, on the same speed: DTR stays up.
            amp.power_on_until = None;
            amp.power_retry = Some(Instant::now());
            run(&mut amp, &|a| a.power_retry.is_none());
            set(&|s| s.off = true);
            run(&mut amp, &|a| !a.online);
            let t = Instant::now();
            run(&mut amp, &|a| { assert!(a.one_k); t.elapsed() > Duration::from_millis(200) });
            assert_eq!((dtr(), amp.dtr_held), (Some(true), true));
            // Gone for good: released, and the search goes on.
            amp.last_seen_at = Instant::now().checked_sub(HOLD_SILENT);
            run(&mut amp, &|a| !a.dtr_held && !a.one_k);
            assert_eq!(dtr(), Some(false));
            // SWITCH OFF lets go first, and so does closing the port.
            amp.run_command("power_on").unwrap();
            run(&mut amp, &|a| a.dtr_held);
            set(&|s| s.off = false);
            run(&mut amp, &|a| a.online);
            amp.run_command("switch_off").unwrap();
            assert_eq!((dtr(), amp.dtr_held), (Some(false), false));
            set(&|s| s.off = true);
            run(&mut amp, &|a| !a.online);
            amp.run_command("power_on").unwrap();
            run(&mut amp, &|a| a.dtr_held);
            amp.close_port();
            assert_eq!((dtr(), amp.dtr_held), (Some(false), false));
        }
    }

    fn follows_a_swapped_amp() {
        *SIM.lock().unwrap() = Some(Sim { code: 0xa0, off: true, ..Default::default() });
        let dir = std::env::temp_dir().join(format!("spe-amp-swap-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let cfg_path = dir.join("config.json");
        std::fs::write(&cfg_path, r#"{ "serialPort": "SIM", "ampProtocol": "fa" }"#).unwrap();
        let mut cfg = Config::default();
        cfg.serial_port = "SIM".into();
        cfg.amp_protocol = "fa".into();
        cfg.response_timeout_ms = 15;
        cfg.offline_after_ms = 60;
        cfg.follow_tune_led_in_standby = false;
        cfg.poll_ms = config::PollMs { tx: 20, operate: 20, standby: 20, offline: 10 };
        let (feed, _) = broadcast::channel(64);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let mut amp = Amp::new(cfg, cfg_path.clone(), out, Host { about: json!({}), service: true });
        amp.opener = open_sim;
        let mut buf = [0u8; 256];
        let until = |amp: &mut Amp, buf: &mut [u8], what: &dyn Fn(&Amp) -> bool| {
            let t = Instant::now();
            while !what(amp) {
                assert!(t.elapsed() < Duration::from_secs(5), "timed out");
                amp.tick(buf);
            }
        };
        let sim = |f: &dyn Fn(&mut Sim)| f(SIM.lock().unwrap().as_mut().unwrap());
        let saved = || std::fs::read_to_string(&cfg_path).unwrap();
        // Off: the other protocol gets short tries; the clients keep seeing the remembered one,
        // and a key waits for its own protocol.
        until(&mut amp, &mut buf, &|a| a.one_k);
        assert_eq!((amp.snapshot()["baud"].as_u64(), amp.known), (Some(115200), Some(false)));
        amp.run_command("operate").unwrap();
        assert_eq!(amp.queue.front().map(|q| q.0), protocol::key_code("operate"));
        until(&mut amp, &mut buf, &|a| a.queue.is_empty());
        assert!(!amp.one_k);
        // POWER ON goes back to the remembered protocol and stays there while the amp starts.
        until(&mut amp, &mut buf, &|a| a.one_k);
        amp.run_command("power_on").unwrap();
        assert!(!amp.one_k && !amp.power_steps.is_empty());
        let t = Instant::now();
        while t.elapsed() < Duration::from_millis(300) {
            amp.tick(&mut buf);
            assert!(!amp.one_k);
        }
        // No answer: the other type's sequence, on its protocol, until the lines are released.
        amp.power_steps.clear();
        amp.power_retry = Some(Instant::now());
        amp.tick(&mut buf);
        assert!(amp.one_k && amp.power_retrying && amp.power_retry.is_none());
        let t = Instant::now();
        while t.elapsed() < Duration::from_millis(100) {
            amp.tick(&mut buf);
            assert!(amp.one_k && amp.dtr_held);
        }
        sim(&|s| assert_eq!(s.dtr.last(), Some(&true)));
        amp.release_lines();
        sim(&|s| assert_eq!(s.dtr.last(), Some(&false)));
        // Then both are tried again.
        until(&mut amp, &mut buf, &|a| !a.one_k);
        until(&mut amp, &mut buf, &|a| a.one_k);
        amp.power_on_until = None;
        // The amp on the port is a 1K-FA now.
        sim(&|s| s.off = false);
        until(&mut amp, &mut buf, &|a| a.online);
        assert_eq!((amp.known, amp.snapshot()["baud"].as_u64()), (Some(true), Some(9600)));
        assert!(saved().contains(r#""ampProtocol": "1k""#));
        // And back to a newer model, which ACKs the 1K-FA's status request but isn't one.
        sim(&|s| s.newer = true);
        until(&mut amp, &mut buf, &|a| !a.online);
        until(&mut amp, &mut buf, &|a| a.online);
        assert_eq!((amp.known, amp.status.as_ref().unwrap().model.as_str()), (Some(false), "13K"));
        assert!(saved().contains(r#""ampProtocol": "fa""#));
        // All on one open port: opening it could pulse DTR.
        sim(&|s| assert_eq!(s.opens, 1));
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// READ FIRMWARE on a 1K-FA: through the CAT report, and back to the home screen.
    fn reads_the_1k_release(code: u8) {
        let release = [0x07, 0x07, 0x07, b'M'];
        *SIM.lock().unwrap() = Some(Sim { code, release, ..Default::default() });
        let mut amp = test_amp("1k-release");
        amp.cfg.serial_port = "SIM".into();
        amp.cfg.amp_protocol = "1k".into();
        (amp.one_k, amp.known) = (true, Some(true));
        amp.opener = open_sim;
        let mut buf = [0u8; 256];
        let t = Instant::now();
        while !amp.online {
            assert!(t.elapsed() < Duration::from_secs(5), "timed out");
            amp.tick(&mut buf);
        }
        let set = |f: &dyn Fn(&mut Sim)| f(SIM.lock().unwrap().as_mut().unwrap());
        let keys = || std::mem::take(&mut SIM.lock().unwrap().as_mut().unwrap().keys);
        let home = || SIM.lock().unwrap().as_ref().unwrap().report == 0;
        let ask = json!({ "action": "identify", "refresh": true });
        keys();

        // The report stays open: CAT, CAT, CAT walks through it and home.
        let v = amp.settings(ask.clone());
        assert_eq!((v["ok"].as_bool(), v["info"]["firmware"].as_str(), v.get("note")), (Some(true), Some("07_07_07_M"), None), "{v}");
        assert_eq!((keys(), home()), (vec![0x2c; 3], true));
        let info = &amp.snapshot()["ampInfo"];
        assert_eq!((info["firmware"].as_str(), info["model"].as_str()), (Some("07_07_07_M"), Some("EXPERT 1K-FA")));
        assert_eq!(info["series"], if code == 0x80 { "First Series" } else { "Second or Third Series" });
        // Known already: no keys without refresh.
        assert_eq!(amp.settings(json!({ "action": "identify" }))["ok"], true);
        assert!(keys().is_empty());

        // The report closes by itself, as when the key is let go: one CAT is all.
        set(&|s| s.report_closes = Some(2));
        assert_eq!(amp.settings(ask.clone())["info"]["firmware"], "07_07_07_M");
        assert_eq!((keys(), home()), (vec![0x2c], true));
        set(&|s| s.report_closes = None);

        // Opened on the front panel: read without a key, and left open.
        set(&|s| s.report = 2);
        assert_eq!(amp.settings(ask.clone())["info"]["firmware"], "07_07_07_M");
        assert!(keys().is_empty() && !home());
        set(&|s| s.report = 0);

        // No valid release: the report is closed again, and nothing is shown as the firmware.
        set(&|s| s.release = [0x07, 0x0a, 0x07, b'M']);
        let v = amp.settings(ask.clone());
        assert!(v["ok"] == false && v["error"].as_str().unwrap().contains("07 0A 07 4D"), "{v}");
        assert_eq!((keys(), home()), (vec![0x2c; 3], true));
        assert!(amp.snapshot()["ampInfo"].is_null());
        set(&|s| s.release = release);

        // CAT does nothing, or opens something else: one key, then stop.
        set(&|s| s.cat_dead = true);
        assert!(amp.settings(ask.clone())["error"].as_str().unwrap().contains("did not show"));
        assert_eq!(keys(), vec![0x2c]);
        set(&|s| (s.cat_dead, s.cat_strays) = (false, true));
        assert!(amp.settings(ask.clone())["error"].as_str().unwrap().contains("did not open"));
        assert_eq!(keys(), vec![0x2c]);

        // Refused without a key: a menu is open, the amp is in OPERATE, or another job is asked for.
        assert!(amp.settings(ask.clone())["error"].as_str().unwrap().contains("a menu is open"));
        set(&|s| (s.menu, s.cat_strays, s.operate) = (false, false, true));
        assert!(amp.settings(ask.clone())["error"].as_str().unwrap().contains("left STANDBY"));
        set(&|s| s.operate = false);
        assert_eq!(amp.settings(json!({ "action": "readAll" }))["kind"], "refused");
        assert!(keys().is_empty());
    }

    fn detect_and_run_keys(code: u8) {
        *SIM.lock().unwrap() = Some(Sim { code, ..Default::default() });
        let dir = std::env::temp_dir().join(format!("spe-amp-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let cfg_path = dir.join("config.json");
        std::fs::write(&cfg_path, r#"{ "serialPort": "SIM" }"#).unwrap();
        let mut cfg = Config::default();
        cfg.serial_port = "SIM".into();
        cfg.response_timeout_ms = 15;
        cfg.poll_ms = config::PollMs { tx: 20, operate: 20, standby: 20, offline: 10 };
        let (feed, _) = broadcast::channel(64);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let host = Host { about: json!({ "version": "test" }), service: true };
        let mut amp = Amp::new(cfg, cfg_path.clone(), out, host);
        amp.opener = open_sim;
        assert!(amp.known.is_none() && !amp.one_k);
        let mut buf = [0u8; 256];
        let until = |amp: &mut Amp, buf: &mut [u8], what: &dyn Fn(&Amp) -> bool| {
            let t = Instant::now();
            while !what(amp) {
                assert!(t.elapsed() < Duration::from_secs(5), "timed out");
                amp.tick(buf);
            }
        };
        // Starts on the newer models' protocol at 115200, gets no answer, moves to the 1K-FA's.
        until(&mut amp, &mut buf, &|a| a.online);
        assert!(amp.one_k && amp.known == Some(true));
        assert_eq!(SIM.lock().unwrap().as_ref().unwrap().baud, 9600);
        let st = amp.status.as_ref().unwrap();
        assert_eq!((st.model.as_str(), st.band.as_str(), st.operate), ("10K", "20m", false));
        assert_eq!((st.alarm.as_str(), st.warning.as_str(), amp.stats.bad_frames), ("N", "N", 0));
        assert_eq!(amp.tune_led, Some(false));
        let saved = std::fs::read_to_string(&cfg_path).unwrap();
        assert!(saved.contains(r#""ampProtocol": "1k""#), "{saved}");
        // OPERATE goes out as KEY_ON + 0x1C, and the STATUS that answers it shows OPERATE.
        amp.run_command("operate").unwrap();
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| s.operate));
        assert_eq!(SIM.lock().unwrap().as_ref().unwrap().keys, vec![0x1c]);
        assert!(amp.run_command("backlight_on").unwrap_err().contains("not available on the 1K-FA"));
        // Clients can't open the menus.
        assert!(amp.run_command("set").unwrap_err().contains("not available"));
        assert!(amp.run_command("cat").unwrap_err().contains("not available"));
        // Stuck in a menu: OPERATE is ignored, so the server presses DISPLAY and OPERATE again.
        amp.operate_wait = Duration::from_millis(150);
        amp.menu_exit_wait = Duration::from_millis(50);
        amp.run_command("operate").unwrap(); // back to STANDBY
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| !s.operate));
        SIM.lock().unwrap().as_mut().unwrap().menu = true;
        amp.run_command("operate").unwrap();
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| s.operate) && a.operate_watch.is_none());
        assert_eq!(SIM.lock().unwrap().as_ref().unwrap().keys, vec![0x1c, 0x1c, 0x1c, 0x1b, 0x1c]);
        // Going to STANDBY is never retried, and an OPERATE that works presses nothing more.
        amp.run_command("operate").unwrap();
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| !s.operate));
        assert!(amp.operate_watch.is_none());
        amp.run_command("operate").unwrap();
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| s.operate));
        let t = Instant::now();
        while t.elapsed() < Duration::from_millis(300) {
            amp.tick(&mut buf);
        }
        assert!(amp.operate_watch.is_none());
        assert_eq!(SIM.lock().unwrap().as_ref().unwrap().keys.len(), 7);
        // Refused with no menu open: no DISPLAY (it would only flip the page); the clients are told.
        amp.run_command("operate").unwrap(); // back to STANDBY
        until(&mut amp, &mut buf, &|a| a.status.as_ref().is_some_and(|s| !s.operate));
        SIM.lock().unwrap().as_mut().unwrap().refuse = true;
        let mut feed = amp.out.feed.subscribe();
        amp.run_command("operate").unwrap();
        until(&mut amp, &mut buf, &|a| a.operate_watch.is_none());
        assert_eq!(SIM.lock().unwrap().as_ref().unwrap().keys[7..], [0x1c, 0x1c]);
        let mut refused = false;
        while let Ok(m) = feed.try_recv() {
            refused |= m.contains("OPERATE refused");
        }
        assert!(refused);
        // Temperature unit: guessed °C from the 1K-FA's 30; a setting overrides it and is saved.
        assert_eq!(amp.snapshot()["tempUnit"], "C");
        assert_eq!(amp.snapshot()["status"]["profile"]["tempHot"], 75);
        amp.set_temp_unit("f").unwrap();
        let snap = amp.snapshot();
        assert_eq!((snap["tempUnit"].as_str(), snap["tempUnitSetting"].as_str()), (Some("F"), Some("F")));
        assert_eq!(snap["status"]["profile"]["tempHot"], 167);
        assert!(std::fs::read_to_string(&cfg_path).unwrap().contains(r#""tempUnit": "F""#));
        assert!(amp.set_temp_unit("K").is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }
}

/// Advice after the port failed to open, or "" when there's nothing useful to say.
fn open_hint(path: &str, err: &str, service: bool) -> String {
    let e = err.to_lowercase();
    // Windows says "Access is denied" when another program has the port open.
    if crate::d2xx::serial_of(path).is_some() {
        return d2xx_hint(&e, service);
    }
    if e.contains("busy") || e.contains("exclusive lock") || e.contains("access is denied") {
        return if service {
            "Another program has the port open".into()
        } else {
            "Another program has the port open (the SPE Dashboard server, VSPE or a terminal program): \
             close it, or connect through the server instead"
                .into()
        };
    }
    if e.contains("permission denied") {
        return perm_hint(path, service);
    }
    String::new()
}

/// Advice when an FTDI D2XX (USB ID) connection won't open.
fn d2xx_hint(e: &str, service: bool) -> String {
    if e.contains("busy") {
        if service {
            "The amp's FTDI chip is open in another program (SPE's Term, or the SPE Dash app in local mode)".into()
        } else {
            "The amp's FTDI chip is open in another program (the SPE Dashboard server, SPE's Term or another app): \
             close it, or connect through the server instead"
                .into()
        }
    } else if e.contains("not found") && !e.contains("dll") {
        "Check the amp's USB cable, and that the serial number is the amp's FTDI chip".into()
    } else {
        String::new()
    }
}

/// After "Permission denied" on Linux: who owns the port and which groups this program runs with,
/// so the log says what to fix (e.g. "owned by root:plugdev, mode 660; running with groups dialout").
#[cfg(target_os = "linux")]
fn perm_hint(path: &str, service: bool) -> String {
    use std::os::unix::fs::MetadataExt;
    let Ok(md) = std::fs::metadata(path) else { return String::new() };
    let groups = std::fs::read_to_string("/etc/group").unwrap_or_default();
    let name = |gid: u32| {
        groups
            .lines()
            .find_map(|l| {
                let f: Vec<&str> = l.split(':').collect();
                (f.len() > 2 && f[2] == gid.to_string()).then(|| f[0].to_string())
            })
            .unwrap_or_else(|| gid.to_string())
    };
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let mine: Vec<String> = status
        .lines()
        .find_map(|l| l.strip_prefix("Groups:"))
        .unwrap_or("")
        .split_whitespace()
        .filter_map(|g| g.parse().ok())
        .map(name)
        .collect();
    let mine = if mine.is_empty() { "none".to_string() } else { mine.join(" ") };
    let owner = if md.uid() == 0 { "root".to_string() } else { md.uid().to_string() };
    let group = name(md.gid());
    let fix = if service {
        format!("Add group {group} to the service (SupplementaryGroups=)")
    } else {
        format!("Run: sudo usermod -aG {group} $USER, then log out and back in")
    };
    format!("The port is owned by {owner}:{group}, mode {:o}; this program runs with groups: {mine}. {fix}", md.mode() & 0o777)
}
#[cfg(not(target_os = "linux"))]
fn perm_hint(_: &str, _: bool) -> String {
    String::new()
}

#[cfg(test)]
mod lab_tests {
    //! The settings engine through the whole amp link (Ctl::Settings, key ACKs, RCU_ON frames)
    //! against SPE Menu Lab on a fake serial port. Skipped unless SPE_LAB is set.
    use super::*;
    use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, StopBits};
    use std::io::{BufRead, BufReader};
    use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};

    struct Lab {
        _child: Child,
        tx: ChildStdin,
        rx: BufReader<ChildStdout>,
        out: VecDeque<u8>,
        inbuf: Vec<u8>,
        /// Fault injection, as seen on the real amp:
        /// the screen from before the next key arrives after its ACK (a reply still on its way);
        stale_next: bool,
        /// the next key shows on the LCD only after this many more frames (slow redraw);
        slow_next: u32,
        lag: (u32, Vec<u8>),
        /// the home screen shows CAT ERROR;
        cat_err: bool,
        /// CAT ERROR appears after this many keys: the amp drops to its home screen.
        kick_at: Option<u32>,
        keys: u32,
    }
    static LAB: Mutex<Option<Lab>> = Mutex::new(None);

    impl Lab {
        fn call(&mut self, cmd: &str) -> Vec<u8> {
            writeln!(self.tx, "{cmd}").unwrap();
            self.tx.flush().unwrap();
            let mut s = String::new();
            self.rx.read_line(&mut s).unwrap();
            let s = s.trim();
            assert!(!s.starts_with('E'), "lab: {s}");
            (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap()).collect()
        }
        fn status() -> Vec<u8> {
            // 1.3K in STANDBY, RX (as protocol.rs's recorded STATUS).
            let mut data = b",13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,".to_vec();
            data.resize(67, b' ');
            let sum: u32 = data.iter().map(|&b| b as u32).sum();
            let mut f = vec![0xaa, 0xaa, 0xaa, 0x43];
            f.extend(&data);
            f.extend([(sum & 0xff) as u8, (sum >> 8) as u8, b',', 0x0d, 0x0a]);
            f
        }
        fn packet(&mut self, code: u8) {
            match code {
                protocol::STATUS => self.out.extend(Self::status()),
                protocol::RCU_ON => {
                    let mut f = if self.lag.0 > 0 {
                        self.lag.0 -= 1;
                        self.lag.1.clone()
                    } else {
                        self.call("s")
                    };
                    if crate::menu::screen::rows(&f).concat().contains("STORING DATA") {
                        f = self.call("a"); // the lab has no timers: finish the save now
                    }
                    if self.cat_err && crate::menu::screen::title(&f) == "HOME" {
                        // As the firmware draws it: rows 1-3 cleared, the message on row 2.
                        for r in 1..4 {
                            let text = if r == 2 { " CAT ERROR" } else { "" };
                            for c in 0..40 {
                                f[9 + r * 40 + c] = text.as_bytes().get(c).map_or(0, |b| b - 32);
                            }
                        }
                    }
                    self.out.extend(f);
                }
                k => {
                    let old = self.call("s");
                    self.call(&format!("p {k:02x}"));
                    self.keys += 1;
                    if self.kick_at == Some(self.keys) {
                        self.call("p 0c"); // back to the home screen (DISPLAY leaves the pages read)
                        self.cat_err = true;
                    }
                    self.out.extend([0xaa, 0xaa, 0xaa, 0x01, k, k]);
                    if std::mem::take(&mut self.stale_next) {
                        self.out.extend(old.clone());
                    }
                    if self.slow_next > 0 {
                        self.lag = (std::mem::take(&mut self.slow_next), old);
                    }
                }
            }
        }
    }

    struct LabPort;
    impl Read for LabPort {
        fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
            let mut g = LAB.lock().unwrap();
            let l = g.as_mut().unwrap();
            if l.out.is_empty() {
                drop(g);
                std::thread::sleep(Duration::from_millis(2));
                return Err(std::io::ErrorKind::TimedOut.into());
            }
            let n = buf.len().min(l.out.len());
            for b in buf.iter_mut().take(n) {
                *b = l.out.pop_front().unwrap();
            }
            Ok(n)
        }
    }
    impl Write for LabPort {
        fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
            let mut g = LAB.lock().unwrap();
            let l = g.as_mut().unwrap();
            l.inbuf.extend(b);
            while l.inbuf.len() >= 6 {
                if l.inbuf[..4] != [0x55, 0x55, 0x55, 0x01] {
                    l.inbuf.remove(0);
                    continue;
                }
                let code = l.inbuf[4];
                l.inbuf.drain(..6);
                l.packet(code);
            }
            Ok(b.len())
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }
    impl SerialPort for LabPort {
        fn name(&self) -> Option<String> { Some("LAB".into()) }
        fn baud_rate(&self) -> serialport::Result<u32> { Ok(115200) }
        fn data_bits(&self) -> serialport::Result<DataBits> { Ok(DataBits::Eight) }
        fn flow_control(&self) -> serialport::Result<FlowControl> { Ok(FlowControl::None) }
        fn parity(&self) -> serialport::Result<Parity> { Ok(Parity::None) }
        fn stop_bits(&self) -> serialport::Result<StopBits> { Ok(StopBits::One) }
        fn timeout(&self) -> Duration { Duration::from_millis(10) }
        fn set_baud_rate(&mut self, _: u32) -> serialport::Result<()> { Ok(()) }
        fn set_data_bits(&mut self, _: DataBits) -> serialport::Result<()> { Ok(()) }
        fn set_flow_control(&mut self, _: FlowControl) -> serialport::Result<()> { Ok(()) }
        fn set_parity(&mut self, _: Parity) -> serialport::Result<()> { Ok(()) }
        fn set_stop_bits(&mut self, _: StopBits) -> serialport::Result<()> { Ok(()) }
        fn set_timeout(&mut self, _: Duration) -> serialport::Result<()> { Ok(()) }
        fn write_request_to_send(&mut self, _: bool) -> serialport::Result<()> { Ok(()) }
        fn write_data_terminal_ready(&mut self, _: bool) -> serialport::Result<()> { Ok(()) }
        fn read_clear_to_send(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_data_set_ready(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_ring_indicator(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn read_carrier_detect(&mut self) -> serialport::Result<bool> { Ok(false) }
        fn bytes_to_read(&self) -> serialport::Result<u32> { Ok(0) }
        fn bytes_to_write(&self) -> serialport::Result<u32> { Ok(0) }
        fn clear(&self, _: ClearBuffer) -> serialport::Result<()> { Ok(()) }
        fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> { Ok(Box::new(LabPort)) }
        fn set_break(&self) -> serialport::Result<()> { Ok(()) }
        fn clear_break(&self) -> serialport::Result<()> { Ok(()) }
    }
    fn open_lab(_: &str, _: u32, _: &mut crate::lab::Clock) -> serialport::Result<Box<dyn SerialPort>> {
        Ok(Box::new(LabPort))
    }

    #[test]
    fn settings_jobs_through_the_amp_link() {
        if std::env::var("SPE_LAB").is_err() {
            return;
        }
        let dir = std::env::temp_dir().join(format!("spe-amp-lab-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let _ = std::fs::remove_file(dir.join("ee.json"));
        let tools = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../tools/menu-settings");
        // MENU_LAB_AMP_BUILD picks another Menu Lab build (default 0, the 1.3K-FA 09_11_21_B_V3).
        let build: usize = std::env::var("MENU_LAB_AMP_BUILD").ok().and_then(|b| b.parse().ok()).unwrap_or(0);
        let want = crate::menu::Library::by_build(build).expect("Menu Lab build");
        let mut child = Command::new(std::env::var("PYTHON").unwrap_or("python3".into()))
            .args(["lab_bridge.py", &build.to_string()])
            .arg(dir.join("ee.json"))
            .current_dir(tools)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let (tx, rx) = (child.stdin.take().unwrap(), BufReader::new(child.stdout.take().unwrap()));
        *LAB.lock().unwrap() = Some(Lab {
            _child: child,
            tx,
            rx,
            out: VecDeque::new(),
            inbuf: Vec::new(),
            stale_next: false,
            slow_next: 0,
            lag: (0, Vec::new()),
            cat_err: false,
            kick_at: None,
            keys: 0,
        });

        let mut cfg = Config::default();
        cfg.serial_port = "LAB".into();
        cfg.amp_protocol = "newer".into();
        let (feed, mut sub) = broadcast::channel(4096);
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
        let host = Host { about: json!({ "version": "test", "local": true }), service: false };
        let mut amp = Amp::new(cfg, dir.join("config.json"), out.clone(), host);
        amp.opener = open_lab;
        let (ctl, crx) = std::sync::mpsc::channel();
        let h = std::thread::spawn(move || amp.run(crx));
        let ask = |req: Value| {
            let (t, r) = oneshot::channel();
            ctl.send(Ctl::Settings(req, t)).unwrap();
            r.blocking_recv().unwrap()
        };
        let t = Instant::now();
        while !serde_json::from_str::<Value>(&out.latest.lock().unwrap()).map(|v| v["online"] == true).unwrap_or(false) {
            assert!(t.elapsed() < Duration::from_secs(5), "amp never came online");
            std::thread::sleep(Duration::from_millis(20));
        }
        let id = ask(json!({ "action": "identify" }));
        assert_eq!((id["ok"].as_bool(), id["firmware"].as_str()), (Some(true), Some(want.firmware.as_str())), "{id}");
        assert_eq!(id["build"], build, "{id}");
        let backup = ask(json!({ "action": "readAll" }));
        assert_eq!(backup["ok"], true, "{backup}");
        let mut progress = 0;
        while let Ok(m) = sub.try_recv() {
            if m.contains("settingsProgress") {
                progress += 1;
            }
        }
        assert!(progress > 10, "progress messages: {progress}");
        let grid = "SET ANTENNA ON BANK \"A\"";
        let r = ask(json!({ "action": "apply", "changes": [[grid, "SET 1st ANTENNA ON 20m BAND", "2"], ["MAIN", "KEYBOARD BEEP On/Off", "On"]] }));
        assert_eq!(r["ok"], true, "{r}");
        let now = ask(json!({ "action": "read" }));
        assert_eq!(now["pages"][grid]["SET 1st ANTENNA ON 20m BAND"], "2");
        let bad = ask(json!({ "action": "apply", "changes": [[grid, "SET 2nd ANTENNA ON 20m BAND", "2"]] }));
        assert_eq!((bad["ok"].as_bool(), bad["kind"].as_str()), (Some(false), Some("conflict")), "{bad}");
        let mut b = backup.clone();
        for k in ["ok", "build"] {
            b.as_object_mut().unwrap().remove(k);
        }
        let r = ask(json!({ "action": "restoreAll", "backup": b }));
        assert_eq!(r["ok"], true, "{r}");
        let again = ask(json!({ "action": "readAll" }));
        assert_eq!(again["scopes"], backup["scopes"]);
        assert_eq!(again["cat"], backup["cat"]);

        let lab = |f: &dyn Fn(&mut Lab)| f(LAB.lock().unwrap().as_mut().unwrap());
        let cat_error = || serde_json::from_str::<Value>(&out.latest.lock().unwrap()).map(|v| v["catError"] == true).unwrap_or(false);
        let wait_for = |want: bool| {
            let t = Instant::now();
            while cat_error() != want {
                assert!(t.elapsed() < Duration::from_secs(5), "catError never became {want}");
                std::thread::sleep(Duration::from_millis(20));
            }
        };
        // A screen from before the key that arrives after its ACK, and a slow redraw: the 21 Dec
        // failures ("CAT showed HOME, not the CAT report"). The read must still be right.
        lab(&|l| l.stale_next = true);
        let r = ask(json!({ "action": "identify", "refresh": true }));
        assert_eq!(r["ok"], true, "stale frame: {r}");
        lab(&|l| l.slow_next = 3);
        let r = ask(json!({ "action": "identify", "refresh": true }));
        assert_eq!(r["ok"], true, "slow redraw: {r}");
        lab(&|l| l.slow_next = 2);
        let r = ask(json!({ "action": "readAll" }));
        assert_eq!((r["ok"].as_bool(), &r["scopes"]), (Some(true), &backup["scopes"]), "slow redraw: {r}");

        // CAT ERROR on the home screen: refused before any key, and seen in status.
        lab(&|l| l.cat_err = true);
        let keys = LAB.lock().unwrap().as_ref().unwrap().keys;
        let r = ask(json!({ "action": "readAll" }));
        assert_eq!(r["kind"], "caterror", "{r}");
        assert_eq!(r["error"], crate::menu::jobs::CAT_ERROR_FIRST, "{r}");
        assert_eq!(LAB.lock().unwrap().as_ref().unwrap().keys, keys, "no key while CAT ERROR shows");
        wait_for(true);
        lab(&|l| l.cat_err = false);
        wait_for(false);
        // CAT ERROR part way through a read: it stops and says why; once cleared the read is right.
        lab(&|l| l.kick_at = Some(l.keys + 12));
        let r = ask(json!({ "action": "readAll" }));
        assert_eq!(r["kind"], "caterror", "{r}");
        assert_eq!(r["error"], crate::menu::jobs::CAT_ERROR_FIRST, "{r}");
        wait_for(true);
        lab(&|l| l.cat_err = false);
        wait_for(false);
        let r = ask(json!({ "action": "readAll" }));
        assert_eq!((r["ok"].as_bool(), &r["scopes"], &r["cat"]), (Some(true), &backup["scopes"], &backup["cat"]), "{r}");
        let _ = h;
    }
}
