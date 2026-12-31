//! Hotkeys: key combinations that press the amp's keys while another program is in front.
//! Set up under MENU > KEYS > HOTKEYS; off until switched on, since a combination registered here
//! stops working in every other program.
//!
//! Windows, macOS and Linux under X11. Wayland doesn't let a program take keys system-wide.

use crate::net::{Net, Presser, Shared, TuneView};
use eframe::egui;
use global_hotkey::hotkey::HotKey;
use global_hotkey::{GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};
use std::sync::mpsc::{channel, Receiver};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Action {
    /// OPERATE / STANDBY, whichever it isn't in.
    Operate,
    Tune,
    /// POWER ON, or SWITCH OFF when pressed twice.
    OnOff,
    /// A key with nothing special about it: the server's name for it.
    Key(&'static str),
}

/// (action, name in the settings file, name on screen, letter of the default combination). Only the
/// two used most have one: a combination held here is lost to other programs.
pub const ACTIONS: [(Action, &str, &str, Option<char>); 8] = [
    (Action::Operate, "operate", "OPERATE / STANDBY", Some('O')),
    (Action::Key("power"), "level", "POWER LEVEL", Some('P')),
    (Action::Key("band_down"), "band_down", "BAND −", None),
    (Action::Key("band_up"), "band_up", "BAND +", None),
    (Action::Key("input"), "input", "INPUT", None),
    (Action::Key("antenna"), "antenna", "ANT", None),
    (Action::Tune, "tune", "TUNE", None),
    (Action::OnOff, "on_off", "AMP ON / OFF", None),
];

const ALT: &str = if cfg!(target_os = "macos") { "Option" } else { "Alt" };

/// How long OPERATE or STANDBY may take. The server leaves an open amp menu first if it has to.
const MODE_WAIT: Duration = Duration::from_secs(8);
/// How long an amp may take to answer after POWER ON.
const ON_WAIT: Duration = Duration::from_secs(10);
/// Switching off takes a second press within this time, in place of the window's question.
const OFF_CONFIRM: Duration = Duration::from_secs(3);

#[derive(Serialize, Deserialize, Clone, Default, PartialEq)]
#[serde(default)]
pub struct Saved {
    pub on: bool,
    /// Only what the user changed: name -> combination ("" for none).
    pub keys: BTreeMap<String, String>,
}

impl Saved {
    /// The combination for ACTIONS[i], as text ("" for none).
    pub fn combo(&self, i: usize) -> String {
        let (_, name, _, letter) = ACTIONS[i];
        // Three modifiers: Ctrl+Alt alone is AltGr, which types letters on many keyboards.
        self.keys.get(name).cloned().unwrap_or_else(|| letter.map_or(String::new(), |l| format!("Ctrl+{ALT}+Shift+{l}")))
    }
    pub fn set(&mut self, i: usize, combo: String) {
        self.keys.insert(ACTIONS[i].1.into(), combo);
    }
    /// The other action that has this combination.
    pub fn used_by(&self, i: usize, combo: &str) -> Option<&'static str> {
        (0..ACTIONS.len()).find(|&j| j != i && self.combo(j) == combo).map(|j| ACTIONS[j].2)
    }
}

/// A key press in the window as a combination, or what is wrong with it. None: not a key that
/// can be used.
fn combo_of(m: egui::Modifiers, key: egui::Key, physical: Option<egui::Key>) -> Option<Result<String, String>> {
    use egui::Key::*;
    let usable = |k: egui::Key| {
        let n = k.name();
        let one = n.len() == 1 && n.as_bytes()[0].is_ascii_alphanumeric();
        one || function_key(k).is_some_and(|f| f <= 24)
            || matches!(k, Space | Home | End | PageUp | PageDown | Insert | Delete | ArrowUp | ArrowDown | ArrowLeft | ArrowRight)
    };
    // The Mac registers a key by its place on the keyboard; the others by its letter. A digit with
    // Shift arrives as its symbol: then its place counts too.
    let (first, second) = if cfg!(target_os = "macos") { (physical, Some(key)) } else { (Some(key), physical) };
    let k = first.filter(|&k| usable(k)).or(second.filter(|&k| usable(k)))?;
    // F13 and up do nothing in other programs, and pedals and macro keyboards can send them.
    if !(m.ctrl || m.alt || m.mac_cmd) && function_key(k).is_none_or(|f| f < 13) {
        return Some(Err(format!("Add Ctrl or {ALT}: {} alone would stop working in other programs.", k.name())));
    }
    let mut s = String::new();
    for (on, name) in [(m.ctrl, "Ctrl"), (m.alt, ALT), (m.shift, "Shift"), (m.mac_cmd, "Cmd")] {
        if on {
            s += name;
            s += "+";
        }
    }
    Some(Ok(s + k.name()))
}

fn function_key(k: egui::Key) -> Option<u32> {
    k.name().strip_prefix('F').and_then(|n| n.parse().ok())
}

/// The combination pressed this frame. Its events are taken away, so they do nothing else.
fn pressed_combo(ctx: &egui::Context) -> Option<Result<String, String>> {
    ctx.input_mut(|i| {
        let mods = i.modifiers;
        let mut got = None;
        i.events.retain(|e| {
            let c = match e {
                egui::Event::Key { key, physical_key, pressed: true, modifiers, .. } if *key != egui::Key::Escape => {
                    combo_of(*modifiers, *key, *physical_key)
                }
                // With Ctrl these arrive as the clipboard actions.
                egui::Event::Copy => combo_of(mods, egui::Key::C, None),
                egui::Event::Cut => combo_of(mods, egui::Key::X, None),
                egui::Event::Paste(_) => combo_of(mods, egui::Key::V, None),
                _ => return true,
            };
            got = got.take().or(c);
            false
        });
        got
    })
}

/// Why hotkeys can't work on this system.
fn unavailable() -> Option<&'static str> {
    (cfg!(target_os = "linux") && std::env::var_os("WAYLAND_DISPLAY").is_some())
        .then_some("Not available here: this desktop uses Wayland, which doesn't let programs have system-wide hotkeys. They work in an X11 (Xorg) session.")
}

pub struct Hotkeys {
    /// Made when hotkeys are first switched on, on the window's thread, and then kept.
    manager: Option<GlobalHotKeyManager>,
    registered: Vec<HotKey>,
    /// What `registered` was made from; None while the user picks a combination.
    applied: Option<Saved>,
    by_id: Arc<Mutex<HashMap<u32, Action>>>,
    /// Per action, why its combination doesn't work.
    pub problems: [Option<String>; ACTIONS.len()],
    pub unavailable: Option<String>,
    /// The action a new combination is being picked for.
    pub picking: Option<usize>,
    pub note: String,
}

impl Hotkeys {
    pub fn new(net: &Net, ctx: &egui::Context) -> Self {
        let by_id = Arc::new(Mutex::new(HashMap::new()));
        let (tx, rx) = channel();
        let ids = by_id.clone();
        GlobalHotKeyEvent::set_event_handler(Some(move |e: GlobalHotKeyEvent| {
            if e.state == HotKeyState::Pressed {
                if let Some(&a) = ids.lock().unwrap().get(&e.id) {
                    let _ = tx.send(a);
                }
            }
        }));
        let (shared, presser, ctx) = (net.shared.clone(), net.presser(), ctx.clone());
        std::thread::spawn(move || run(rx, &shared, &presser, &ctx));
        Self {
            manager: None,
            registered: Vec::new(),
            applied: None,
            by_id,
            problems: Default::default(),
            unavailable: unavailable().map(String::from),
            picking: None,
            note: String::new(),
        }
    }

    /// Takes the saved combinations, if they changed. None are held while the user picks a new
    /// one: the system would swallow the keys.
    pub fn sync(&mut self, saved: &Saved) {
        let want = self.picking.is_none().then(|| saved.clone());
        if want == self.applied || self.unavailable.is_some() {
            return;
        }
        if let Some(m) = &self.manager {
            for k in self.registered.drain(..) {
                let _ = m.unregister(k);
            }
        }
        self.by_id.lock().unwrap().clear();
        self.problems = Default::default();
        self.applied = want;
        if self.picking.is_some() || !saved.on {
            return;
        }
        if self.manager.is_none() {
            match GlobalHotKeyManager::new() {
                Ok(m) => self.manager = Some(m),
                Err(e) => {
                    spe_core::log!("hotkeys: {e}");
                    self.unavailable = Some(format!("Not available here: {e}"));
                    return;
                }
            }
        }
        let Some(m) = &self.manager else { return };
        for (i, a) in ACTIONS.iter().enumerate() {
            let combo = saved.combo(i);
            if combo.is_empty() {
                continue;
            }
            let r = combo.parse::<HotKey>().map_err(|e| e.to_string()).and_then(|k| {
                m.register(k).map(|()| k).map_err(|e| match e {
                    global_hotkey::Error::AlreadyRegistered(_) => "taken by another program".into(),
                    e => e.to_string(),
                })
            });
            match r {
                Ok(k) => {
                    self.by_id.lock().unwrap().insert(k.id(), a.0);
                    self.registered.push(k);
                }
                Err(e) => {
                    spe_core::log!("hotkeys: {combo} for {}: {e}", a.2);
                    self.problems[i] = Some(e);
                }
            }
        }
    }

    /// While a combination is being picked: takes the one pressed.
    pub fn pick(&mut self, ctx: &egui::Context, saved: &mut Saved) {
        let Some(i) = self.picking else { return };
        match pressed_combo(ctx) {
            None => {}
            Some(Err(e)) => self.note = e,
            Some(Ok(c)) => match saved.used_by(i, &c) {
                Some(other) => self.note = format!("{c} is already used for {other}."),
                None => {
                    saved.set(i, c);
                    self.picking = None;
                    self.note.clear();
                }
            },
        }
    }
}

/// An OPERATE or STANDBY that hasn't worked yet. The amp's key is a toggle, so a second press
/// meanwhile would undo the first.
struct Pending {
    want: bool,
    until: Instant,
    fails: u64,
}

#[derive(Default)]
struct Keys {
    pending: Option<Pending>,
    /// POWER ON was pressed: until when to wait for the amp.
    on_until: Option<Instant>,
    /// Switching off was asked for once: until when a second press confirms it.
    off_until: Option<Instant>,
}

impl Keys {
    /// The key to press for a hotkey: none if there is nothing to do, or why it can't be pressed.
    fn hotkey(&mut self, a: Action, sh: &Shared, now: Instant) -> Result<Option<&'static str>, &'static str> {
        let Some(m) = sh.msg.as_ref().filter(|_| sh.ws_up) else { return Err("SPE Dash isn't connected to its server") };
        if m["portOpen"] != true {
            return Err("the amp's port isn't open");
        }
        let power = m["powerState"].as_str().unwrap_or_default();
        if matches!(power, "shutting_down" | "waiting_off") {
            return Err("the amp is still switching off");
        }
        let live = m["online"] == true && m["status"].is_object();
        let confirmed = self.off_until.take().is_some_and(|t| now < t);
        if a == Action::OnOff {
            if live || power == "lcd_only" {
                self.on_until = None;
                if confirmed {
                    return Ok(Some("switch_off"));
                }
                self.off_until = Some(now + OFF_CONFIRM);
                return Err("press it again within 3 seconds to switch the amp OFF");
            }
            if self.on_until.is_some_and(|t| now < t) {
                return Ok(None);
            }
            // The amp may be on and just hasn't answered yet.
            if m["connecting"] == true {
                return Err("still connecting to the amp");
            }
            self.on_until = Some(now + ON_WAIT);
            return Ok(Some("power_on"));
        }
        if !live {
            return Err("the amp isn't on");
        }
        let operate = m["status"]["operate"] == true;
        if let Action::Key(k) = a {
            return Ok(Some(k));
        }
        if a == Action::Tune {
            // While a tune runs, TUNE cancels it.
            return if sh.tune != TuneView::Idle {
                Ok(Some("tune"))
            } else if operate {
                Err("TUNE works only in STANDBY")
            } else if m["status"]["tx"] == true {
                Err("stop transmitting before TUNE")
            } else {
                Ok(Some("tune"))
            };
        }
        let waiting = self.pending.as_ref().is_some_and(|p| {
            let failed = sh.key_fail.0 != p.fails && sh.key_fail.1.starts_with("OPERATE");
            operate != p.want && now < p.until && !failed
        });
        if waiting {
            return Ok(None);
        }
        self.pending = Some(Pending { want: !operate, until: now + MODE_WAIT, fails: sh.key_fail.0 });
        Ok(Some("operate"))
    }
}

fn run(rx: Receiver<Action>, shared: &Mutex<Shared>, presser: &Presser, ctx: &egui::Context) {
    let mut keys = Keys::default();
    for a in rx {
        // macOS gives a combination to every program that asks for it, so two copies of the app
        // would both press the key: only the one that has the Stream Deck's port acts.
        if cfg!(target_os = "macos") && !crate::door::owned() {
            continue;
        }
        let r = keys.hotkey(a, &shared.lock().unwrap(), Instant::now());
        let r = r.map_err(|e| format!("Hotkey {}: {e}", ACTIONS.iter().find(|x| x.0 == a).map_or("", |x| x.2)));
        match r {
            Ok(Some(cmd)) => {
                spe_core::log!("hotkey: {cmd}");
                presser.press(cmd);
            }
            Ok(None) => {}
            Err(e) => {
                spe_core::log!("{e}");
                presser.refused(&mut shared.lock().unwrap(), e);
                ctx.request_repaint();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use egui::{Key, Modifiers as M};
    use global_hotkey::hotkey::Modifiers;
    use serde_json::json;

    /// `power`: the server's powerState.
    fn amp(power: &str, operate: bool) -> Shared {
        let msg = json!({ "online": power == "running", "portOpen": true, "connecting": power == "starting",
            "powerState": power, "status": { "operate": operate } });
        Shared { ws_up: true, msg: Some(msg), ..Default::default() }
    }

    #[test]
    fn every_default_can_be_registered() {
        let s = Saved::default();
        assert!(!s.on);
        let given: Vec<_> = (0..ACTIONS.len()).filter(|&i| !s.combo(i).is_empty()).map(|i| ACTIONS[i].1).collect();
        assert_eq!(given, ["operate", "level"]);
        for i in 0..2 {
            let k: HotKey = s.combo(i).parse().unwrap();
            assert_eq!(k.mods, Modifiers::CONTROL | Modifiers::ALT | Modifiers::SHIFT);
            assert_eq!(s.used_by(i, &s.combo(i)), None);
        }
    }

    #[test]
    fn combinations() {
        let ca = M { ctrl: true, alt: true, ..Default::default() };
        let c = |m, k, p| combo_of(m, k, p);
        assert_eq!(c(ca, Key::K, Some(Key::K)), Some(Ok(format!("Ctrl+{ALT}+K"))));
        // Shift+1 arrives as "!".
        let cs = M { ctrl: true, shift: true, ..Default::default() };
        assert_eq!(c(cs, Key::Exclamationmark, Some(Key::Num1)), Some(Ok("Ctrl+Shift+1".into())));
        assert_eq!(c(M::NONE, Key::F13, None), Some(Ok("F13".into())));
        assert!(c(M::NONE, Key::F5, None).unwrap().is_err());
        assert!(c(M::SHIFT, Key::A, None).unwrap().is_err());
        assert_eq!(c(ca, Key::Tab, None), None);
        // Whatever can be picked can also be registered.
        for k in Key::ALL {
            if let Some(Ok(s)) = c(ca, *k, None) {
                assert!(s.parse::<HotKey>().is_ok(), "{s}");
            }
        }
    }

    #[test]
    fn operate_is_pressed_once_until_it_works() {
        let (mut k, t) = (Keys::default(), Instant::now());
        let (standby, operate) = (amp("running", false), amp("running", true));
        assert_eq!(k.hotkey(Action::Operate, &standby, t), Ok(Some("operate")));
        assert_eq!(k.hotkey(Action::Operate, &standby, t), Ok(None));
        // The amp is in OPERATE: the next press goes back.
        assert_eq!(k.hotkey(Action::Operate, &operate, t), Ok(Some("operate")));
        // It never worked: allowed again after a while, or at once when the server says so.
        assert_eq!(k.hotkey(Action::Operate, &operate, t + MODE_WAIT), Ok(Some("operate")));
        let mut sh = amp("running", true);
        sh.key_fail = (1, "OPERATE refused".into());
        assert_eq!(k.hotkey(Action::Operate, &sh, t + MODE_WAIT), Ok(Some("operate")));
    }

    #[test]
    fn switching_off_takes_two_presses() {
        let (mut k, t, s) = (Keys::default(), Instant::now(), Duration::from_secs(1));
        let on = amp("running", false);
        assert!(k.hotkey(Action::OnOff, &on, t).is_err());
        assert_eq!(k.hotkey(Action::OnOff, &on, t + s), Ok(Some("switch_off")));
        // Too late, or another hotkey in between: asks again.
        assert!(k.hotkey(Action::OnOff, &on, t).is_err());
        assert!(k.hotkey(Action::OnOff, &on, t + 4 * s).is_err());
        assert_eq!(k.hotkey(Action::Key("power"), &on, t + 5 * s), Ok(Some("power")));
        assert!(k.hotkey(Action::OnOff, &on, t + 6 * s).is_err());
        // While it goes off, a press doesn't turn it on again.
        assert!(k.hotkey(Action::OnOff, &amp("shutting_down", false), t + 7 * s).is_err());
    }

    #[test]
    fn switching_on_takes_one_press() {
        let (mut k, t) = (Keys::default(), Instant::now());
        assert!(k.hotkey(Action::OnOff, &amp("starting", false), t).is_err());
        assert_eq!(k.hotkey(Action::OnOff, &amp("off", false), t), Ok(Some("power_on")));
        assert_eq!(k.hotkey(Action::OnOff, &amp("starting", false), t), Ok(None));
        // It's on: never off with the press that was meant to turn it on.
        assert!(k.hotkey(Action::OnOff, &amp("running", false), t).is_err());
        assert_eq!(k.hotkey(Action::OnOff, &amp("off", false), t + ON_WAIT), Ok(Some("power_on")));
    }

    #[test]
    fn refused_when_the_buttons_would_be() {
        let (mut k, t) = (Keys::default(), Instant::now());
        for a in [Action::Operate, Action::Key("power"), Action::OnOff] {
            assert!(k.hotkey(a, &Shared::default(), t).is_err());
        }
        assert!(k.hotkey(Action::Operate, &amp("off", false), t).is_err());
        assert!(k.hotkey(Action::Key("power"), &amp("off", false), t).is_err());
        assert!(k.hotkey(Action::Operate, &amp("shutting_down", true), t).is_err());
    }

    #[test]
    fn tune_only_when_the_amp_takes_it() {
        let (mut k, t) = (Keys::default(), Instant::now());
        assert_eq!(k.hotkey(Action::Tune, &amp("running", false), t), Ok(Some("tune")));
        assert!(k.hotkey(Action::Tune, &amp("running", true), t).is_err());
        let mut sh = amp("running", false);
        sh.msg.as_mut().unwrap()["status"]["tx"] = json!(true);
        assert!(k.hotkey(Action::Tune, &sh, t).is_err());
        sh.tune = TuneView::Armed;
        assert_eq!(k.hotkey(Action::Tune, &sh, t), Ok(Some("tune")));
    }
}
