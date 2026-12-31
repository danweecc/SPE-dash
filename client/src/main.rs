//! SPE Expert Dashboard: native window (egui), no browser. Connects to the dashboard server
//! over its WebSocket and shows the same screen as the web page; or, in local mode, opens the
//! amp's serial port itself with the server's own serial code (spe-core).
//!
//! Arguments: --server=http://host:port (default: the last one used, else localhost:8080),
//!            --local[=PORT] (local mode: open the amp's serial port here, no server; PORT is
//!            remembered, e.g. --local=COM3, --local=/dev/ttyUSB0 or --local=FTDI:A6008XYZ),
//!            --no-follow (don't close together with the program that started it),
//!            --theme=auto|dark|light, --full, --compact, --small, --scale=80 (app size in %, 50 to 200)
//!            (set and remember those),
//!            --finetune (open the FINE-TUNE window too),
//!            --screenshot=file.png (testing: save the window 4 s after start, then quit).

#![cfg_attr(windows, windows_subsystem = "windows")]

mod amp_settings;
mod door;
mod drive;
mod finetune;
mod hotkeys;
#[cfg(target_os = "macos")]
mod macwin;
mod onscreen;
mod net;
mod pace;
mod parent;
mod sound;
#[cfg_attr(not(windows), allow(dead_code))] // the adapter check runs on Windows only
mod textcheck;
#[cfg(target_os = "linux")]
mod wsl;

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Frame, Layout, Margin, RichText, Sense, Stroke, Vec2,
};
use net::{vnum, vstr, Net, Settings, Target, TuneView};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sound::Cue;
use std::sync::atomic::Ordering;
use std::sync::mpsc::Sender;
use std::sync::Arc;
use std::time::{Duration, Instant};

const DEFAULT_SERVER: &str = "http://localhost:8080";
/// MENU page opened from KEYS, not a tab of its own.
const HOTKEYS_TAB: usize = 5;
/// App size limits (MENU > VIEW).
const SCALE_MIN: f32 = 0.5;
const SCALE_MAX: f32 = 2.0;

fn clamp_scale(z: f32) -> f32 {
    if z.is_finite() { ((z / 0.05).round() * 0.05).clamp(SCALE_MIN, SCALE_MAX) } else { 1.0 }
}

// ---------- colours (same palette as style.css) ----------

#[derive(Clone, Copy)]
struct Pal {
    bg: Color32,
    panel: Color32,
    panel2: Color32,
    line: Color32,
    hover_line: Color32,
    text: Color32,
    dim: Color32,
    green: Color32,
    green_lo: Color32,
    amber: Color32,
    red: Color32,
    blue: Color32,
    cyan: Color32,
    violet: Color32,
    peak: Color32,
    green_ink: Color32,
    amber_ink: Color32,
    red_ink: Color32,
    on_green: Color32,
    on_amber: Color32,
    ok_bg: Color32,
    ok_line: Color32,
    warn_bg: Color32,
    warn_line: Color32,
    bad_bg: Color32,
    alarm_bg: Color32,
    tune_bg: Color32,
    tune_line: Color32,
    on_bg: Color32,
    on_line: Color32,
    danger_bg: Color32,
    danger_line: Color32,
}

const fn h(x: u32) -> Color32 {
    Color32::from_rgb((x >> 16) as u8, (x >> 8) as u8, x as u8)
}

const DARK: Pal = Pal {
    bg: h(0x0e1116), panel: h(0x171b22), panel2: h(0x1f242d), line: h(0x2b313c), hover_line: h(0x4a5466),
    text: h(0xe6e9ef), dim: h(0x8a93a3),
    green: h(0x3ccf6e), green_lo: h(0x2c8f4f), amber: h(0xf0b429), red: h(0xef4d4d),
    blue: h(0x4aa3ff), cyan: h(0x34c6d3), violet: h(0x8f7cff), peak: h(0xffffff),
    green_ink: h(0x3ccf6e), amber_ink: h(0xf0b429), red_ink: h(0xef4d4d),
    on_green: h(0x06210f), on_amber: h(0x2a1d00),
    ok_bg: h(0x183d27), ok_line: h(0x2a6a42), warn_bg: h(0x4a3a0a), warn_line: h(0x8a6b12),
    bad_bg: h(0x3d1a1a), alarm_bg: h(0x5a1414),
    tune_bg: h(0x3d3212), tune_line: h(0x6b5718), on_bg: h(0x12304d), on_line: h(0x1f5486),
    danger_bg: h(0x4a1616), danger_line: h(0x8a2a2a),
};

const LIGHT: Pal = Pal {
    bg: h(0xeef1f5), panel: h(0xffffff), panel2: h(0xe8ecf1), line: h(0xcfd6df), hover_line: h(0x95a1b1),
    text: h(0x161a20), dim: h(0x5b6575),
    green: h(0x22a456), green_lo: h(0x7fd39f), amber: h(0xe8a200), red: h(0xdc3c3c),
    blue: h(0x2f7fd8), cyan: h(0x1aa2b4), violet: h(0x7a63f0), peak: h(0x161a20),
    green_ink: h(0x137a3c), amber_ink: h(0x8a5a00), red_ink: h(0xb42828),
    on_green: h(0xffffff), on_amber: h(0x2a1d00),
    ok_bg: h(0xdcf3e4), ok_line: h(0x8fd3a8), warn_bg: h(0xfbefd2), warn_line: h(0xe0b34a),
    bad_bg: h(0xfbe1e1), alarm_bg: h(0xc62f2f),
    tune_bg: h(0xfbefd2), tune_line: h(0xe0b34a), on_bg: h(0xdcebfb), on_line: h(0x8fb8e6),
    danger_bg: h(0xfbe1e1), danger_line: h(0xe59a9a),
};

// ---------- sizes: full, compact and small ----------

/// The three layouts. SMALL: one header row, numbers instead of bars, no key panels (the
/// readouts themselves are the keys: click BAND, INPUT, ANT, POWER, ATU or STANDBY).
#[derive(Clone, Copy, PartialEq)]
enum View {
    Full,
    Compact,
    Small,
}
impl View {
    fn parse(s: &str) -> Option<View> {
        match s {
            "full" => Some(View::Full),
            "compact" => Some(View::Compact),
            "small" => Some(View::Small),
            _ => None,
        }
    }
    fn key(self) -> &'static str {
        match self {
            View::Full => "full",
            View::Compact => "compact",
            View::Small => "small",
        }
    }
    fn label(self) -> &'static str {
        match self {
            View::Full => "FULL SIZE",
            View::Compact => "COMPACT",
            View::Small => "SMALL",
        }
    }
    fn next(self) -> View {
        match self {
            View::Full => View::Compact,
            View::Compact => View::Small,
            View::Small => View::Full,
        }
    }
}

struct Dims {
    font: f32,
    small: f32,
    label: f32,
    val: f32,
    big: f32,
    tile: f32,
    main_h: f32,
    btn_h: f32,
    hdr_btn_h: f32,
    bar: f32,
    big_bar: f32,
    gap: f32,
    pad: f32,
    radius: u8,
}

/// Smallest window size (points). It must be lower than the SMALL view (139 high): macOS applies
/// it only while the user drags an edge, so a higher one makes the window jump taller then.
const MIN_SIZE: Vec2 = Vec2::new(300.0, 100.0);

const FULL: Dims = Dims {
    font: 15.0, small: 11.0, label: 12.0, val: 18.0, big: 30.0, tile: 20.0,
    main_h: 58.0, btn_h: 44.0, hdr_btn_h: 28.0, bar: 14.0, big_bar: 26.0, gap: 12.0, pad: 12.0, radius: 9,
};
const COMPACT: Dims = Dims {
    font: 13.0, small: 9.5, label: 10.5, val: 14.0, big: 20.0, tile: 13.0,
    main_h: 28.0, btn_h: 23.0, hdr_btn_h: 20.0, bar: 7.0, big_bar: 12.0, gap: 6.0, pad: 7.0, radius: 6,
};
const SMALL: Dims = Dims {
    font: 12.0, small: 9.0, label: 9.5, val: 13.0, big: 15.0, tile: 12.5,
    main_h: 22.0, btn_h: 20.0, hdr_btn_h: 18.0, bar: 4.0, big_bar: 7.0, gap: 4.0, pad: 5.0, radius: 5,
};

// ---------- saved settings ----------

#[derive(Serialize, Deserialize, Clone)]
#[serde(default)]
struct Prefs {
    theme: String, // auto | dark | light
    /// full | compact | small ("" in settings saved before SMALL: then `compact` decides).
    view: String,
    /// Kept for older versions of the app: true unless the view is FULL SIZE.
    compact: bool,
    sound: bool,
    /// Blink the STANDBY, ARMED and TUNING chips and the STOP TRANSMITTING box. Off: steady
    /// colours, for people who are sensitive to flashing lights.
    flash: bool,
    swr_thr: f32,
    server: String,
    /// Local mode: open the amp's serial port in this app instead of using a server.
    local: bool,
    /// `at` of the latest alarm event dismissed in this window (see the banner).
    alarm_seen: u64,
    /// AMP SETTINGS window: position and size [x, y, w, h] when it was last open.
    settings_win: Option<[f32; 4]>,
    /// FINE-TUNE window, the same.
    fine_win: Option<[f32; 4]>,
    /// App size: scales everything (text, buttons, gaps) on top of the system's display scaling.
    /// 1.0 = normal. MENU > VIEW, or Ctrl + / Ctrl - / Ctrl 0 as in a browser.
    scale: f32,
    /// System-wide key combinations (MENU > KEYS > HOTKEYS).
    hotkeys: hotkeys::Saved,
}
impl Default for Prefs {
    fn default() -> Self {
        Self { theme: "auto".into(), view: "full".into(), compact: false, sound: true, flash: true, swr_thr: 2.0, server: DEFAULT_SERVER.into(), local: false, alarm_seen: 0, settings_win: None, fine_win: None, scale: 1.0, hotkeys: Default::default() }
    }
}
impl Prefs {
    fn view(&self) -> View {
        View::parse(&self.view).unwrap_or(if self.compact { View::Compact } else { View::Full })
    }
    fn set_view(&mut self, v: View) {
        self.view = v.key().into();
        self.compact = v != View::Full;
    }
    fn target(&self) -> Target {
        if self.local { Target::Local } else { Target::Server(self.server.clone()) }
    }
}

fn normalize_server(s: &str) -> String {
    let s = s.trim().trim_end_matches('/');
    if s.contains("://") { s.to_string() } else { format!("http://{s}") }
}

struct App {
    prefs: Prefs,
    net: Net,
    settings: Arc<Settings>,
    snd: Sender<Cue>,
    server_edit: String,
    peak: f32,
    peak_at: Instant,
    last_frame: Instant,
    confirm_off: bool,
    dark_applied: Option<bool>,
    shot: Option<(String, Instant, bool)>,
    menu_tab: usize,
    amp_settings: amp_settings::AmpSettings,
    fine_tune: finetune::FineTune,
    /// When the last flash message appeared, so each new refusal or error is heard once.
    flash_heard: Option<Instant>,
    /// When closing was held back because a settings job was running in local mode.
    close_held: Option<Instant>,
    /// MENU > INFO: why READ FIRMWARE failed.
    info_note: String,
    /// The window was checked to be fully on screen (done once, when it opens).
    fitted: bool,
    /// Mac: the window's drawing layer was set to keep its picture in place during a resize.
    #[cfg(target_os = "macos")]
    layer_pinned: bool,
    /// Window size (points) seen last frame, and the size the app last asked for.
    last_size: Vec2,
    asked_size: Option<Vec2>,
    /// When the user last changed the window's size by dragging an edge.
    user_resized: Option<Instant>,
    /// MENU drop-down was open last frame (the MENU button is lit while it is).
    menu_open: bool,
    /// App size the window's size was last matched to (see `rescale`); None until it is applied.
    scale_seen: Option<f32>,
    /// The window's width in points while the app size stayed the same (see `rescale`).
    width_pts: f32,
    /// MENU > VIEW: the slider's value while it is being dragged.
    scale_drag: Option<f32>,
    /// Bottom of the open MENU drop-down (0 when closed): the window is kept at least this tall.
    menu_bottom: f32,
    /// The drive limit pop-up (FlexRadio CAT), its height last frame, and MENU to be closed for it.
    drive: drive::DriveAid,
    drive_h: f32,
    close_menu: bool,
    /// The amp's current alarm or warning text, hidden with a click until it changes.
    banner_hidden: Option<String>,
    hotkeys: hotkeys::Hotkeys,
}

impl App {
    fn new(cc: &eframe::CreationContext<'_>, a: Args) -> Self {
        let (server_arg, follow) = (a.server, a.follow);
        let mut prefs: Prefs = cc.storage.and_then(|s| eframe::get_value(s, eframe::APP_KEY)).unwrap_or_default();
        if let Some(t) = a.theme {
            prefs.theme = t;
        }
        if let Some(v) = a.view {
            prefs.set_view(v);
        }
        prefs.set_view(prefs.view());
        if let Some(z) = a.scale {
            prefs.scale = z;
        }
        prefs.scale = clamp_scale(prefs.scale);
        if let Some(s) = server_arg {
            prefs.server = s;
            prefs.local = false;
        }
        prefs.server = normalize_server(&prefs.server);
        let mut port_err = None;
        if let Some(port) = a.local {
            prefs.local = true;
            if let Some(p) = port.filter(|p| !p.is_empty()) {
                port_err = net::local::save_port(&p).err();
            }
        }
        setup_fonts(&cc.egui_ctx);
        let settings = Arc::new(Settings::new(prefs.sound, prefs.swr_thr));
        let snd = sound::start();
        let net = Net::start(prefs.target(), settings.clone(), snd.clone(), cc.egui_ctx.clone());
        door::start(&net);
        // For reports of a slow PC: "Cpu" here means Windows has no usable graphics driver for the
        // app, and every picture is drawn by the processor.
        if let Some(g) = &cc.wgpu_render_state {
            let i = g.adapter.get_info();
            spe_core::log!("graphics: {} ({:?}, {:?})", i.name, i.backend, i.device_type);
        }
        #[cfg(windows)]
        if let Some(gl) = &cc.gl {
            use eframe::glow::HasContext as _;
            let (name, ver) = unsafe { (gl.get_parameter_string(eframe::glow::RENDERER), gl.get_parameter_string(eframe::glow::VERSION)) };
            spe_core::log!("graphics: {name} (plain OpenGL, {ver})");
        }
        if let Some(e) = port_err {
            net.shared.lock().unwrap().flash = Some((format!("local port not saved: {e}"), Instant::now()));
        }
        net.refresh_ports(&cc.egui_ctx);
        let mut fine_tune = finetune::FineTune::default();
        if a.finetune {
            fine_tune.open_window();
        }
        if follow {
            parent::watch(cc.egui_ctx.clone());
        }
        let mut hotkeys = hotkeys::Hotkeys::new(&net, &cc.egui_ctx);
        hotkeys.sync(&prefs.hotkeys);
        Self {
            hotkeys,
            server_edit: prefs.server.clone(),
            prefs,
            net,
            settings,
            snd,
            peak: 0.0,
            peak_at: Instant::now(),
            last_frame: Instant::now(),
            confirm_off: false,
            dark_applied: None,
            shot: a.screenshot.map(|f| (f, Instant::now(), false)),
            menu_tab: 0,
            amp_settings: Default::default(),
            fine_tune,
            flash_heard: None,
            close_held: None,
            info_note: String::new(),
            fitted: false,
            #[cfg(target_os = "macos")]
            layer_pinned: false,
            last_size: Vec2::ZERO,
            asked_size: None,
            user_resized: None,
            menu_open: false,
            scale_seen: None,
            width_pts: 0.0,
            scale_drag: None,
            menu_bottom: 0.0,
            drive: Default::default(),
            drive_h: 0.0,
            close_menu: false,
            banner_hidden: None,
        }
    }

    /// The drive limit pop-up (see drive.rs). It doesn't block the dashboard behind it.
    fn drive_aid(&mut self, ctx: &egui::Context, p: &Pal, d: &Dims, r: &drive::Reading, port_open: bool) {
        let frame = Frame::new()
            .fill(p.panel)
            .stroke(Stroke::new(1.5_f32, p.blue))
            .corner_radius(CornerRadius::same(d.radius))
            .inner_margin(Margin::same(d.pad as i8))
            .shadow(egui::Shadow { offset: [0, 6], blur: 24, spread: 2, color: Color32::from_black_alpha(140) });
        let width = (d.font * 24.0).min(ctx.screen_rect().width() - 4.0 * d.pad);
        let area = egui::Area::new(egui::Id::new("drive_aid"))
            .order(egui::Order::Foreground)
            .anchor(Align2::CENTER_BOTTOM, Vec2::new(0.0, -d.gap))
            .show(ctx, |ui| {
                frame.show(ui, |ui| {
                    ui.set_width(width);
                    ui.spacing_mut().item_spacing = Vec2::new(d.gap * 0.6, d.gap * 0.6);
                    let key_w = d.btn_h * 1.6;
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("RADIO DRIVE LIMIT").size(d.label + 1.0).color(p.text).family(bold()));
                        ui.label(RichText::new(format!("{} · {}", r.band, r.level_text)).size(d.label).color(p.dim));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if button(ui, "CLOSE", d.small * 5.0, d.hdr_btn_h, d.small, p.text, p.panel2, p.line, true, d.radius) {
                                self.drive.open = false;
                            }
                        });
                    });
                    let en = port_open && r.live && r.operate && !r.tx;
                    ui.horizontal(|ui| {
                        if button(ui, "◀", key_w, d.btn_h, d.font, p.text, p.panel2, p.line, en, d.radius) {
                            self.net.send("left");
                        }
                        let val = self.drive.value.map_or("—".into(), |v| format!("{v}%"));
                        let w = ui.available_width() - key_w - ui.spacing().item_spacing.x;
                        text_bar_sized(ui, p, d, Vec2::new(w, d.btn_h), self.drive.value.unwrap_or(0) as f32 / 100.0, p.blue, "LIMIT", &val);
                        if button(ui, "▶", key_w, d.btn_h, d.font, p.text, p.panel2, p.line, en, d.radius) {
                            self.net.send("right");
                        }
                    });
                    let out = if r.tx { format!("{:.0} W", r.power) } else if self.drive.peak > 0.0 { format!("peak {:.0} W", self.drive.peak) } else { "—".into() };
                    let watts = if r.tx { r.power } else { self.drive.peak };
                    let color = if watts > r.level_watts { p.red } else { p.green_lo };
                    let h = d.tile + 6.0;
                    text_bar_sized(ui, p, d, Vec2::new(ui.available_width(), h), pct(watts, 0.0, r.level_watts), color, &format!("OUTPUT of {:.0} W", r.level_watts), &out);
                    let (text, tone) = self.drive.hint(r);
                    let c = match tone { drive::Tone::Plain => p.text, drive::Tone::Good => p.green_ink, drive::Tone::Warn => p.amber_ink };
                    ui.label(RichText::new(text).size(d.label).color(c));
                });
            });
        let h = area.response.rect.height();
        if (h - self.drive_h).abs() > 0.5 {
            self.drive_h = h;
            ctx.request_repaint();
        }
    }

    /// MENU: one drop-down with tabs for the tuner/menu keys, audio alerts and the server address.
    /// Pressing a key leaves it open, so L/C can be stepped repeatedly; click outside to close it.
    /// `temp_unit`: the server's temperature unit setting ("auto", "C", "F"; "" from an older
    /// server) and the unit in use ("C", "F", or "" before a reading).
    fn menu(&mut self, ui: &mut egui::Ui, p: &Pal, d: &Dims, port_open: bool, live: bool, temp_unit: (&str, &str)) {
        let g = 4.0;
        ui.spacing_mut().item_spacing = Vec2::new(g, g);
        let en = |c: &str| port_open && live && !c.is_empty();
        let (bw, bh, fs) = (62.0, d.btn_h.max(26.0), d.small + 1.5);
        ui.horizontal(|ui| {
            for (i, t) in ["KEYS", "AUDIO", "VIEW", "SERVER", "INFO"].into_iter().enumerate() {
                let on = self.menu_tab == i || (i == 0 && self.menu_tab == HOTKEYS_TAB);
                let (fg, fill, line) = if on { (p.text, p.panel2, p.hover_line) } else { (p.dim, p.panel, p.line) };
                if button(ui, t, 62.0, bh, fs, fg, fill, line, true, d.radius) {
                    self.menu_tab = i;
                    self.hotkeys.picking = None;
                }
            }
        });
        ui.separator();
        if self.menu_tab == 0 {
            for row in [
                &[("L −", "l_minus"), ("L +", "l_plus"), ("C −", "c_minus"), ("C +", "c_plus")][..],
                &[("DISPLAY", "display"), ("◀", "left"), ("▶", "right")][..],
            ] {
                ui.horizontal(|ui| {
                    for (label, cmd) in row {
                        if button(ui, label, bw, bh, fs, p.text, p.panel2, p.line, en(cmd), d.radius) {
                            self.net.send(cmd);
                        }
                    }
                });
            }
            ui.horizontal(|ui| {
                for (label, cmd) in [("BACKLIGHT ON", "backlight_on"), ("BACKLIGHT OFF", "backlight_off")] {
                    if button(ui, label, bw * 2.5 + g * 1.5, bh, fs, p.text, p.panel2, p.line, en(cmd), d.radius) {
                        self.net.send(cmd);
                    }
                }
            });
            // Read, change, back up and restore the amp's SET/CAT settings in a window of its own.
            // Only with the amp on and in STANDBY: its menus don't open in OPERATE.
            let why = {
                let sh = self.net.shared.lock().unwrap();
                let m = sh.msg.clone().unwrap_or_default();
                let st = &m["status"];
                if !live || !st.is_object() {
                    Some("needs the amp switched on")
                } else if m["protocol"].as_str().is_some_and(|x| x.starts_with("1K")) {
                    Some("not available for the 1K-FA")
                } else if st["tx"] == true || st["operate"] == true {
                    Some("put the amp in STANDBY first")
                } else {
                    None
                }
            };
            if button(ui, "AMP SETTINGS…", bw * 5.0 + g * 3.0, bh, fs, p.text, p.panel2, p.line, why.is_none(), d.radius) {
                self.amp_settings.open_window();
                ui.close_menu();
            }
            // The window itself says what is missing (STANDBY, ATU off, ...).
            if button(ui, "FINE-TUNE ATU…", bw * 5.0 + g * 3.0, bh, fs, p.text, p.panel2, p.line, live, d.radius) {
                self.fine_tune.open_window();
                ui.close_menu();
            }
            if button(ui, "HOTKEYS…", bw * 5.0 + g * 3.0, bh, fs, p.text, p.panel2, p.line, true, d.radius) {
                self.menu_tab = HOTKEYS_TAB;
                self.hotkeys.note.clear();
            }
            if let Some(w) = why {
                ui.label(RichText::new(format!("AMP SETTINGS: {w}")).size(fs - 1.0).color(p.dim));
            }
        } else if self.menu_tab == 1 {
            ui.label(RichText::new("ATU SWR warning at or above").size(fs).color(p.dim));
            ui.horizontal(|ui| {
                for v in [1.5f32, 1.8, 2.0, 2.5, 3.0] {
                    let on = (self.prefs.swr_thr - v).abs() < 0.01;
                    let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                    if button(ui, &format!("{v:.1}"), 44.0, bh, fs, fg, fill, line, true, d.radius) {
                        self.prefs.swr_thr = v;
                        self.settings.set_thr(v);
                    }
                }
            });
            ui.label(RichText::new(format!("ANT SWR warning at {:.1} (fixed)", net::ANT_SWR_LIMIT)).size(fs).color(p.dim));
            ui.horizontal(|ui| {
                for (label, c) in [("TEST CLICK", Cue::Click), ("TEST WARNING", Cue::Warn)] {
                    if button(ui, label, 112.0, bh, fs, p.text, p.panel2, p.line, true, d.radius) {
                        self.test(c);
                    }
                }
            });
            ui.horizontal(|ui| {
                for (label, c) in [("TEST ON", Cue::PowerOn), ("TEST OFF", Cue::PowerOff)] {
                    if button(ui, label, 112.0, bh, fs, p.text, p.panel2, p.line, true, d.radius) {
                        self.test(c);
                    }
                }
            });
            ui.horizontal(|ui| {
                for (label, c) in [("TEST STANDBY", Cue::Standby), ("TEST TUNED", Cue::TuneDone)] {
                    if button(ui, label, 112.0, bh, fs, p.text, p.panel2, p.line, true, d.radius) {
                        self.test(c);
                    }
                }
            });
            ui.horizontal(|ui| {
                if button(ui, "TEST ALARM", 112.0, bh, fs, p.text, p.panel2, p.line, true, d.radius) {
                    self.test(Cue::Alarm);
                }
            });
        } else if self.menu_tab == 2 {
            self.view_tab(ui, p, d, fs, bh);
        } else if self.menu_tab == 3 {
            ui.label(RichText::new("Amp connection").size(fs).color(p.dim));
            ui.horizontal(|ui| {
                for (label, local) in [("SERVER", false), ("LOCAL PORT", true)] {
                    let on = self.prefs.local == local;
                    let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                    if button(ui, label, 106.0, bh, fs, fg, fill, line, true, d.radius) && !on {
                        self.prefs.local = local;
                        self.net.set_target(self.prefs.target());
                        self.net.refresh_ports(ui.ctx());
                    }
                }
            });
            if self.prefs.local {
                // Local mode: the serial port is picked in the header's port list, as with a server.
                ui.label(
                    RichText::new("This app opens the amp's serial port itself.\nPick the port in the list at the top.\nOnly one program can use a port, unless\na splitter such as VSPE shares it.")
                        .size(fs)
                        .color(p.dim),
                );
            } else {
                ui.label(RichText::new("Dashboard server address").size(fs).color(p.dim));
                ui.horizontal(|ui| {
                    let r = ui.add_sized([190.0, bh], egui::TextEdit::singleline(&mut self.server_edit));
                    let go = button(ui, "CONNECT", 74.0, bh, fs, p.text, p.panel2, p.line, true, d.radius)
                        || (r.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)));
                    if go {
                        let s = normalize_server(&self.server_edit);
                        self.server_edit = s.clone();
                        self.prefs.server = s;
                        self.net.set_target(self.prefs.target());
                        self.net.refresh_ports(ui.ctx());
                        ui.close_menu();
                    }
                });
            }
            // The amp's °C/°F menu setting isn't in STATUS: the server guesses it (Auto) or is told.
            let (setting, unit) = temp_unit;
            let note = match (setting, unit) {
                ("", _) if self.prefs.local => String::new(),
                ("", _) => " (this server can't change it)".to_string(),
                ("auto", "") => " (Auto: no reading yet)".to_string(),
                ("auto", u) => format!(" (Auto: guessed °{u})"),
                _ => String::new(),
            };
            ui.label(RichText::new(format!("Amp shows temperatures in{note}")).size(fs).color(p.dim));
            ui.horizontal(|ui| {
                for (label, v) in [("AUTO", "auto"), ("°C", "C"), ("°F", "F")] {
                    let on = setting == v;
                    let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                    if button(ui, label, 62.0, bh, fs, fg, fill, line, !setting.is_empty(), d.radius) && !on {
                        self.net.set_temp_unit(v, ui.ctx());
                    }
                }
            });
        } else if self.menu_tab == HOTKEYS_TAB {
            self.hotkeys_tab(ui, p, d, fs, bh);
        } else {
            self.info_tab(ui, p, d, live, fs, bh);
        }
    }

    /// MENU > KEYS > HOTKEYS: key combinations that work while another program is in front.
    fn hotkeys_tab(&mut self, ui: &mut egui::Ui, p: &Pal, d: &Dims, fs: f32, bh: f32) {
        const W: f32 = 326.0;
        self.hotkeys.pick(ui.ctx(), &mut self.prefs.hotkeys);
        let text = |ui: &mut egui::Ui, t: &str, c: Color32| {
            ui.scope(|ui| {
                ui.set_max_width(W);
                ui.add(egui::Label::new(RichText::new(t).size(fs - 1.0).color(c)).wrap());
            });
        };
        ui.label(RichText::new("Press the amp's keys from any program").size(fs).color(p.dim));
        let usable = self.hotkeys.unavailable.is_none();
        let on = self.prefs.hotkeys.on && usable;
        ui.horizontal(|ui| {
            for (label, v) in [("OFF", false), ("ON", true)] {
                let (fg, fill, line) = if on == v { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                if button(ui, label, 62.0, bh, fs, fg, fill, line, usable, d.radius) {
                    self.prefs.hotkeys.on = v;
                    self.hotkeys.picking = None;
                    self.hotkeys.note.clear();
                }
            }
        });
        for (i, (_, _, label, _)) in hotkeys::ACTIONS.iter().enumerate() {
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::new(130.0, bh), Sense::hover());
                ui.painter().text(r.left_center(), Align2::LEFT_CENTER, label, FontId::proportional(fs), p.text);
                let picking = self.hotkeys.picking == Some(i);
                let combo = self.prefs.hotkeys.combo(i);
                let (t, fg, fill, line) = if picking {
                    ("PRESS THE KEYS…", p.amber_ink, p.warn_bg, p.warn_line)
                } else if combo.is_empty() {
                    ("not assigned", p.dim, p.panel2, p.line)
                } else if on && self.hotkeys.problems[i].is_some() {
                    (combo.as_str(), p.red_ink, p.panel2, p.danger_line)
                } else {
                    (combo.as_str(), if on { p.text } else { p.dim }, p.panel2, p.line)
                };
                if button(ui, t, 160.0, bh, fs, fg, fill, line, on, d.radius) {
                    self.hotkeys.picking = if picking { None } else { Some(i) };
                    self.hotkeys.note.clear();
                }
                if button(ui, "×", 28.0, bh, fs, p.text, p.panel2, p.line, on && !combo.is_empty(), d.radius) {
                    self.prefs.hotkeys.set(i, String::new());
                    self.hotkeys.picking = None;
                }
            });
            if let Some(e) = self.hotkeys.problems[i].as_ref().filter(|_| on) {
                text(ui, &format!("{}: {e}", self.prefs.hotkeys.combo(i)), p.red_ink);
            }
        }
        if button(ui, "DEFAULT KEYS", W, bh, fs, p.text, p.panel2, p.line, on && !self.prefs.hotkeys.keys.is_empty(), d.radius) {
            self.prefs.hotkeys.keys.clear();
            self.hotkeys.picking = None;
            self.hotkeys.note.clear();
        }
        if let Some(why) = &self.hotkeys.unavailable {
            text(ui, why, p.amber_ink);
        } else if !self.hotkeys.note.is_empty() {
            text(ui, &self.hotkeys.note, p.amber_ink);
        } else {
            text(ui, "Click a combination to change it, × to remove it. While hotkeys are on, other programs don't get these keys.", p.dim);
        }
    }

    /// COMPACT and SMALL: the amp's settings as tiles that are also its keys (they replace the
    /// key panels): BAND (click up, right-click down), INPUT, ANT and POWER step, ATU is TUNE.
    #[allow(clippy::too_many_arguments)]
    fn key_tiles(&mut self, ui: &mut egui::Ui, p: &Pal, d: &Dims, st: &Value, has_st: bool, port_open: bool, live: bool, tune: TuneView, model: &str) {
        let s = |k: &str| if has_st { vstr(&st[k]) } else { String::new() };
        // Amp off: no reading, so nothing at all (a dash only for a field the amp left empty).
        let dash = |x: String| if !has_st { String::new() } else if x.is_empty() { "—".to_string() } else { x };
        let operate = st["operate"] == true;
        let en = |c: &str| port_open && live && !c.is_empty();
        let mut ant = s("txAntenna");
        let rx = s("rxAntenna");
        if !rx.is_empty() && rx != "0r" {
            ant += &format!("/{rx}");
        }
        let mut atu = s("atuText");
        if atu.is_empty() {
            atu = s("atu");
        }
        atu = atu.split(' ').filter(|w| *w != "ATU" && *w != "ANT").collect::<Vec<_>>().join(" ");
        let (mut atu_fg, mut atu_fill) = (p.text, p.panel2);
        match tune {
            TuneView::Idle => {}
            TuneView::Armed => (atu, atu_fg, atu_fill) = ("ARMED".into(), p.amber_ink, p.warn_bg),
            TuneView::Tuning { .. } => (atu, atu_fg, atu_fill) = ("TUNING".into(), p.amber_ink, p.warn_bg),
        }
        let bank = s("bank");
        let tx_busy = st["tx"] == true && tune == TuneView::Idle;
        let tune_ok = en("tune") && (tune != TuneView::Idle || (!operate && !tx_busy));
        let tune_tip = if tune != TuneView::Idle {
            "Click: cancel TUNE"
        } else if operate {
            "TUNE works only in STANDBY"
        } else if tx_busy {
            "Stop transmitting first: TUNE arms only with no signal present"
        } else {
            "Click: TUNE"
        };
        let pwr_tip = if net::half_full(&model) { "Click: power HALF / FULL" } else { "Click: power L / M / H" };
        ui.columns(6, |c| {
            let r = tile(&mut c[0], p, d, "BAND", &dash(s("band")), p.text, p.panel2, en("band_up"));
            if r.clicked() {
                self.net.send("band_up");
            } else if r.secondary_clicked() {
                self.net.send("band_down");
            }
            r.on_hover_text("Click: band up · right-click: band down");
            for (i, lbl, val, cmd, tip) in [
                (1, "INPUT", dash(s("input")), "input", "Click: next input"),
                (2, "ANT", dash(ant), "antenna", "Click: next antenna"),
                (4, "POWER", dash(s("levelText")), "power", pwr_tip),
            ] {
                let r = tile(&mut c[i], p, d, lbl, &val, p.text, p.panel2, en(cmd));
                if r.clicked() {
                    self.net.send(cmd);
                }
                r.on_hover_text(tip);
            }
            let r = tile(&mut c[3], p, d, "ATU", &dash(atu), atu_fg, atu_fill, tune_ok);
            if r.clicked() {
                self.net.send("tune");
            }
            r.on_hover_text(tune_tip);
            tile(&mut c[5], p, d, "BANK", &if bank == "x" && has_st { "—".into() } else { dash(bank) }, p.text, p.panel2, false);
        });
    }

    /// MENU > VIEW: the app's size (all of it: text, buttons, gaps), for screens where even
    /// COMPACT is too big, or for reading from across the room.
    fn view_tab(&mut self, ui: &mut egui::Ui, p: &Pal, d: &Dims, fs: f32, bh: f32) {
        // A slider; the new size is applied when it is let go (applied while dragging, the
        // slider itself would grow or shrink under the pointer).
        let z = self.prefs.scale;
        let mut v = self.scale_drag.unwrap_or(z) * 100.0;
        ui.label(RichText::new(format!("App size: {:.0}%", v)).size(fs).color(p.dim));
        ui.horizontal(|ui| {
            ui.spacing_mut().slider_width = 200.0;
            let r = ui.add(
                egui::Slider::new(&mut v, SCALE_MIN * 100.0..=SCALE_MAX * 100.0)
                    .step_by(5.0)
                    .show_value(false),
            );
            if r.dragged() {
                self.scale_drag = Some(v / 100.0);
            } else if r.changed() || r.drag_stopped() {
                self.scale_drag = None;
                self.set_scale(ui.ctx(), v / 100.0);
            }
            if button(ui, "RESET", 62.0, bh, fs, p.text, p.panel2, p.line, (z - 1.0).abs() > 0.001, d.radius) {
                self.scale_drag = None;
                self.set_scale(ui.ctx(), 1.0);
            }
        });
        ui.label(
            RichText::new("Scales everything, in any layout.\nShortcuts: Ctrl + / Ctrl − / Ctrl 0 (⌘ on a Mac).")
                .size(fs - 1.0)
                .color(p.dim),
        );
        ui.label(RichText::new("Layout").size(fs).color(p.dim));
        ui.horizontal(|ui| {
            let cur = self.prefs.view();
            for v in [View::Full, View::Compact, View::Small] {
                let on = cur == v;
                let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                if button(ui, v.label(), 84.0, bh, fs, fg, fill, line, true, d.radius) {
                    self.prefs.set_view(v);
                }
            }
        });
        // Theme and sound are also header buttons, except in SMALL, which has room for neither.
        ui.label(RichText::new("Theme and audio alerts").size(fs).color(p.dim));
        ui.horizontal(|ui| {
            for (label, v) in [("AUTO", "auto"), ("DARK", "dark"), ("LIGHT", "light")] {
                let on = self.prefs.theme == v;
                let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                if button(ui, label, 62.0, bh, fs, fg, fill, line, true, d.radius) {
                    self.prefs.theme = v.into();
                }
            }
            let on = self.prefs.sound;
            let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
            if button(ui, if on { "SOUND ON" } else { "SOUND OFF" }, 84.0, bh, fs, fg, fill, line, true, d.radius) {
                self.prefs.sound = !on;
                self.settings.sound.store(!on, Ordering::Relaxed);
            }
        });
        ui.label(RichText::new("Blinking STANDBY, TUNING and warnings").size(fs).color(p.dim));
        ui.horizontal(|ui| {
            for (label, v) in [("FLASHING", true), ("STEADY", false)] {
                let on = self.prefs.flash == v;
                let (fg, fill, line) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                if button(ui, label, 84.0, bh, fs, fg, fill, line, true, d.radius) {
                    self.prefs.flash = v;
                }
            }
        });
    }

    /// Whether a blinking chip shows its bright side now (1 s cycle). Always, without a redraw for
    /// the clock, when flashing is switched off.
    fn lit(&self, ctx: &egui::Context) -> bool {
        if !self.prefs.flash {
            return true;
        }
        let ms = chrono::Local::now().timestamp_subsec_millis();
        pace::repaint_in(ctx, pace::to_next_half_second(ms));
        ms < 500
    }

    fn set_scale(&mut self, ctx: &egui::Context, z: f32) {
        self.prefs.scale = clamp_scale(z);
        ctx.set_zoom_factor(self.prefs.scale);
    }

    /// Keep the window's size in step with the app size: when it changes, the window grows or
    /// shrinks with it, so the layout looks the same, only bigger or smaller. Returns the width
    /// (in points) the window should have, when it has to change.
    fn rescale(&mut self, ctx: &egui::Context) -> Option<f32> {
        // The window's real size: before it is known, egui reports a placeholder.
        let (native, inner) = ctx.input(|i| (i.viewport().native_pixels_per_point, i.viewport().inner_rect));
        let (native, inner) = (native?, inner?);
        let Some(seen) = self.scale_seen else {
            // First frame with a size: the window was opened at 100% (with the width eframe saved,
            // in points). Keep that width in points, so the window opens at the saved size.
            self.width_pts = inner.width();
            self.scale_seen = Some(1.0);
            ctx.set_zoom_factor(self.prefs.scale);
            return None;
        };
        // Ctrl + / - / 0 change egui's zoom directly: remember (and limit) that too.
        let zf = ctx.zoom_factor();
        if (zf - self.prefs.scale).abs() > 0.001 {
            self.prefs.scale = clamp_scale(zf);
            if (self.prefs.scale - zf).abs() > 0.001 {
                ctx.set_zoom_factor(self.prefs.scale);
            }
        }
        // The size in effect this frame (a change takes effect on the frame after it was made).
        let z = ctx.pixels_per_point() / native;
        if (z - seen).abs() < 0.001 {
            // Unchanged: follow the user's own resizing. (Right after a change the window can
            // report its old size for a frame, which is the same width in points.)
            self.width_pts = inner.width();
            return None;
        }
        self.scale_seen = Some(z);
        // The smallest window size is in points too: send it again in the new size.
        ctx.send_viewport_cmd(egui::ViewportCommand::MinInnerSize(MIN_SIZE));
        // Same width in points as before the change, so a new width on screen.
        Some(self.width_pts)
    }

    /// MENU > INFO: what we know about this amp. Firmware and series come from SYSTEM INFO, read
    /// the first time amp settings are used (or with READ FIRMWARE).
    fn info_tab(&mut self, ui: &mut egui::Ui, p: &Pal, d: &Dims, live: bool, fs: f32, bh: f32) {
        let (m, busy) = {
            let mut sh = self.net.shared.lock().unwrap();
            if sh.settings_reply.as_ref().is_some_and(|(a, _)| a == "identify") {
                let (_, v) = sh.settings_reply.take().unwrap();
                self.info_note = if v["ok"] == true { v["note"].as_str().unwrap_or_default().to_string() } else { format!("Not read: {}", v["error"].as_str().unwrap_or("failed")) };
            }
            (sh.msg.clone().unwrap_or_default(), sh.settings_busy.clone())
        };
        let st = &m["status"];
        let pr = &st["profile"];
        let ai = &m["ampInfo"];
        let u = m["tempUnit"].as_str().map(|u| format!("°{u}")).unwrap_or_default();
        let s = |v: &Value| v.as_str().filter(|x| !x.is_empty()).map(String::from);
        let n = |v: &Value| v.as_u64().map(|x| x.to_string());
        let rows: Vec<(&str, Option<String>)> = vec![
            ("Model", s(&pr["name"]).or_else(|| s(&ai["model"]))),
            ("Firmware", if ai.is_null() { Some("not read yet".into()) } else { s(&ai["firmware"]) }),
            ("Series", s(&ai["series"])),
            ("Amp IP address", s(&ai["ip"])),
            (
                "Power levels",
                pr["levelWatts"].is_object().then(|| ["L", "M", "H"].map(|k| format!("{k} {} W", pr["levelWatts"][k])).join(" · ")),
            ),
            ("Antennas", n(&pr["antennas"])),
            ("Temperature", pr["tempWarn"].as_u64().map(|w| format!("warning {w}{u}, hot {}{u}", pr["tempHot"]))),
            (
                "Now",
                (st.is_object() && m["online"] == true).then(|| format!("input {} · bank {} · {} · ant {}", st["input"], vstr(&st["bank"]), vstr(&st["band"]), st["txAntenna"])),
            ),
            (
                "Serial port",
                s(&m["serialPort"]).map(|sp| match n(&m["baud"]) {
                    Some(b) => format!("{sp} @ {b} baud"),
                    None => sp,
                }),
            ),
            ("Protocol", s(&m["protocol"])),
            (
                "Link",
                Some(format!(
                    "{} status replies · {} bad · {} missed",
                    m["stats"]["frames"].as_u64().unwrap_or(0),
                    m["stats"]["badFrames"].as_u64().unwrap_or(0),
                    m["stats"]["missed"].as_u64().unwrap_or(0)
                )),
            ),
            (
                "Server",
                if matches!(self.net.target(), Target::Local) {
                    Some("none (local mode)".into())
                } else {
                    s(&m["server"]["version"]).map(|v| format!("spe-server {v} (built {})", vstr(&m["server"]["built"])))
                },
            ),
            ("App", Some(format!("spe-dash {}", env!("CARGO_PKG_VERSION")))),
        ];
        egui::Grid::new("amp-info").num_columns(2).spacing([12.0, 3.0]).show(ui, |ui| {
            for (k, v) in rows {
                if let Some(v) = v {
                    ui.label(RichText::new(k).size(fs).color(p.dim));
                    ui.label(RichText::new(v).size(fs).color(p.text));
                    ui.end_row();
                }
            }
        });
        let one_k = m["protocol"].as_str().is_some_and(|x| x.starts_with("1K"));
        let ok = live && st["operate"] != true && busy.is_none();
        let label = if busy.as_deref() == Some("identify") {
            "READING…"
        } else if ai.is_null() {
            "READ FIRMWARE"
        } else {
            "READ FIRMWARE AGAIN"
        };
        if button(ui, label, 326.0, bh, fs, p.text, p.panel2, p.line, ok, d.radius) {
            self.info_note.clear();
            self.net.settings(serde_json::json!({ "action": "identify", "refresh": !ai.is_null() }), ui.ctx());
        }
        ui.label(
            RichText::new(match self.info_note.as_str() {
                "" if one_k => "Opens the CAT report on the amp (CAT key). The amp must be in STANDBY.",
                "" => "Reads SYSTEM INFO on the amp (CAT key). The amp must be in STANDBY.",
                note => note,
            })
                .size(fs - 1.0)
                .color(if self.info_note.is_empty() { p.dim } else { p.red_ink }),
        );
    }

    fn test(&mut self, c: Cue) {
        // Like the web page: a test also switches alerts on, so a test you hear means cues play.
        self.prefs.sound = true;
        self.settings.sound.store(true, Ordering::Relaxed);
        let _ = self.snd.send(c);
    }
}

// ---------- fonts: the system UI font, with a real bold ----------

fn bold() -> egui::FontFamily {
    egui::FontFamily::Name("bold".into())
}

/// Uses the system's UI font (Segoe UI on Windows, Arial on the Mac) and its bold weight; egui's
/// own font stays as the fallback for symbols. Missing files, and fonts whose letters are empty,
/// are skipped.
fn setup_fonts(ctx: &egui::Context) {
    #[cfg(windows)]
    let (reg, bld) = ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf");
    #[cfg(target_os = "macos")]
    let (reg, bld) = ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf");
    #[cfg(not(any(windows, target_os = "macos")))]
    let (reg, bld) = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf");
    let mut fonts = egui::FontDefinitions::default();
    let fallback = fonts.families.get(&egui::FontFamily::Proportional).cloned().unwrap_or_default();
    if let Some(b) = read_font(reg) {
        fonts.font_data.insert("sys".into(), Arc::new(egui::FontData::from_owned(b)));
        fonts.families.entry(egui::FontFamily::Proportional).or_default().insert(0, "sys".into());
    }
    let mut bold_list = fallback.clone();
    if let Some(b) = read_font(bld) {
        fonts.font_data.insert("sys-bold".into(), Arc::new(egui::FontData::from_owned(b)));
        bold_list.insert(0, "sys-bold".into());
    }
    fonts.families.insert(bold(), bold_list);
    ctx.set_fonts(fonts);
}

fn read_font(path: &str) -> Option<Vec<u8>> {
    let data = std::fs::read(path).ok()?;
    let ok = textcheck::font_ok(&data);
    if !ok {
        spe_core::log!("font check: {path} has no usable letters, using the built-in font instead");
    }
    ok.then_some(data)
}

// ---------- small drawing helpers ----------

/// A status chip; `click`: it also works as a key (outlined, hand cursor).
#[allow(clippy::too_many_arguments)]
fn chip(ui: &mut egui::Ui, text: &str, fg: Color32, bg: Color32, size: f32, min_w: f32, h: f32, click: bool) -> egui::Response {
    let font = FontId::new(size, bold());
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, fg);
    let w = (galley.size().x + size * 1.2).max(min_w);
    let (rect, r) = ui.allocate_exact_size(Vec2::new(w, h), if click { Sense::click() } else { Sense::hover() });
    ui.painter().rect_filled(rect, CornerRadius::same(5), bg);
    if click {
        let line = if r.hovered() { ui.visuals().widgets.hovered.fg_stroke.color } else { ui.visuals().widgets.inactive.bg_stroke.color };
        ui.painter().rect_stroke(rect, CornerRadius::same(5), Stroke::new(1.0_f32, line), egui::StrokeKind::Inside);
    }
    ui.painter().galley(rect.center() - galley.size() / 2.0, galley, fg);
    if click { r.on_hover_cursor(egui::CursorIcon::PointingHand) } else { r }
}

/// A small key with the power symbol (drawn: the UI fonts don't all have the ⏻ character).
fn power_key(ui: &mut egui::Ui, size: Vec2, fg: Color32, bg: Color32, line: Color32, enabled: bool) -> egui::Response {
    let (rect, r) = ui.allocate_exact_size(size, if enabled { Sense::click() } else { Sense::hover() });
    let line = if enabled && r.hovered() { ui.visuals().widgets.hovered.fg_stroke.color } else { line };
    let fg = if enabled { fg } else { fg.gamma_multiply(0.4) };
    let painter = ui.painter();
    painter.rect(rect, CornerRadius::same(4), bg, Stroke::new(1.0_f32, line), egui::StrokeKind::Inside);
    let (c, rad) = (rect.center(), size.y * 0.27);
    let st = Stroke::new(1.6_f32, fg);
    // A ring open at the top, and a bar through the gap.
    let pts: Vec<egui::Pos2> = (0..=24)
        .map(|i| {
            let a = (-90.0f32 + 40.0 + i as f32 * (360.0 - 80.0) / 24.0).to_radians();
            c + Vec2::new(a.cos(), a.sin()) * rad
        })
        .collect();
    painter.add(egui::Shape::line(pts, st));
    painter.line_segment([c - Vec2::new(0.0, rad * 1.25), c - Vec2::new(0.0, rad * 0.25)], st);
    if enabled { r.on_hover_cursor(egui::CursorIcon::PointingHand) } else { r }
}

/// A meter on one line: a bar with its name (left) and value (right) written on it. The text is
/// white over the filled part and the normal text colour over the rest, so it reads in either theme.
#[allow(clippy::too_many_arguments)]
fn text_bar(ui: &mut egui::Ui, p: &Pal, d: &Dims, h: f32, frac: f32, color: Color32, name: &str, val: &str) {
    text_bar_sized(ui, p, d, Vec2::new(ui.available_width(), h), frac, color, name, val);
}

/// `text_bar` with its width given too.
#[allow(clippy::too_many_arguments)]
fn text_bar_sized(ui: &mut egui::Ui, p: &Pal, d: &Dims, size: Vec2, frac: f32, color: Color32, name: &str, val: &str) {
    let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
    let r = CornerRadius::same(d.radius.saturating_sub(2));
    let painter = ui.painter();
    painter.rect_filled(rect, r, p.panel2);
    let split = rect.left() + rect.width() * frac.clamp(0.0, 1.0);
    let filled = egui::Rect::from_min_max(rect.min, egui::pos2(split, rect.max.y));
    if frac > 0.0 {
        painter.rect_filled(filled, r, color);
    }
    bar_text(ui, p, d, rect, frac, name, val);
}

/// Name (left) and value (right) written on a bar filled to `frac`: white over the fill, the
/// normal text colours over the rest.
fn bar_text(ui: &egui::Ui, p: &Pal, d: &Dims, rect: egui::Rect, frac: f32, name: &str, val: &str) {
    let painter = ui.painter();
    let split = rect.left() + rect.width() * frac.clamp(0.0, 1.0);
    let filled = egui::Rect::from_min_max(rect.min, egui::pos2(split, rect.max.y));
    let rest = egui::Rect::from_min_max(egui::pos2(split, rect.min.y), rect.max);
    let pad = d.pad * 0.8;
    for (clip, name_c, val_c) in [(filled, Color32::WHITE, Color32::WHITE), (rest, p.dim, p.text)] {
        let pt = painter.with_clip_rect(clip.intersect(painter.clip_rect()));
        pt.text(egui::pos2(rect.left() + pad, rect.center().y), Align2::LEFT_CENTER, name, FontId::proportional(d.small), name_c);
        pt.text(egui::pos2(rect.right() - pad, rect.center().y), Align2::RIGHT_CENTER, val, FontId::new(d.tile, bold()), val_c);
    }
}

/// A readout tile: caption above a value. `key`: the tile is also a key (hover and click).
#[allow(clippy::too_many_arguments)]
fn tile(ui: &mut egui::Ui, p: &Pal, d: &Dims, lbl: &str, val: &str, fg: Color32, fill: Color32, key: bool) -> egui::Response {
    let r = Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, if key { p.line } else { fill }))
        .corner_radius(CornerRadius::same(d.radius.saturating_sub(2)))
        .inner_margin(Margin::symmetric((d.pad * 0.7) as i8, (d.pad * 0.5) as i8))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.spacing_mut().item_spacing.y = 0.0;
            ui.add(egui::Label::new(RichText::new(lbl).size(d.small).color(p.dim)).truncate().selectable(false));
            ui.add(egui::Label::new(RichText::new(val).size(d.tile).color(fg).family(bold())).truncate().selectable(false));
        })
        .response;
    if !key {
        return r;
    }
    let r = ui.interact(r.rect, r.id.with("key"), Sense::click());
    if r.hovered() {
        ui.painter().rect_stroke(r.rect, CornerRadius::same(d.radius.saturating_sub(2)), Stroke::new(1.0_f32, p.hover_line), egui::StrokeKind::Inside);
    }
    r.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn pill(ui: &mut egui::Ui, text: &str, fg: Color32, bg: Color32, size: f32) -> egui::Response {
    Frame::new()
        .fill(bg)
        .corner_radius(CornerRadius::same(99))
        .inner_margin(Margin::symmetric(7, 2))
        // The label's own response: it takes the hover, so a tooltip on the frame never shows.
        .show(ui, |ui| ui.add(egui::Label::new(RichText::new(text).size(size).color(fg)).selectable(false)))
        .inner
}

#[allow(clippy::too_many_arguments)]
fn button(
    ui: &mut egui::Ui, text: &str, w: f32, h: f32, size: f32, fg: Color32, fill: Color32, line: Color32, enabled: bool,
    radius: u8,
) -> bool {
    let b = egui::Button::new(RichText::new(text).size(size).color(fg).family(bold()))
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, line))
        .corner_radius(CornerRadius::same(radius));
    ui.add_enabled_ui(enabled, |ui| ui.add_sized([w, h], b).clicked()).inner
}

fn pct(v: f32, lo: f32, hi: f32) -> f32 {
    ((v - lo) / (hi - lo)).clamp(0.0, 1.0)
}

/// Meter caption row: name left, value (bold) + unit right.
fn meter_label(ui: &mut egui::Ui, p: &Pal, d: &Dims, name: &str, val: &str, unit: &str, big: bool, extra: &str) {
    ui.horizontal(|ui| {
        ui.label(RichText::new(name).size(d.label).color(p.dim));
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            // value and unit as one text, sharing a baseline
            let mut job = egui::text::LayoutJob::default();
            let fmt = |size: f32, fam: egui::FontFamily, color: Color32| egui::TextFormat {
                font_id: FontId::new(size, fam),
                color,
                valign: Align::BOTTOM,
                ..Default::default()
            };
            job.append(val, 0.0, fmt(if big { d.big } else { d.val }, bold(), p.text));
            if !unit.is_empty() {
                job.append(unit, 2.0, fmt(d.label + 1.0, egui::FontFamily::Proportional, p.text));
            }
            if !extra.is_empty() {
                job.append(extra, 6.0, fmt(d.small, egui::FontFamily::Proportional, p.dim));
            }
            ui.label(job);
        });
    });
}

fn bar(ui: &mut egui::Ui, p: &Pal, h: f32, frac: f32, color: Color32) -> egui::Rect {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
    let r = CornerRadius::same((h / 3.0).min(4.0) as u8);
    ui.painter().rect_filled(rect, r, p.panel2);
    if frac > 0.0 {
        let mut f = rect;
        f.set_width(rect.width() * frac);
        ui.painter().rect_filled(f, r, color);
    }
    rect
}

/// Power bar: gradient green -> amber -> red over the whole scale, filled up to `frac`.
fn power_bar(ui: &mut egui::Ui, p: &Pal, h: f32, frac: f32, peak: f32) -> egui::Rect {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
    let r = CornerRadius::same((h / 3.0).min(4.0) as u8);
    let painter = ui.painter();
    painter.rect_filled(rect, r, p.panel2);
    let stops = [(0.0, p.green_lo), (0.6, p.green), (0.85, p.amber), (1.0, p.red)];
    let lerp = |a: Color32, b: Color32, t: f32| {
        let m = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * t).round() as u8;
        Color32::from_rgb(m(a.r(), b.r()), m(a.g(), b.g()), m(a.b(), b.b()))
    };
    let mut mesh = egui::Mesh::default();
    let x_at = |t: f32| rect.left() + rect.width() * t;
    for w in stops.windows(2) {
        let ((t0, c0), (t1, c1)) = (w[0], w[1]);
        if frac <= t0 {
            break;
        }
        let te = frac.min(t1);
        let ce = lerp(c0, c1, (te - t0) / (t1 - t0));
        let i = mesh.vertices.len() as u32;
        mesh.colored_vertex(egui::pos2(x_at(t0), rect.top()), c0);
        mesh.colored_vertex(egui::pos2(x_at(te), rect.top()), ce);
        mesh.colored_vertex(egui::pos2(x_at(te), rect.bottom()), ce);
        mesh.colored_vertex(egui::pos2(x_at(t0), rect.bottom()), c0);
        mesh.add_triangle(i, i + 1, i + 2);
        mesh.add_triangle(i, i + 2, i + 3);
    }
    painter.add(egui::Shape::mesh(mesh));
    if peak > 0.0 {
        let x = x_at(peak).clamp(rect.left() + 1.5, rect.right() - 1.5);
        painter.line_segment(
            [egui::pos2(x, rect.top()), egui::pos2(x, rect.bottom())],
            Stroke::new(3.0_f32, p.peak.gamma_multiply(0.85)),
        );
    }
    rect
}

fn scale(ui: &mut egui::Ui, p: &Pal, d: &Dims, max_w: f32) {
    let h = d.small + 3.0;
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
    for i in 0..=5 {
        let t = i as f32 / 5.0;
        let anchor = match i { 0 => Align2::LEFT_TOP, 5 => Align2::RIGHT_TOP, _ => Align2::CENTER_TOP };
        ui.painter().text(
            egui::pos2(rect.left() + rect.width() * t, rect.top() + 1.0),
            anchor,
            format!("{}", (max_w / 5.0 * i as f32).round()),
            FontId::proportional(d.small),
            p.dim,
        );
    }
}

fn section(ui: &mut egui::Ui, p: &Pal, d: &Dims, add: impl FnOnce(&mut egui::Ui)) {
    Frame::new()
        .fill(p.panel)
        .stroke(Stroke::new(1.0_f32, p.line))
        .corner_radius(CornerRadius::same(d.radius))
        .inner_margin(Margin::same(d.pad as i8))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.spacing_mut().item_spacing.y = d.gap * 0.6;
            add(ui);
        });
}

/// Equal-width buttons across the row.
fn row_w(ui: &egui::Ui, n: usize, gap: f32) -> f32 {
    ((ui.available_width() - gap * (n as f32 - 1.0)) / n as f32).floor()
}

impl eframe::App for App {
    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        eframe::set_value(storage, eframe::APP_KEY, &self.prefs);
    }

    fn auto_save_interval(&self) -> Duration {
        Duration::from_secs(5)
    }

    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // A saved position can be off screen after a monitor was unplugged: move it back.
        if !self.fitted {
            self.fitted = onscreen::fit(ctx);
        }
        #[cfg(target_os = "macos")]
        if !self.layer_pinned {
            self.layer_pinned = macwin::pin_layer(_frame);
        }
        let new_w = self.rescale(ctx);
        if !self.menu_open {
            self.hotkeys.picking = None;
        }
        self.hotkeys.sync(&self.prefs.hotkeys);
        self.amp_settings.win = self.prefs.settings_win;
        self.amp_settings.show(ctx, &self.net);
        self.prefs.settings_win = self.amp_settings.win;
        let dark = self.dark_applied.unwrap_or(true);
        self.fine_tune.win = self.prefs.fine_win;
        self.fine_tune.show(ctx, &self.net, if dark { &DARK } else { &LIGHT }, self.prefs.flash);
        self.prefs.fine_win = self.fine_tune.win;
        // Closing the app must not leave a fine-tuning running unseen, with the radio transmitting.
        if ctx.input(|i| i.viewport().close_requested()) && self.fine_tune.hold_close(ctx, &self.net) {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
        }
        // In local mode a settings job runs inside this app: quitting would stop it halfway, with
        // the amp left in a menu and possibly half its changes made. Hold the first close back and
        // say so; a second close within 10 s quits anyway. (Through a server the job carries on.)
        if ctx.input(|i| i.viewport().close_requested()) && matches!(self.net.target(), Target::Local) {
            let busy = self.net.shared.lock().unwrap().settings_busy.clone();
            if busy.is_some() && self.close_held.is_none_or(|t| t.elapsed() > Duration::from_secs(10)) {
                ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
                self.close_held = Some(Instant::now());
                self.net.shared.lock().unwrap().flash =
                    Some(("Amp settings job still running: closing now stops it halfway. Wait, or close again to quit anyway.".into(), Instant::now()));
            }
        }
        // Theme: AUTO follows the system (egui gets the OS theme and its changes).
        let dark = match self.prefs.theme.as_str() {
            "dark" => true,
            "light" => false,
            _ => ctx.input(|i| i.raw.system_theme).map(|t| t == egui::Theme::Dark).unwrap_or(true),
        };
        if self.dark_applied != Some(dark) {
            ctx.set_visuals(if dark { egui::Visuals::dark() } else { egui::Visuals::light() });
            self.dark_applied = Some(dark);
        }
        let p = if dark { DARK } else { LIGHT };
        let view = self.prefs.view();
        let (compact, small) = (view != View::Full, view == View::Small);
        let d = match view { View::Full => &FULL, View::Compact => &COMPACT, View::Small => &SMALL };

        let (msg, ws_up, ever_up, flash, last_change, ports, ports_note, tune, tune_result, link, flash_at, flash_cued) = {
            let mut sh = self.net.shared.lock().unwrap();
            if sh.flash.as_ref().is_some_and(|(_, t)| t.elapsed() > Duration::from_secs(5)) {
                sh.flash = None;
            }
            if sh.tune_result.as_ref().is_some_and(|(_, _, t)| t.elapsed() > Duration::from_secs(12)) {
                sh.tune_result = None;
            }
            (
                sh.msg.clone().unwrap_or(Value::Null),
                sh.ws_up,
                sh.ever_up,
                sh.flash.as_ref().map(|f| f.0.clone()),
                sh.last_change,
                sh.ports.clone(),
                sh.ports_note.clone(),
                sh.tune,
                sh.tune_result.as_ref().map(|(t, ok, _)| (t.clone(), *ok)),
                sh.msg.as_ref().map(|m| sh.link.describe(m)),
                sh.flash.as_ref().map(|f| f.1),
                sh.flash_cued,
            )
        };
        // A refused command or failed request shows a flash message: sound the warning once for each.
        if flash_at.is_some() && flash_at != self.flash_heard && flash_at != flash_cued {
            self.net.cue(Cue::Warn);
        }
        if flash_at.is_some() {
            self.flash_heard = flash_at;
        }
        if flash.is_some() || tune_result.is_some() {
            ctx.request_repaint_after(Duration::from_millis(500));
        }
        let st = &msg["status"];
        // Readings (power, SWR, V, I, temperature, band, input…) only while the amp answers: the
        // last STATUS is kept for the model and scales, but its values are stale once it's off.
        let has_st = ws_up && msg["online"] == true && st.is_object();
        let port_open = ws_up && msg["portOpen"] == true;
        // Closed on request so another program can use it; None: a server too old for that.
        let released = msg["portReleased"].as_bool().filter(|_| ws_up);
        // Opening the port, or waiting for the first answer on it (or after POWER ON).
        let connecting = ws_up && msg["connecting"] == true;
        let shutting = ws_up && matches!(msg["powerState"].as_str(), Some("shutting_down" | "waiting_off"));
        let lcd_only = ws_up && msg["powerState"] == "lcd_only";
        let queued = shutting && msg["powerOnQueued"] == true;
        let wake_cmd = if queued { "cancel_power_on" } else { "power_on" };
        let wake_label = if queued { "CANCEL ON" } else if shutting { "QUEUE ON" } else { "POWER ON" };
        let live = ws_up && msg["online"] == true && st.is_object();
        let serial = vstr(&msg["serialPort"]);
        // An FTDI D2XX (USB ID) port shows as its bare serial number.
        let serial_shown = spe_core::d2xx::display(&serial).to_string();
        let port_short = spe_core::ports::short_name(&serial);
        let port_hint = vstr(&msg["portHint"]);
        let local = self.prefs.local;
        let (temp_setting, temp_unit) = (vstr(&msg["tempUnitSetting"]), vstr(&msg["tempUnit"]));

        // peak hold: 1.5 s, then falls at 800 W/s
        let now = Instant::now();
        let dt = now.duration_since(self.last_frame).as_secs_f32().min(0.2);
        self.last_frame = now;
        let power = if has_st { vnum(&st["power"]) } else { 0.0 };
        if power >= self.peak {
            self.peak = power;
            self.peak_at = now;
        } else if now.duration_since(self.peak_at) >= pace::PEAK_HOLD {
            self.peak = (self.peak - 800.0 * dt).max(power);
        }
        if let Some(t) = pace::peak_repaint(self.peak, power, now.duration_since(self.peak_at)) {
            pace::repaint_in(ctx, t);
        }

        // Model scales: from the server's per-model profile (newer spe-server), else from the ID.
        let model = vstr(&st["model"]);
        let prof = &st["profile"];
        let (old_levels, old_name, old_amps): ([f32; 3], &str, f32) = match model.as_str() {
            "10K" => ([600.0, 600.0, 1000.0], "SPE EXPERT 1K-FA", 50.0),
            "13K" => ([500.0, 900.0, 1300.0], "SPE EXPERT 1.3K-FA", 50.0),
            "15K" => ([500.0, 1000.0, 1500.0], "SPE EXPERT 1.5K-FA", 60.0),
            "15T" => ([500.0, 1000.0, 1500.0], "SPE EXPERT 1.5K-FA TAURUS", 60.0),
            "10T" => ([500.0, 1000.0, 1000.0], "SPE EXPERT 1K-FA TAURUS", 50.0),
            "20K" => ([500.0, 1000.0, 2000.0], "SPE EXPERT 2K-FA", 80.0),
            _ => ([500.0, 1000.0, 1500.0], "SPE EXPERT", 60.0),
        };
        let pnum = |k: &str, dflt: f32| if prof[k].is_number() { vnum(&prof[k]) } else { dflt };
        let lw = &prof["levelWatts"];
        let level = vstr(&st["level"]);
        let level_w = match level.as_str() {
            "L" => if lw["L"].is_number() { vnum(&lw["L"]) } else { old_levels[0] },
            "M" => if lw["M"].is_number() { vnum(&lw["M"]) } else { old_levels[1] },
            _ => if lw["H"].is_number() { vnum(&lw["H"]) } else { old_levels[2] },
        };
        let max_w = (level_w / 100.0f32).ceil() * 100.0;
        let title = if prof["name"].is_string() { vstr(&prof["name"]) } else { old_name.to_string() };
        let (amp_scale, volt_scale) = (pnum("currentScale", old_amps), pnum("voltageScale", 60.0));
        let (temp_warn, temp_hot, temp_scale) = (pnum("tempWarn", 60.0), pnum("tempHot", 75.0), pnum("tempScale", 90.0));

        // The drive limit pop-up opens when the amp shows the limit, after an arrow key.
        let reading = drive::Reading {
            live,
            limit: msg["driveLimit"].as_u64(),
            band: vstr(&st["band"]),
            level_text: vstr(&st["levelText"]),
            level_watts: level_w,
            operate: st["operate"] == true,
            tx: st["tx"] == true,
            power,
            overdrive: st["alarm"] == "D" || st["warning"] == "P",
        };
        if self.drive.update(&reading) {
            self.close_menu = self.menu_open;
        }

        // ---------- header ----------
        let mut used_h = 0.0f32; // panel heights + body content, to fit the window to it
        used_h += egui::TopBottomPanel::top("hdr")
            .frame(Frame::new().fill(p.panel).inner_margin(Margin::symmetric((d.pad + 2.0) as i8, (d.pad * 0.6) as i8)))
            .show(ctx, |ui| {
                ui.spacing_mut().item_spacing = Vec2::new(d.gap * 0.6, d.gap * 0.5);
                // COMPACT and SMALL: the power key keeps the top right corner; the rest wraps
                // in the width left of it.
                let key = Vec2::new(d.hdr_btn_h + 6.0, d.hdr_btn_h);
                let full_w = ui.available_width();
                let wrap_w = if compact { full_w - key.x - d.gap } else { full_w };
                ui.horizontal_top(|ui| {
                ui.allocate_ui_with_layout(Vec2::new(wrap_w, 0.0), Layout::left_to_right(Align::Center).with_main_wrap(true), |ui| {
                    ui.set_max_width(wrap_w);
                    // SMALL: just the model ("1.3K-FA"), the rest is on every SPE amp.
                    let t = if small { title.strip_prefix("SPE EXPERT ").unwrap_or(&title) } else { &title };
                    ui.label(RichText::new(t).size(d.font).color(p.text).family(bold()));
                    let conn = if !ws_up {
                        if local { "STARTING".to_string() } else if ever_up { "NO SERVER".to_string() } else { "CONNECTING".to_string() }
                    } else if released == Some(true) {
                        "NOT CONNECTED".to_string()
                    } else if lcd_only {
                        "LCD ONLY".to_string()
                    } else if msg["powerState"] == "unconfirmed" {
                        "UNCONFIRMED".to_string()
                    } else if shutting {
                        (if queued { "ON QUEUED" } else if msg["powerState"] == "waiting_off" { "WAIT OFF" } else { "SHUTDOWN" }).to_string()
                    } else if connecting {
                        "CONNECTING".to_string()
                    } else if !port_open {
                        // The amp's port or USB chip can't be found or opened.
                        "NO RESPONSE".to_string()
                    } else if live {
                        "ONLINE".to_string()
                    } else {
                        // The port is fine, the amp just doesn't answer: almost always switched
                        // off (its USB chip runs from the cable). Not shown as an error.
                        "AMP OFF".to_string()
                    };
                    let (fg, bg) = if live {
                        (p.green_ink, p.ok_bg)
                    } else if released == Some(true) {
                        (p.amber_ink, p.warn_bg)
                    } else if connecting {
                        (p.text, p.on_bg)
                    } else if ws_up && port_open {
                        (p.text, p.panel2)
                    } else {
                        (p.red_ink, p.bad_bg)
                    };
                    let r = pill(ui, &conn, fg, bg, d.small);
                    if released == Some(true) {
                        let r = r.interact(Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
                        let tip = format!("{port_short} is free for other programs to use.\nClick to connect to {port_short} again.");
                        if r.on_hover_text(tip).clicked() {
                            self.net.release_port(false, ctx);
                        }
                    } else if connecting {
                        r.on_hover_text("Waiting for the amp to answer.");
                    } else if ws_up && !port_open {
                        // Why: the port's error, and what to do about it when the link can tell.
                        let err = vstr(&msg["portError"]);
                        let e = err.strip_prefix("Opening ").and_then(|e| e.split_once(": ").map(|x| x.1)).unwrap_or(&err);
                        let mut tip = if e.is_empty() { format!("{serial_shown} is closed") } else { format!("{serial_shown}: {e}") };
                        if !port_hint.is_empty() {
                            tip += &format!("\n{port_hint}");
                        }
                        r.on_hover_text(tip);
                    } else if ws_up && port_open {
                        let off = "No reply from the amp: it's probably switched off. POWER ON turns it on.";
                        match (&link, live) {
                            (Some(l), true) => { r.on_hover_text(l); }
                            (Some(l), false) => { r.on_hover_text(format!("{off}\n{l}")); }
                            (None, false) => { r.on_hover_text(off); }
                            (None, true) => {}
                        }
                    }

                    // serial port selector (list refreshed whenever it is opened)
                                        let mut pick = None;
                    let mut release = false;
                    let cb = egui::ComboBox::from_id_salt("port")
                        // Short ("COM3", "ttyUSB0", the USB ID serial) so the header doesn't wrap;
                        // the open list has the descriptions.
                        .selected_text(RichText::new(if released == Some(true) { "Not connected" } else { port_short }).size(d.small + 1.0))
                        .width(if compact { 70.0 } else { 110.0 })
                        .show_ui(ui, |ui| {
                            if ports.is_empty() {
                                ui.add_enabled(false, egui::Label::new("No serial ports or FTDI devices found"));
                            }
                            for (path, label) in &ports {
                                if ui.selectable_label(*path == serial && released != Some(true), label).clicked()
                                    && (*path != serial || released == Some(true))
                                {
                                    pick = Some(path.clone());
                                }
                            }
                            if let Some(n) = &ports_note {
                                // Wrapped: it is longer than the window is wide.
                                ui.scope(|ui| {
                                    ui.set_max_width(260.0);
                                    ui.add(egui::Label::new(RichText::new(n).size(d.small + 0.5).color(p.text)).wrap());
                                });
                            }
                            if let Some(off) = released {
                                // Leaves the port to other programs until one is picked again.
                                if ui.selectable_label(off, "Not connected").clicked() && !off {
                                    release = true;
                                }
                            }
                        });
                    if release {
                        self.net.release_port(true, ctx);
                    }
                    if cb.response.clicked() {
                        self.net.refresh_ports(ctx);
                    }
                    if let Some(path) = pick {
                        self.net.switch_port(path, ctx);
                    }
                    let hb = d.hdr_btn_h;
                    let fs = d.small + 0.5;
                    if !small {
                        ui.end_row();
                    }
                    if !small {
                    let theme_lbl = match self.prefs.theme.as_str() { "dark" => "DARK", "light" => "LIGHT", _ => "AUTO" };
                    let r = ui
                        .add_sized([0.0, hb], egui::Button::new(RichText::new(theme_lbl).size(fs).color(p.text).family(bold()))
                            .fill(p.panel2).stroke(Stroke::new(1.0_f32, p.line)))
                        .on_hover_text(match theme_lbl {
                            "AUTO" => "Theme follows the system (click: dark)",
                            "DARK" => "Dark theme (click: light)",
                            _ => "Light theme (click: follow the system)",
                        });
                    if r.clicked() {
                        self.prefs.theme = match self.prefs.theme.as_str() { "auto" => "dark", "dark" => "light", _ => "auto" }.into();
                    }
                    }
                    // The view in use; a click goes to the next one (FULL SIZE, COMPACT, SMALL).
                    let vl = if small { "SMALL" } else { view.label() };
                    if ui.add_sized([0.0, hb], egui::Button::new(RichText::new(vl).size(fs).color(p.text).family(bold()))
                        .fill(p.panel2).stroke(Stroke::new(1.0_f32, p.line)))
                        .on_hover_text(format!("{} layout (click: {})\nApp size: MENU > VIEW, or Ctrl + / Ctrl − / Ctrl 0", view.label(), view.next().label()))
                        .clicked()
                    {
                        self.prefs.set_view(view.next());
                    }
                    if !small {
                    let on = self.prefs.sound;
                    let (fg, bg, ln) = if on { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                    if ui.add_sized([0.0, hb], egui::Button::new(RichText::new(if on { "SOUND ON" } else { "SOUND OFF" }).size(fs).color(fg).family(bold()))
                        .fill(bg).stroke(Stroke::new(1.0_f32, ln))).on_hover_text("Audio alerts").clicked()
                    {
                        self.prefs.sound = !on;
                        self.settings.sound.store(!on, Ordering::Relaxed);
                    }
                    }
                    let (mfg, mbg, mln) = if self.menu_open { (p.text, p.on_bg, p.blue) } else { (p.text, p.panel2, p.line) };
                    let mb = egui::Button::new(RichText::new("MENU").size(fs).color(mfg).family(bold()))
                        .fill(mbg).stroke(Stroke::new(1.0_f32, mln)).min_size(Vec2::new(0.0, hb));
                    // The drop-down must stand out from the dashboard: give it a blue edge and a
                    // deep shadow (egui draws it with the context style, so swap that in just for it).
                    let saved = ctx.style();
                    ctx.style_mut(|s| {
                        s.visuals.window_fill = p.panel;
                        s.visuals.window_stroke = Stroke::new(1.5_f32, p.blue);
                        s.visuals.popup_shadow = egui::Shadow {
                            offset: [0, 8],
                            blur: 28,
                            spread: 2,
                            color: Color32::from_black_alpha(if dark { 200 } else { 90 }),
                        };
                    });
                    // (egui's `inner` is only Some on the frame the menu closes, so note it ourselves.)
                    let mut open = false;
                    egui::menu::menu_custom_button(ui, mb, |ui| {
                        open = true;
                        self.menu(ui, &p, d, port_open, live, (&temp_setting, &temp_unit));
                        if std::mem::take(&mut self.close_menu) {
                            ui.close_menu(); // the drive limit pop-up has its own arrow keys
                        }
                        // Where the drop-down ends: a short window (SMALL) grows to show all of it.
                        self.menu_bottom = ui.min_rect().bottom() + 2.0 * d.pad + 8.0;
                    });
                    ctx.set_style(saved);
                    if open {
                        // Dim the dashboard behind the open drop-down (a layer between the panels and the pop-up).
                        let dim = Color32::from_black_alpha(if dark { 150 } else { 130 });
                        ctx.layer_painter(egui::LayerId::new(egui::Order::Middle, egui::Id::new("menu_dim")))
                            .rect_filled(ctx.screen_rect(), 0.0, dim);
                    }
                    if !open {
                        self.menu_bottom = 0.0;
                    }
                    if open != self.menu_open {
                        self.menu_open = open;
                        ctx.request_repaint();
                    }
                    // The mode and TX/RX chips only while the amp answers: hidden when it's off.
                    if live {
                    let operate = st["operate"] == true;
                    let (t, fg, bg) = if tune != TuneView::Idle {
                        // Third state: a TUNE from this window, armed or searching (blinks amber).
                        let t = if tune == TuneView::Armed { "ARMED" } else { "TUNING" };
                        if self.lit(ctx) { (t, p.on_amber, p.amber) } else { (t, p.amber_ink, p.panel2) }
                    } else if operate {
                        ("OPERATE", Color32::WHITE, p.red)
                    } else {
                        // Blink (1 s cycle) so STANDBY isn't mistaken for OPERATE.
                        if self.lit(ctx) { ("STANDBY", p.on_green, p.green) } else { ("STANDBY", p.green_ink, p.panel2) }
                    };
                    let r = chip(ui, t, fg, bg, d.font, if compact { 0.0 } else { 90.0 }, hb, compact && live);
                    if compact && live {
                        // COMPACT and SMALL have no GO OPERATE / GO STANDBY button: the chip is the key.
                        if r.on_hover_text(if operate { "Click: GO STANDBY" } else { "Click: GO OPERATE" }).clicked() {
                            self.net.send("operate");
                        }
                    }
                    let tx = live && st["tx"] == true;
                    chip(ui, if tx { "TX" } else { "RX" }, if tx { Color32::WHITE } else { p.dim },
                        if tx { p.red } else { p.panel2 }, d.font, if compact { 0.0 } else { 50.0 }, hb, false);
                    }
                });
                if compact {
                    // COMPACT and SMALL have no key panel: the amp's power is this toggle (OFF asks first).
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        let (fg, bg, ln) = if live { (p.green_ink, p.ok_bg, p.ok_line) } else { (p.text, p.panel2, p.line) };
                        let r = power_key(ui, key, fg, bg, ln, port_open)
                            .on_hover_text(if shutting { wake_label } else if live || lcd_only { "Amp is on (click: SWITCH OFF)" } else { "Amp is off (click: POWER ON)" });
                        if r.clicked() {
                            if (live || lcd_only) && !shutting { self.confirm_off = true } else { self.net.send(wake_cmd) }
                        }
                    });
                }
                });
            })
            .response
            .rect
            .height();

        // ---------- banner: alarm / warning / command error ----------
        // The latest alarm or trip kept by the server stays until dismissed with a click: the amp
        // may have reported it for a moment only.
        // Any banner goes away with a click anywhere on it. The amp's current alarm or warning
        // stays hidden until its text changes.
        let ev = &msg["alarmEvent"];
        let kept = (ws_up && ev["at"].as_u64().is_some_and(|at| at > self.prefs.alarm_seen)).then(|| alarm_texts(ev));
        let live_text = |k: &str, label: &str| {
            let t = vstr(&st[k]);
            (live && !t.is_empty()).then(|| format!("{label}: {t}"))
        };
        let (live_alarm, live_warn) = (live_text("alarmText", "ALARM"), live_text("warningText", "WARNING"));
        // The amp's SWR warning: from the user's level up, and not while the tuner searches.
        let live_warn =
            live_warn.filter(|_| st["warning"] != "S" || (tune == TuneView::Idle && msg["fineTune"]["running"] != true && net::amp_swr_warning(st, self.prefs.swr_thr)));
        if self.banner_hidden.as_ref().is_some_and(|h| Some(h) != live_alarm.as_ref() && Some(h) != live_warn.as_ref()) {
            self.banner_hidden = None;
        }
        let shown = |t: &Option<String>| t.clone().filter(|t| self.banner_hidden.as_ref() != Some(t));
        enum Kind {
            Flash,
            Live,
            Kept,
            Tune,
        }
        let banner = if let Some(f) = &flash {
            Some((Kind::Flash, f.clone(), p.amber_ink, p.warn_bg))
        } else if let Some(t) = shown(&live_alarm) {
            Some((Kind::Live, t, Color32::WHITE, p.alarm_bg))
        } else if let Some((line, _)) = &kept {
            let alarm = ev["kind"] == "alarm";
            Some((Kind::Kept, format!("{line}  ×"), if alarm { Color32::WHITE } else { p.amber_ink }, if alarm { p.alarm_bg } else { p.warn_bg }))
        } else if let Some((t, ok)) = &tune_result {
            Some((Kind::Tune, t.clone(), if *ok { p.green_ink } else { p.amber_ink }, if *ok { p.ok_bg } else { p.warn_bg }))
        } else if let Some(t) = shown(&live_warn) {
            Some((Kind::Live, t, p.amber_ink, p.warn_bg))
        } else {
            None
        };
        if let Some((kind, text, fg, bg)) = banner {
            let r = egui::TopBottomPanel::top("banner")
                .frame(Frame::new().fill(bg).inner_margin(Margin::symmetric(8, (d.pad * 0.5) as i8)))
                .show(ctx, |ui| {
                    ui.vertical_centered(|ui| ui.add(egui::Label::new(RichText::new(&text).size(d.font).color(fg).family(bold())).selectable(false)));
                })
                .response;
            used_h += r.rect.height();
            let tip = match (&kind, &kept) {
                (Kind::Kept, Some((_, details))) => format!("{details}\n\nClick to dismiss"),
                _ => "Click to dismiss".into(),
            };
            let r = r.interact(egui::Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand).on_hover_text(tip);
            if r.clicked() {
                match kind {
                    Kind::Flash => self.net.shared.lock().unwrap().flash = None,
                    Kind::Tune => self.net.shared.lock().unwrap().tune_result = None,
                    Kind::Kept => self.prefs.alarm_seen = ev["at"].as_u64().unwrap_or(0),
                    Kind::Live => self.banner_hidden = Some(text),
                }
            }
        }

        // ---------- footer ----------
        if !small {
        used_h += egui::TopBottomPanel::bottom("foot")
            .frame(Frame::new().fill(p.bg).inner_margin(Margin::symmetric((d.pad + 2.0) as i8, 3)))
            .show(ctx, |ui| {
                let host = match self.net.target() {
                    Target::Local => "local mode".to_string(),
                    Target::Server(s) => s.split("://").nth(1).unwrap_or_default().to_string(),
                };
                let mut s = if serial.is_empty() { host } else { format!("{serial_shown} · {host}") };
                if let Some(t) = last_change {
                    s += &format!(" · last change {}", t.format("%H:%M:%S"));
                }
                // Versions: this app's, and the server's (the old Node.js server sends none).
                let srv = &msg["server"];
                let (sv, hover) = match srv["version"].as_str() {
                    // Local mode: the serial link is part of this app.
                    Some(_) if srv["local"] == true => (String::new(), "Local mode: the amp's serial port is opened by this app".into()),
                    Some(v) => (format!("server {v}"), format!("spe-server {v}, built {}", vstr(&srv["built"]))),
                    None if ws_up => ("Node.js server".into(), "Old Node.js server (server.js)".into()),
                    None => (String::new(), String::new()),
                };
                s += &format!(" · app {}", env!("CARGO_PKG_VERSION"));
                if !sv.is_empty() {
                    s += &format!(" · {sv}");
                }
                let tip = format!("SPE-Dash {}, built {}\n{hover}", env!("CARGO_PKG_VERSION"), env!("BUILD_DATE"));
                ui.add(egui::Label::new(RichText::new(s).size(d.small).color(p.dim)).selectable(false))
                    .on_hover_text(tip.trim_end());
            })
            .response
            .rect
            .height();
        }
        let mut body_h = 0.0f32;

        // ---------- body ----------
        egui::CentralPanel::default()
            .frame(Frame::new().fill(p.bg).inner_margin(Margin::same(d.gap as i8)))
            .show(ctx, |ui| {
                egui::ScrollArea::vertical().auto_shrink([false, false]).show(ui, |ui| {
                    ui.spacing_mut().item_spacing.y = d.gap;
                    let num = |k: &str| if has_st { vnum(&st[k]) } else { 0.0 };
                    if small {
                    // ---------- SMALL: one panel, numbers only; the readouts are the keys ----------
                    section(ui, &p, d, |ui| {
                        ui.spacing_mut().item_spacing = Vec2::new(d.gap, d.gap);
                        // Row 1: output power, the usual bar (peak mark included) with the numbers on it.
                        let h = d.tile + 4.0;
                        let pk = if self.peak > 0.0 { format!("OUTPUT  pk {}", self.peak.round()) } else { "OUTPUT".into() };
                        let r = power_bar(ui, &p, h + 2.0, pct(power, 0.0, max_w), pct(self.peak, 0.0, max_w));
                        bar_text(ui, &p, d, r, pct(power, 0.0, max_w), &pk, &if has_st { format!("{} W", power.round()) } else { String::new() });
                        // Row 2: the SWRs, each a bar with its name and value written on it (ATU left, as on the amp).
                        let (sa, su) = (num("swrAnt"), num("swrAtu"));
                        let sw = |v: f32| if v > 0.0 { net::swr_text(v) } else if has_st { "—".into() } else { String::new() };
                        let swr_c = |v: f32| if v >= 2.0 { p.red } else if v >= 1.5 { p.amber } else { p.cyan };
                        let swr_f = |v: f32| if v > 0.0 { pct(v, 1.0, 3.0) } else { 0.0 };
                        ui.columns(2, |c| {
                            text_bar(&mut c[0], &p, d, h, swr_f(su), swr_c(su), "SWR ATU", &sw(su));
                            text_bar(&mut c[1], &p, d, h, swr_f(sa), swr_c(sa), "SWR ANT", &sw(sa));
                        });
                        // Row 3: the amp's settings, each a key.
                        self.key_tiles(ui, &p, d, st, has_st, port_open, live, tune, &model);
                        // Row 4: V, I and temperature as bars.
                        let temp = num("tempUpper").max(num("tempLower")).max(num("tempCombiner"));
                        let tc = if temp >= temp_hot { p.red } else if temp >= temp_warn { p.amber } else { p.green };
                        let (v, i) = (num("voltage"), num("current"));
                        ui.columns(3, |c| {
                            text_bar(&mut c[0], &p, d, h, pct(v, 0.0, volt_scale), p.blue, "V", &if has_st { format!("{v:.1} V") } else { String::new() });
                            text_bar(&mut c[1], &p, d, h, pct(i, 0.0, amp_scale), p.violet, "I", &if has_st { format!("{i:.1} A") } else { String::new() });
                            text_bar(&mut c[2], &p, d, h, pct(temp, 0.0, temp_scale), tc, "TEMP", &if has_st { format!("{}°{temp_unit}", temp.round()) } else { String::new() });
                        });
                    });
                    } else {

                    // meters
                    section(ui, &p, d, |ui| {
                        let pk = if self.peak > 0.0 { format!("pk {}", self.peak.round()) } else { String::new() };
                        meter_label(ui, &p, d, "OUTPUT", &if has_st { format!("{}", power.round()) } else { String::new() }, if has_st { "W" } else { "" }, true, &pk);
                        power_bar(ui, &p, d.big_bar, pct(power, 0.0, max_w), pct(self.peak, 0.0, max_w));
                        scale(ui, &p, d, max_w);
                        // COMPACT: the two SWR bars side by side, on one line.
                        let swr = |ui: &mut egui::Ui, name: &str, k: &str| {
                            let v = num(k);
                            meter_label(ui, &p, d, name, &if v > 0.0 { net::swr_text(v) } else if has_st { "—".into() } else { String::new() }, "", false, "");
                            let c = if v >= 2.0 { p.red } else if v >= 1.5 { p.amber } else { p.cyan };
                            bar(ui, &p, d.bar, if v > 0.0 { pct(v, 1.0, 3.0) } else { 0.0 }, c);
                        };
                        if compact {
                            ui.columns(2, |c| {
                                swr(&mut c[0], "SWR ATU", "swrAtu");
                                swr(&mut c[1], "SWR ANT", "swrAnt");
                            });
                        } else {
                            swr(ui, "SWR ANT", "swrAnt");
                            swr(ui, "SWR ATU", "swrAtu");
                        }
                        let temp = num("tempUpper").max(num("tempLower")).max(num("tempCombiner"));
                        ui.columns(3, |c| {
                            let (v, i) = (num("voltage"), num("current"));
                            meter_label(&mut c[0], &p, d, "V PA", &if has_st { format!("{v:.1}") } else { String::new() }, if has_st { "V" } else { "" }, false, "");
                            bar(&mut c[0], &p, d.bar, pct(v, 0.0, volt_scale), p.blue);
                            meter_label(&mut c[1], &p, d, "I PA", &if has_st { format!("{i:.1}") } else { String::new() }, if has_st { "A" } else { "" }, false, "");
                            bar(&mut c[1], &p, d.bar, pct(i, 0.0, amp_scale), p.violet);
                            meter_label(&mut c[2], &p, d, "TEMP", &if has_st { format!("{}°{temp_unit}", temp.round()) } else { String::new() }, "", false, "");
                            let tc = if temp >= temp_hot { p.red } else if temp >= temp_warn { p.amber } else { p.green };
                            bar(&mut c[2], &p, d.bar, pct(temp, 0.0, temp_scale), tc);
                        });
                    });

                    // info tiles: in COMPACT also the keys, in place of the key panels below
                    if compact {
                        section(ui, &p, d, |ui| self.key_tiles(ui, &p, d, st, has_st, port_open, live, tune, &model));
                    } else {
                    section(ui, &p, d, |ui| {
                        let s = |k: &str| if has_st { vstr(&st[k]) } else { String::new() };
                        // Amp off: no reading, so nothing at all (a dash only for a field the amp left empty).
        let dash = |x: String| if !has_st { String::new() } else if x.is_empty() { "—".to_string() } else { x };
                        let mut ant = s("txAntenna");
                        let rx = s("rxAntenna");
                        if !rx.is_empty() && rx != "0r" {
                            ant += &format!(" / RX {rx}");
                        }
                        let mut atu = s("atuText");
                        if atu.is_empty() {
                            atu = s("atu");
                        }
                        if compact {
                            // The label already says ATU: "ATU ON" -> "ON", "TUNABLE ANT" -> "TUNABLE".
                            atu = atu.split(' ').filter(|w| *w != "ATU" && *w != "ANT").collect::<Vec<_>>().join(" ");
                        }
                        let bank = s("bank");
                        let tiles = [
                            ("BAND", dash(s("band"))),
                            ("INPUT", dash(s("input"))),
                            ("ANTENNA", dash(ant)),
                            ("ATU", dash(atu)),
                            (if compact { "POWER" } else { "POWER LVL" }, dash(s("levelText"))),
                            ("BANK", if bank == "x" && has_st { "—".into() } else { dash(bank) }),
                        ];
                        let per_row = if compact { 6 } else { 3 };
                        for row in tiles.chunks(per_row) {
                            ui.columns(per_row, |c| {
                                for (i, (lbl, val)) in row.iter().enumerate() {
                                    Frame::new()
                                        .fill(p.panel2)
                                        .corner_radius(CornerRadius::same(d.radius.saturating_sub(2)))
                                        .inner_margin(Margin::symmetric((d.pad * 0.7) as i8, (d.pad * 0.5) as i8))
                                        .show(&mut c[i], |ui| {
                                            ui.set_width(ui.available_width());
                                            ui.spacing_mut().item_spacing.y = 0.0;
                                            ui.add(egui::Label::new(RichText::new(*lbl).size(d.small).color(p.dim)).truncate());
                                            ui.add(egui::Label::new(RichText::new(val).size(d.tile).color(p.text).family(bold())).truncate());
                                        });
                                }
                            });
                        }
                    });

                    }

                    // controls (FULL SIZE only: COMPACT and SMALL use the tiles and header chip)
                    if !compact {
                    // controls
                    section(ui, &p, d, |ui| {
                        let g = d.gap * 0.6;
                        ui.spacing_mut().item_spacing = Vec2::new(g, g);
                        let en = |c: &str| port_open && if lcd_only { c == "switch_off" } else if c == "power_on" { shutting || !live } else { live && !shutting };
                        let fs = d.font - 1.0;
                        let operate = st["operate"] == true;
                        ui.horizontal(|ui| {
                            let w = row_w(ui, 2, g);
                            let (t, fg, ln) = if operate { ("GO STANDBY", p.green_ink, p.ok_line) } else { ("GO OPERATE", p.red_ink, p.danger_line) };
                            if button(ui, t, w, d.main_h, d.font + 1.0, fg, p.panel2, ln, en("operate"), d.radius) {
                                self.net.send("operate");
                            }
                            // While a tune runs the button says where it is, in steady amber
                            // (the header chip blinks): armed and waiting for a carrier, or
                            // searching with a seconds count.
                            let (tt, tf, tbg, tln) = match tune {
                                TuneView::Idle => ("TUNE".to_string(), p.text, p.tune_bg, p.tune_line),
                                // TUNE is a toggle: while armed the button cancels (the chip shows ARMED).
                                TuneView::Armed => ("CANCEL TUNE".to_string(), p.amber_ink, p.warn_bg, p.warn_line),
                                TuneView::Tuning { since } => {
                                    // Live ATU SWR while the tuner searches.
                                    let swr = vnum(&st["swrAtu"]);
                                    let t = if swr > 0.0 {
                                        format!("TUNING\u{2026} SWR {}", net::swr_text(swr))
                                    } else {
                                        format!("TUNING\u{2026} {} s", since.elapsed().as_secs())
                                    };
                                    (t, p.amber_ink, p.warn_bg, p.warn_line)
                                }
                            };
                            // The amp ignores TUNE in OPERATE: only offer it in STANDBY.
                            let b = egui::Button::new(RichText::new(&tt).size(d.font + 1.0).color(tf).family(bold()))
                                .fill(tbg)
                                .stroke(Stroke::new(1.0_f32, tln))
                                .corner_radius(CornerRadius::same(d.radius));
                            // Nor with a signal present (it won't arm), unless cancelling/tuning.
                            let tx_busy = st["tx"] == true && tune == TuneView::Idle;
                            let r = ui.add_enabled_ui(en("tune") && !operate && !tx_busy, |ui| ui.add_sized([w, d.main_h], b)).inner;
                            if r.clicked() {
                                self.net.send("tune");
                            }
                            if live && operate {
                                r.on_disabled_hover_text("TUNE works only in STANDBY: press GO STANDBY first");
                            } else if live && tx_busy {
                                r.on_disabled_hover_text("Stop transmitting first: TUNE arms only with no signal present");
                            }
                        });
                        let keys = |ui: &mut egui::Ui, net: &Net, list: &[(&str, &str)], fill: Color32| {
                            ui.horizontal(|ui| {
                                let w = row_w(ui, list.len(), g);
                                for (label, cmd) in list {
                                    // A label wider than its key (POWER L/M/H in a narrow window) would
                                    // widen the key and push the row past the window: shrink its text.
                                    let tw = ui.painter().layout_no_wrap(label.to_string(), FontId::new(fs, bold()), p.text).size().x;
                                    let fs = if tw > w - 10.0 { (fs * (w - 10.0) / tw).max(7.0) } else { fs };
                                    if button(ui, label, w, d.btn_h, fs, p.text, fill, p.line, en(cmd), d.radius) {
                                        net.send(cmd);
                                    }
                                }
                            });
                        };
                        keys(ui, &self.net, &[("INPUT", "input"), ("BAND −", "band_down"), ("BAND +", "band_up"), ("ANT", "antenna"),
                            (if compact { "POWER" } else if net::half_full(&model) { "POWER HALF/FULL" } else { "POWER L/M/H" }, "power")], p.panel2);

                        ui.horizontal(|ui| {
                            let w = row_w(ui, 2, g);
                            if button(ui, wake_label, w, d.btn_h, fs, p.text, p.on_bg, p.on_line, en("power_on"), d.radius) {
                                self.net.send(wake_cmd);
                            }
                            if button(ui, "SWITCH OFF", w, d.btn_h, fs, p.text, p.danger_bg, p.danger_line, en("switch_off"), d.radius) {
                                self.confirm_off = true;
                            }
                        });
                    });
                    }
                    }
                    body_h = ui.min_rect().height();
                });
            });

        // Fit the window's height to the content (the width stays the user's). Grows when a
        // section is opened or a banner appears, shrinks back afterwards; never beyond the screen.
        // COMPACT and SMALL grow for the drive limit pop-up, so it sits below the readouts (which are
        // the keys there); FULL SIZE is tall enough to have it over the key panel.
        let under = if compact { body_h + 2.0 * d.gap } else { d.gap };
        let aid = if self.drive.open { used_h + under + self.drive_h + d.gap } else { 0.0 };
        let want = (used_h + body_h + 2.0 * d.gap).max(self.menu_bottom).max(aid).ceil();
        let (cur, maxed, monitor) = ctx.input(|i| {
            let v = i.viewport();
            (i.screen_rect(), v.maximized.unwrap_or(false) || v.fullscreen.unwrap_or(false), v.monitor_size)
        });
        let want = monitor.map_or(want, |m| want.min(m.y - 60.0));
        // While the user drags an edge, leave the height alone: setting it then fights the drag,
        // and on the Mac the window shows stretched or squashed pictures until it settles. The
        // height is fitted once the size has stopped changing for a moment.
        let size = cur.size();
        if (size - self.last_size).length() > 0.5 {
            let ours = self.asked_size.is_some_and(|a| (a - size).length() < 1.5);
            if !ours && self.last_size != Vec2::ZERO && new_w.is_none() {
                self.user_resized = Some(Instant::now());
            }
            self.last_size = size;
        }
        // Mac: holding the mouse still mid-drag is still a drag.
        #[cfg(target_os = "macos")]
        if macwin::live_resize(_frame) {
            self.user_resized = Some(Instant::now());
        }
        let dragging = self.user_resized.is_some_and(|t| t.elapsed() < Duration::from_millis(400));
        if dragging {
            ctx.request_repaint_after(Duration::from_millis(100));
        }
        if !maxed && body_h > 0.0 && (new_w.is_some() || (!dragging && (cur.height() - want).abs() > 1.0)) {
            let to = Vec2::new(new_w.unwrap_or(cur.width()), want);
            ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(to));
            self.asked_size = Some(to);
        }

        if self.drive.open {
            self.drive_aid(ctx, &p, d, &reading, port_open);
        }

        if self.confirm_off {
            let m = egui::Modal::new(egui::Id::new("confirm_off")).show(ctx, |ui| {
                ui.label(RichText::new("Switch the amplifier OFF?").size(d.font + 1.0).family(bold()));
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    if ui.button(RichText::new("SWITCH OFF").size(d.font).color(p.red_ink).family(bold())).clicked() {
                        self.net.send("switch_off");
                        self.confirm_off = false;
                    }
                    if ui.button(RichText::new("Cancel").size(d.font)).clicked() {
                        self.confirm_off = false;
                    }
                });
            });
            if m.should_close() {
                self.confirm_off = false;
            }
        }

        // Testing aid: --screenshot=file.png
        if let Some((file, t0, asked)) = &mut self.shot {
            if !*asked && t0.elapsed() > Duration::from_secs(4) {
                ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
                *asked = true;
            }
            let img = ctx.input(|i| {
                i.raw.events.iter().find_map(|e| match e {
                    egui::Event::Screenshot { image, .. } => Some(image.clone()),
                    _ => None,
                })
            });
            if let Some(img) = img {
                let [w, h] = img.size;
                let bytes: Vec<u8> = img.pixels.iter().flat_map(|c| c.to_array()).collect();
                if let Some(buf) = image::RgbaImage::from_raw(w as u32, h as u32, bytes) {
                    let _ = buf.save(&*file);
                }
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            ctx.request_repaint_after(Duration::from_millis(200));
        }

        // repaint at least every second (footer, flash timeout)
        ctx.request_repaint_after(Duration::from_secs(1));
    }
}

#[derive(Default, Clone)]
struct Args {
    server: Option<String>,
    /// --local, with the port if one was given.
    local: Option<Option<String>>,
    follow: bool,
    theme: Option<String>,
    view: Option<View>,
    /// --scale=80 or --scale=0.8: app size.
    scale: Option<f32>,
    screenshot: Option<String>,
    /// --finetune: open the FINE-TUNE window at once.
    finetune: bool,
    /// --software-graphics (Windows): draw with the processor, not the graphics card.
    #[cfg_attr(not(windows), allow(dead_code))]
    software: bool,
    /// --plain-opengl (Windows): egui's own OpenGL drawing instead of wgpu.
    #[cfg_attr(not(windows), allow(dead_code))]
    plain_opengl: bool,
}

fn main() -> eframe::Result {
    let mut a = Args { follow: true, ..Default::default() };
    let mut args = std::env::args().skip(1);
    while let Some(x) = args.next() {
        if let Some(v) = x.strip_prefix("--server=") {
            a.server = Some(v.to_string());
        } else if x == "--server" {
            a.server = args.next();
        } else if let Some(v) = x.strip_prefix("--local=") {
            a.local = Some(Some(v.to_string()));
        } else if x == "--local" {
            a.local = Some(None);
        } else if x == "--no-follow" {
            a.follow = false;
        } else if let Some(v) = x.strip_prefix("--theme=") {
            a.theme = Some(v.to_string());
        } else if x == "--compact" {
            a.view = Some(View::Compact);
        } else if x == "--full" {
            a.view = Some(View::Full);
        } else if x == "--small" {
            a.view = Some(View::Small);
        } else if let Some(v) = x.strip_prefix("--scale=") {
            a.scale = v.trim_end_matches('%').parse::<f32>().ok().map(|z| if z > 5.0 { z / 100.0 } else { z });
        } else if x == "--software-graphics" {
            a.software = true;
        } else if x == "--plain-opengl" {
            a.plain_opengl = true;
        } else if x == "--finetune" {
            a.finetune = true;
        } else if let Some(v) = x.strip_prefix("--screenshot=") {
            a.screenshot = Some(v.to_string());
        }
    }
    spe_core::logging::set_logger(net::local::log_line);
    pace::yield_to_radio_programs();
    let icon = eframe::icon_data::from_png_bytes(include_bytes!("../../public/icon-192.png")).ok();
    let mut vp = egui::ViewportBuilder::default()
        .with_title("SPE Expert Dashboard")
        .with_app_id("spe-dash")
        .with_inner_size([440.0, 560.0])
        .with_min_inner_size(MIN_SIZE);
    if let Some(i) = icon {
        vp = vp.with_icon(Arc::new(i));
    }
    run(a, vp)
}

fn start(a: Args, opts: eframe::NativeOptions) -> eframe::Result {
    eframe::run_native("SPE Dash", opts, Box::new(move |cc| Ok(Box::new(App::new(cc, a)))))
}

#[cfg(not(windows))]
fn run(a: Args, viewport: egui::ViewportBuilder) -> eframe::Result {
    #[allow(unused_mut)] // changed on Linux only
    let mut opts = eframe::NativeOptions { viewport, renderer: eframe::Renderer::Wgpu, ..Default::default() };
    #[cfg(target_os = "linux")]
    if wsl::use_x11() {
        opts.event_loop_builder = Some(Box::new(|b| {
            winit::platform::x11::EventLoopBuilderExtX11::with_x11(b);
        }));
    }
    start(a, opts)
}

/// Windows offers several drivers for the same graphics card: use one that shows text.
#[cfg(windows)]
fn run(a: Args, viewport: egui::ViewportBuilder) -> eframe::Result {
    let wgpu_opts = |want, software| {
        let mut opts = eframe::NativeOptions { viewport: viewport.clone(), renderer: eframe::Renderer::Wgpu, ..Default::default() };
        if let eframe::egui_wgpu::WgpuSetup::CreateNew(new) = &mut opts.wgpu_options.wgpu_setup {
            new.native_adapter_selector =
                Some(Arc::new(move |all, surface| textcheck::pick_adapter(all, surface, Option::as_ref(&want), software)));
        }
        opts
    };
    let choice = match (a.plain_opengl, a.software) {
        (true, _) => textcheck::Choice::PlainOpenGl,
        (_, true) => textcheck::Choice::Wgpu(None),
        _ => textcheck::choose(),
    };
    match choice {
        textcheck::Choice::Wgpu(want) => start(a.clone(), wgpu_opts(want, a.software)),
        textcheck::Choice::PlainOpenGl => {
            let opts = eframe::NativeOptions { viewport: viewport.clone(), renderer: eframe::Renderer::Glow, ..Default::default() };
            start(a.clone(), opts).or_else(|e| {
                spe_core::log!("graphics: plain OpenGL didn't start ({e}), drawing with the processor");
                start(a, wgpu_opts(None, true))
            })
        }
    }
}

/// The banner line and the hover details for a kept alarm event (see the server's AlarmEvent).
fn alarm_texts(ev: &Value) -> (String, String) {
    let at = ev["at"].as_i64().and_then(chrono::DateTime::from_timestamp_millis).map(|t| t.with_timezone(&chrono::Local));
    let time = at.map(|t| t.format("%H:%M:%S").to_string()).unwrap_or_default();
    let list = |k: &str| ev[k].as_array().map(|a| a.iter().map(vstr).collect::<Vec<_>>()).unwrap_or_default();
    let warnings = list("warnings");
    let alarm = ev["kind"] == "alarm";
    // The screen message (e.g. CAT ERROR) is the headline of a trip.
    let msg = vstr(&ev["message"]);
    let mut line = if alarm {
        format!("ALARM at {time}: {}", vstr(&ev["text"]))
    } else {
        format!("LEFT OPERATE at {time}: {}", if msg.is_empty() { "no alarm reported" } else { &msg })
    };
    if !warnings.is_empty() {
        line += &format!(" · {}", warnings.join(", "));
    }
    if alarm && !msg.is_empty() {
        line += &format!(" · screen: {msg}");
    }
    // Short lines only: the whole screen read-out is in the server log.
    let details = format!(
        "{} at {}\nAmp message: {}\nWarnings: {}",
        if alarm { format!("Alarm: {}", vstr(&ev["text"])) } else { "Left OPERATE".into() },
        at.map(|t| t.format("%Y-%m-%d %H:%M:%S").to_string()).unwrap_or_default(),
        if msg.is_empty() { "none".into() } else { msg.clone() },
        if warnings.is_empty() { "none".into() } else { warnings.join(", ") }
    );
    (line, details)
}
