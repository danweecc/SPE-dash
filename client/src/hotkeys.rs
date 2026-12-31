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
use serde_json::Value;
use std::collections::{BTreeMap, HashMap};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Action {
    /// OPERATE / STANDBY, whichever it isn't in.
    Mode,
    /// STANDBY, never OPERATE.
    Standby,
    Tune,
    Power,
    Antenna,
    Input,
}

/// (action, name in the settings file, name on screen, letter of the default combination)
pub const ACTIONS: [(Action, &str, &str, char); 6] = [
    (Action::Mode, "operate", "OPERATE / STANDBY", 'O'),
    (Action::Standby, "standby", "GO STANDBY", 'S'),
    (Action::Tune, "tune", "TUNE", 'T'),
    (Action::Power, "power", "POWER LEVEL", 'P'),
    (Action::Antenna, "antenna", "ANTENNA", 'A'),
    (Action::Input, "input", "INPUT", 'I'),
];

const ALT: &str = if cfg!(target_os = "macos") { "Option" } else { "Alt" };

/// How long OPERATE or STANDBY may take. The server leaves an open amp menu first if it has to.
const MODE_WAIT: Duration = Duration::from_secs(8);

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
        self.keys.get(name).cloned().unwrap_or_else(|| format!("Ctrl+{ALT}+Shift+{letter}"))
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
    /// GO STANDBY was pressed before the amp got to OPERATE.
    then_standby: bool,
}

#[derive(Default)]
struct Keys {
    pending: Option<Pending>,
}

/// The amp's status if it can take a key now; else why not. The rules of the app's own buttons.
fn status(sh: &Shared) -> Result<&Value, &'static str> {
    let Some(m) = sh.msg.as_ref().filter(|_| sh.ws_up) else { return Err("SPE Dash isn't connected to its server") };
    if m["portOpen"] != true {
        Err("the amp's port isn't open")
    } else if matches!(m["powerState"].as_str(), Some("shutting_down" | "waiting_off")) {
        Err("the amp is switching off")
    } else if m["online"] != true || !m["status"].is_object() {
        Err("the amp isn't on")
    } else {
        Ok(&m["status"])
    }
}

impl Keys {
    fn mode(&mut self, sh: &Shared, want: bool, now: Instant) -> &'static str {
        self.pending = Some(Pending { want, until: now + MODE_WAIT, fails: sh.key_fail.0, then_standby: false });
        "operate"
    }

    /// The key to press for a hotkey: none if there is nothing to do, or why it can't be pressed.
    fn hotkey(&mut self, a: Action, sh: &Shared, now: Instant) -> Result<Option<&'static str>, &'static str> {
        self.tick(sh, now);
        let st = status(sh)?;
        let operate = st["operate"] == true;
        Ok(match a {
            Action::Mode if self.pending.is_some() => None,
            Action::Mode => Some(self.mode(sh, !operate, now)),
            Action::Standby => match &mut self.pending {
                Some(p) => {
                    p.then_standby = p.want;
                    None
                }
                None if operate => Some(self.mode(sh, false, now)),
                None => None,
            },
            Action::Tune => {
                if sh.tune == TuneView::Idle && operate {
                    return Err("TUNE works only in STANDBY");
                }
                if sh.tune == TuneView::Idle && st["tx"] == true {
                    return Err("stop transmitting before TUNE");
                }
                Some("tune")
            }
            Action::Power => Some("power"),
            Action::Antenna => Some("antenna"),
            Action::Input => Some("input"),
        })
    }

    /// Follows a pending OPERATE or STANDBY; returns the key to press for a GO STANDBY that waited.
    fn tick(&mut self, sh: &Shared, now: Instant) -> Option<&'static str> {
        let p = self.pending.as_ref()?;
        let Ok(st) = status(sh) else {
            self.pending = None;
            return None;
        };
        if (st["operate"] == true) == p.want {
            let again = p.then_standby;
            self.pending = None;
            return again.then(|| self.mode(sh, false, now));
        }
        if now >= p.until || (sh.key_fail.0 != p.fails && sh.key_fail.1.starts_with("OPERATE")) {
            self.pending = None;
        }
        None
    }
}

fn run(rx: Receiver<Action>, shared: &Mutex<Shared>, presser: &Presser, ctx: &egui::Context) {
    let mut keys = Keys::default();
    loop {
        let wait = if keys.pending.is_some() { Duration::from_millis(50) } else { Duration::from_secs(3600) };
        let r = match rx.recv_timeout(wait) {
            // macOS gives a combination to every program that asks for it, so two copies of the app
            // would both press the key: only the one that has the Stream Deck's port acts.
            Ok(_) if cfg!(target_os = "macos") && !crate::door::owned() => continue,
            Ok(a) => {
                let r = keys.hotkey(a, &shared.lock().unwrap(), Instant::now());
                r.map_err(|e| format!("Hotkey {}: {e}", ACTIONS.iter().find(|x| x.0 == a).map_or("", |x| x.2)))
            }
            Err(RecvTimeoutError::Timeout) => Ok(keys.tick(&shared.lock().unwrap(), Instant::now())),
            Err(RecvTimeoutError::Disconnected) => return,
        };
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

    fn amp(operate: bool, tx: bool) -> Shared {
        Shared {
            ws_up: true,
            msg: Some(json!({ "online": true, "portOpen": true, "status": { "operate": operate, "tx": tx } })),
            ..Default::default()
        }
    }

    #[test]
    fn every_default_can_be_registered() {
        let s = Saved::default();
        assert!(!s.on);
        for i in 0..ACTIONS.len() {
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
        assert_eq!(k.hotkey(Action::Mode, &amp(false, false), t), Ok(Some("operate")));
        assert_eq!(k.hotkey(Action::Mode, &amp(false, false), t), Ok(None));
        // The amp is in OPERATE: the next press goes back.
        assert_eq!(k.hotkey(Action::Mode, &amp(true, false), t), Ok(Some("operate")));
        // It never worked: allowed again after a while, or at once when the server says so.
        assert_eq!(k.hotkey(Action::Mode, &amp(true, false), t + MODE_WAIT), Ok(Some("operate")));
        let mut sh = amp(true, false);
        sh.key_fail = (1, "OPERATE refused".into());
        assert_eq!(k.hotkey(Action::Mode, &sh, t + MODE_WAIT), Ok(Some("operate")));
    }

    #[test]
    fn go_standby_never_goes_to_operate() {
        let (mut k, t) = (Keys::default(), Instant::now());
        assert_eq!(k.hotkey(Action::Standby, &amp(false, false), t), Ok(None));
        assert_eq!(k.hotkey(Action::Standby, &amp(true, false), t), Ok(Some("operate")));
        assert_eq!(k.hotkey(Action::Standby, &amp(true, false), t), Ok(None));
        assert_eq!(k.tick(&amp(false, false), t), None);
        // Pressed right after OPERATE: waits for OPERATE, then goes back.
        assert_eq!(k.hotkey(Action::Mode, &amp(false, false), t), Ok(Some("operate")));
        assert_eq!(k.hotkey(Action::Standby, &amp(false, false), t), Ok(None));
        assert_eq!(k.tick(&amp(false, false), t), None);
        assert_eq!(k.tick(&amp(true, false), t), Some("operate"));
        assert_eq!(k.tick(&amp(false, false), t), None);
        assert!(k.pending.is_none());
    }

    #[test]
    fn refused_when_the_buttons_would_be() {
        let (mut k, t) = (Keys::default(), Instant::now());
        assert!(k.hotkey(Action::Power, &Shared::default(), t).is_err());
        assert!(k.hotkey(Action::Tune, &amp(true, false), t).is_err());
        assert!(k.hotkey(Action::Tune, &amp(false, true), t).is_err());
        assert_eq!(k.hotkey(Action::Tune, &amp(false, false), t), Ok(Some("tune")));
        // While a tune runs, TUNE cancels it.
        let mut sh = amp(false, true);
        sh.tune = TuneView::Armed;
        assert_eq!(k.hotkey(Action::Tune, &sh, t), Ok(Some("tune")));
        let mut sh = amp(true, false);
        sh.msg.as_mut().unwrap()["powerState"] = json!("shutting_down");
        assert!(k.hotkey(Action::Mode, &sh, t).is_err());
    }
}
