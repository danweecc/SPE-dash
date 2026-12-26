//! The "Amp settings" window: read the amp's SET and CAT settings through its menus (spe-core's
//! menu engine), edit them here, apply only the differences, and save / restore backups. Works the
//! same with a server and in local mode (Net::settings picks the route).

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use eframe::egui::{self, Color32, RichText};
use serde_json::{json, Value};
use indexmap::IndexMap;
use spe_core::menu::cat::{civ_choices, model_choices, normalize, CatInput};
use spe_core::menu::engine::{canon, Backup};
use spe_core::menu::planner::{phase, stop_key, CONFIG, MODES};
use spe_core::menu::library::{Tested, CLEARED_URL};
use spe_core::menu::Library;

use crate::net::Net;
use crate::sound::Cue;

type Key = (String, String, String); // (scope, page, stop)

#[derive(Default)]
pub struct AmpSettings {
    pub open: bool,
    /// Window position and size [x, y, w, h], kept in the app's settings.
    pub win: Option<[f32; 4]>,
    /// Checked to be fully on screen since it opened.
    fitted: bool,
    /// `win` as it was when the window opened. The viewport is built from this, not from `win`:
    /// egui resizes and moves the window whenever the builder changes, so building it from the
    /// live size fought the user's own resize and made the window tremble.
    open_at: Option<[f32; 4]>,
    /// Read the amp as soon as the window can (set each time the window is opened).
    want_read: bool,
    backup: Option<Backup>,
    lib: Option<Library>,
    edits: BTreeMap<Key, String>,
    scope: String,
    note: Option<(String, bool)>,
    /// A write that stopped part way: the amp may not match what is shown until it is read again.
    stale: Option<String>,
    pending: Option<Value>,
    files: Vec<PathBuf>,
    pick: usize,
    confirm_restore: bool,
    allow_unlock: bool,
    /// Edited CAT settings per input (None: unchanged from the read).
    cat_edit: Option<IndexMap<String, CatInput>>,
    confirm_cat: bool,
    /// SAVE BACKUP read the missing bank first: save once that read is in.
    save_after: bool,
    /// The bank (or 2K input) the amp reported last time we followed a change, so a failed
    /// follow-up read is not retried in a loop.
    followed: Option<String>,
    /// CAT ERROR on the amp stopped this read: send it again once the error has cleared.
    cat_wait: Option<Value>,
    /// The amp's firmware isn't built in and its menus are a guess: how it compares so far.
    guess: Option<Guess>,
    /// The compatibility test's report, ready to save.
    report: Option<Value>,
    /// Since when the amp has reported no CAT error (None: it still shows one).
    cat_clear_at: Option<std::time::Instant>,
}

/// A release that isn't built in, read with the menus of another one.
#[derive(Clone)]
struct Guess {
    model: String,
    firmware: String,
    menus: String,
    /// It went through the compatibility test before, and some parts differed.
    tested: bool,
    /// Parts that differ, with why, and entries we don't know, per page.
    locked: IndexMap<String, String>,
    new: IndexMap<String, Vec<String>>,
    /// Looking on GitHub's list of cleared releases: None while that runs, then whether it's there.
    listed: Arc<Mutex<Option<bool>>>,
}

impl Guess {
    /// From a reply. None: the menus are known to be right (or the server is older than the test).
    fn from(v: &Value) -> Option<Guess> {
        let t = |k: &str| v[k].as_str().map(String::from);
        Some(Guess {
            menus: t("nearest")?,
            tested: v["tested"].as_bool()?,
            model: t("model")?,
            firmware: t("firmware")?,
            locked: serde_json::from_value(v["locked"].clone()).unwrap_or_default(),
            new: serde_json::from_value(v["new"].clone()).unwrap_or_default(),
            listed: Default::default(),
        })
    }

    fn same(&self, o: &Guess) -> bool {
        (&self.model, &self.firmware, &self.menus) == (&o.model, &o.firmware, &o.menus)
    }

    /// Fetch the list. Nothing about the amp is sent. No internet: not listed.
    fn look_up(&self, ctx: &egui::Context) {
        let (g, ctx) = (self.clone(), ctx.clone());
        std::thread::spawn(move || {
            let list: Vec<Tested> = ureq::get(CLEARED_URL)
                .timeout(std::time::Duration::from_secs(6))
                .call()
                .ok()
                .and_then(|r| r.into_json().ok())
                .unwrap_or_default();
            let hit = list.iter().any(|t| t.safe && t.model == g.model && t.firmware == g.firmware && t.menus == g.menus);
            *g.listed.lock().unwrap() = Some(hit);
            ctx.request_repaint();
        });
    }
}

fn reports_dir() -> Option<PathBuf> {
    eframe::storage_dir("spe-dash").map(|d| d.join("firmware-reports"))
}

fn backups_dir() -> Option<PathBuf> {
    eframe::storage_dir("spe-dash").map(|d| d.join("amp-backups"))
}

fn page_title(scope: &str, page: &str, two: bool) -> String {
    let p = if page == "MAIN" { "SETUP OPTIONS (main menu)".to_string() } else { page.to_string() };
    if two { p.replace("INPUT 1", &format!("INPUT {scope}")) } else { p.replace("BANK \"A\"", &format!("BANK \"{scope}\"")) }
}

impl AmpSettings {
    fn shared_page(&self, page: &str) -> bool {
        let two = self.lib.as_ref().map(|l| l.model == "2K-FA").unwrap_or(false);
        phase(page) == 1 || (two && phase(page) != 4)
    }

    fn value(&self, scope: &str, page: &str, key: &str) -> Option<String> {
        if let Some(v) = self.edits.get(&(scope.into(), page.into(), key.into())) {
            return Some(v.clone());
        }
        self.backup.as_ref()?.scopes.get(scope)?.get(page)?.as_ref()?.get(key).cloned()
    }

    /// The values a stop can take (from the firmware's library; grids: ports and local bypass).
    fn options(&self, scope: &str, page: &str, key: &str) -> Vec<String> {
        let Some(lib) = &self.lib else { return vec![] };
        if page == CONFIG {
            return vec!["off".into(), "on".into()];
        }
        if phase(page) == 4 {
            let two = lib.model == "2K-FA";
            let wide = two || MODES.iter().any(|m| self.value(scope, CONFIG, m).as_deref() == Some("on"));
            let tun = lib.pages.keys().find(|p| phase(p) == 2).cloned().unwrap_or_default();
            let mut out = vec!["NO".to_string()];
            for port in 1..=(if wide { 6 } else { 4 }) {
                out.push(port.to_string());
                if self.value(scope, &tun, &format!("SET ANTENNA {port} AS TUNABLE TYPE")).as_deref() == Some("No") {
                    out.push(format!("{port}b"));
                }
            }
            return out;
        }
        let stops = if page == "MAIN" { &lib.main.stops } else { match lib.pages.get(page) { Some(p) => &p.stops, None => return vec![] } };
        let mut out: Vec<String> = Vec::new();
        for st in stops {
            if st.kind == "cycle" && stop_key(&st.help, &st.label) == key {
                for v in st.values.clone().unwrap_or_default() {
                    let c = canon(&v);
                    if !out.contains(&c) {
                        out.push(c);
                    }
                }
            }
        }
        if out.is_empty() && phase(page) == 2 {
            out = vec!["Yes".into(), "No".into()];
        }
        out
    }

    /// CAT for both inputs: drop-downs for interface, model, baud rate (and CI-V address or mode
    /// where the interface has one), applied on their own with a confirmation, because a wrong CAT
    /// setting can cut off the radio or software on that input.
    fn cat_ui(&mut self, ui: &mut egui::Ui, net: &Net, idle: bool) {
        let (Some(b), Some(lib)) = (self.backup.clone(), self.lib.clone()) else { return };
        let prof = &lib.cat;
        ui.label(RichText::new("CAT").strong());
        let mut cur = self.cat_edit.clone().unwrap_or_else(|| b.cat.inputs.clone());
        let pick = |ui: &mut egui::Ui, id: String, val: &mut String, opts: &[String]| {
            // As wide as this list's longest choice, so the two inputs line up column by column.
            let font = egui::TextStyle::Body.resolve(ui.style());
            let w = opts.iter().chain([&*val]).map(|o| ui.fonts_mut(|f| f.layout_no_wrap(o.clone(), font.clone(), Color32::WHITE).size().x)).fold(0.0f32, f32::max)
                + ui.spacing().icon_width
                + ui.spacing().button_padding.x * 2.0
                + 4.0;
            egui::ComboBox::from_id_salt(id).width(w).selected_text(val.as_str()).show_ui(ui, |ui| {
                for o in opts {
                    ui.selectable_value(val, o.clone(), o);
                }
            });
        };
        egui::Grid::new("cat-grid").num_columns(2).show(ui, |ui| {
        for (side, x) in cur.iter_mut() {
            let active = if *side == b.cat.active_input { " (selected)" } else { "" };
            ui.label(format!("INPUT {side}{active}"));
            ui.horizontal(|ui| {
                ui.add_enabled_ui(idle, |ui| {
                    fn txt(x: &CatInput, k: &str) -> Option<String> {
                        x.get(k).map(|v| v.as_str().map(String::from).unwrap_or(v.to_string()))
                    }
                    let mut radio = txt(x, "interface").unwrap_or_default();
                    pick(ui, format!("cat-if-{side}"), &mut radio, &prof.interfaces);
                    x.insert("interface".into(), Value::String(radio.clone()));
                    let models = model_choices(prof, &radio);
                    if !models.is_empty() {
                        let mut m = txt(x, "model").unwrap_or_default();
                        pick(ui, format!("cat-model-{side}"), &mut m, &models);
                        x.insert("model".into(), Value::String(m));
                    }
                    let n = normalize(prof, x);
                    *x = n;
                    if x.contains_key("baud") {
                        let rates: Vec<String> = prof.rates.iter().map(|r| r.to_string()).collect();
                        let mut r = txt(x, "baud").unwrap_or_default();
                        pick(ui, format!("cat-baud-{side}"), &mut r, &rates);
                        x.insert("baud".into(), Value::from(r.parse::<u64>().unwrap_or(9600)));
                    }
                    if x.contains_key("civ") {
                        let mut c = x["civ"].as_str().unwrap_or("DISABLED").to_string();
                        ui.label("CI-V");
                        pick(ui, format!("cat-civ-{side}"), &mut c, &civ_choices(prof));
                        x.insert("civ".into(), Value::String(c));
                    }
                    if let Some(opt) = prof.option.clone().filter(|o| x.contains_key(o)) {
                        let mut c = x[&opt].as_str().unwrap_or("").to_string();
                        ui.label(opt.to_uppercase());
                        pick(ui, format!("cat-opt-{side}"), &mut c, &prof.choices);
                        x.insert(opt, Value::String(c));
                    }
                });
                if b.cat.inputs.get(side) != Some(x) {
                    ui.colored_label(Color32::from_rgb(230, 160, 40), "changed");
                }
            });
            ui.end_row();
        }
        });
        let dirty = cur != b.cat.inputs;
        self.cat_edit = dirty.then_some(cur.clone());
        if dirty {
            ui.horizontal(|ui| {
                ui.checkbox(&mut self.confirm_cat, "confirm (a wrong CAT setting cuts off that input's radio)");
                if ui.add_enabled(idle && self.confirm_cat && self.stale.is_none(), egui::Button::new("APPLY CAT")).clicked() {
                    let mut c = b.cat.clone();
                    c.inputs = cur;
                    let req = json!({ "action": "applyCat", "hardware": b.hardware, "cat": c, "allowUnlock": self.allow_unlock });
                    self.start(net, ui.ctx(), req);
                }
                if ui.add_enabled(idle, egui::Button::new("UNDO")).clicked() {
                    self.cat_edit = None;
                    self.confirm_cat = false;
                }
            });
        }
    }

    /// A release that isn't built in: offer the compatibility test, say what is locked, and offer
    /// the report after a test.
    fn compat_ui(&mut self, ui: &mut egui::Ui, net: &Net, idle: bool) {
        if self.guess.is_none() && self.report.is_none() {
            return;
        }
        let ctx = ui.ctx().clone();
        egui::Frame::new()
            .stroke(egui::Stroke::new(1.0_f32, Color32::from_rgb(230, 160, 40)))
            .corner_radius(6.0)
            .inner_margin(egui::Margin::symmetric(10, 8))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                if let Some(g) = self.guess.clone() {
                    if g.tested {
                        ui.label(RichText::new(format!("Firmware {} differs from {} in places.", g.firmware, g.menus)).strong());
                    } else {
                        ui.label(RichText::new(format!("Firmware {} is new to SPE Dash.", g.firmware)).strong());
                        ui.label(format!("It is read with the menus of {}. The test compares every menu page and changes no settings.", g.menus));
                    }
                    for (p, why) in &g.locked {
                        ui.label(format!("Locked: {p} ({why})"));
                    }
                    for (p, l) in &g.new {
                        ui.label(format!("New, not shown: {} ({p})", l.join(", ")));
                    }
                    let text = if g.tested { "TEST AGAIN" } else { "TEST COMPATIBILITY" };
                    if ui.add_enabled(idle, egui::Button::new(text)).clicked() {
                        self.report = None;
                        self.start(net, &ctx, json!({ "action": "compat" }));
                    }
                }
                if self.report.is_some() {
                    ui.label("Please send us the report, so the next version knows this firmware. It holds the amp's menu screens, and no IP address.");
                    ui.horizontal(|ui| {
                        if ui.button("SAVE REPORT").clicked() {
                            self.save_report();
                        }
                        ui.hyperlink_to("Send it on GitHub", "https://github.com/danweecc/SPE-dash/issues/new?title=Firmware%20compatibility%20report");
                        if ui.button("CLOSE").clicked() {
                            self.report = None;
                        }
                    });
                }
            });
    }

    fn save_report(&mut self) {
        let (Some(r), Some(dir)) = (&self.report, reports_dir()) else { return };
        // .txt: GitHub and the forum accept it as an attachment.
        let part = |k: &str| r[k].as_str().unwrap_or("").replace(['/', ' '], "-");
        let file = dir.join(format!("SPE-{}-{}-report.txt", part("model"), part("firmware")));
        let done = std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(&file, serde_json::to_vec_pretty(r).unwrap()));
        self.note = Some(match done {
            Ok(()) => (format!("Saved {}", file.display()), true),
            Err(e) => (format!("Report not saved: {e}"), false),
        });
    }

    fn start(&mut self, net: &Net, ctx: &egui::Context, req: Value) {
        self.note = None;
        self.pending = Some(req.clone());
        net.settings(req, ctx);
    }

    fn refresh_files(&mut self) {
        self.files = backups_dir()
            .and_then(|d| std::fs::read_dir(d).ok())
            .map(|r| r.filter_map(|e| e.ok().map(|e| e.path())).filter(|p| p.extension().is_some_and(|x| x == "json")).collect())
            .unwrap_or_default();
        self.files.sort();
        self.files.reverse();
        self.pick = self.pick.min(self.files.len().saturating_sub(1));
    }

    fn save_backup(&mut self) {
        let Some(b) = &self.backup else { return };
        let Some(dir) = backups_dir() else { return };
        let name = format!("{}-{}-{}.json", b.model, b.firmware, chrono::Local::now().format("%Y%m%d-%H%M%S"));
        let r = std::fs::create_dir_all(&dir).and_then(|_| std::fs::write(dir.join(&name), serde_json::to_vec_pretty(b).unwrap()));
        self.note = Some(match r {
            Ok(()) => (format!("Saved {name}"), true),
            Err(e) => (format!("Backup not saved: {e}"), false),
        });
        self.refresh_files();
    }

    /// Take a finished job's reply.
    fn on_reply(&mut self, action: &str, v: Value) {
        let req = self.pending.take();
        // A failed read of a guessed release says so too, so the test can still be offered.
        if action == "readAll" && (v["ok"] == true || v["nearest"].is_string()) {
            let new = Guess::from(&v);
            // Keep the answer from GitHub for the same release.
            self.guess = match (new, self.guess.take()) {
                (Some(n), Some(o)) if n.same(&o) => Some(Guess { listed: o.listed, ..n }),
                (n, _) => n,
            };
        }
        if v["ok"] != true {
            self.save_after = false;
            let err = v["error"].as_str().unwrap_or("failed").to_string();
            let refused = v["kind"] == "conflict" || v["kind"] == "refused"; // stopped before any key was pressed
            if v["kind"] == "caterror" {
                self.cat_clear_at = None;
                if action == "compat" {
                    self.note = Some((err, false));
                    return;
                }
                if matches!(action, "readAll" | "read" | "identify") {
                    // The message says it all; the read is sent again once the error clears.
                    self.cat_wait = req;
                    self.note = Some((err, false));
                    return;
                }
            }
            self.note = Some(match (action, refused) {
                (_, true) => (format!("Refused, nothing was sent to the amp: {err}"), false),
                ("compat", _) => (format!("The test did not finish ({err}). No setting was changed."), false),
                ("clearFirmware", _) => (err, false),
                ("readAll" | "read" | "identify", _) => (format!("The read did not finish ({err}). Nothing on the amp was changed."), false),
                _ => {
                    self.stale = Some(format!(
                        "The write did not finish ({err}). The amp's settings may now differ from what is shown here. \
                         Press READ SETTINGS to see what the amp really has, then apply again or restore your backup."
                    ));
                    (err, false)
                }
            });
            return;
        }
        if action == "readAll" {
            self.stale = None;
            self.cat_wait = None;
        }
        match action {
            "readAll" => match serde_json::from_value::<Backup>(v.clone()) {
                Ok(mut b) => {
                    self.lib = Library::find(&b.model, &b.firmware).map(|l| l.with_hardware(b.hardware.as_ref()));
                    let with_cat = req.as_ref().is_none_or(|r| r["cat"] != false);
                    // A read of some scopes only: keep the other scope (and CAT) from the earlier read.
                    if let Some(old) = self.backup.take().filter(|o| o.model == b.model && o.firmware == b.firmware && o.hardware == b.hardware) {
                        let read: Vec<String> = b.scopes.keys().cloned().collect();
                        for (sc, pages) in old.scopes {
                            if !read.contains(&sc) {
                                b.scopes.insert(sc, pages);
                            }
                        }
                        b.scopes.sort_keys();
                        if !with_cat {
                            b.cat = old.cat;
                        }
                        self.edits.retain(|(sc, _, _), _| !read.contains(sc));
                    } else {
                        self.edits.clear();
                        self.cat_edit = None;
                    }
                    if with_cat {
                        self.cat_edit = None;
                    }
                    if !b.scopes.contains_key(&self.scope) || req.as_ref().is_some_and(|r| r["only"] == "active") {
                        self.scope = b.active.clone();
                    }
                    self.followed = Some(b.active.clone());
                    self.backup = Some(b);
                    self.note = Some(("Settings read. Change values below, then APPLY.".into(), true));
                    if std::mem::take(&mut self.save_after) {
                        if self.missing_scope().is_none() {
                            self.save_backup();
                        } else {
                            self.note = Some(("Backup not saved: the other bank could not be read.".into(), false));
                        }
                    }
                }
                Err(e) => self.note = Some((format!("unexpected reply: {e}"), false)),
            },
            "apply" => {
                // The engine checked every changed page on the LCD before saving it.
                let edits = std::mem::take(&mut self.edits);
                let n = edits.len();
                let shared: Vec<bool> = edits.keys().map(|(_, p, _)| self.shared_page(p)).collect();
                if let Some(b) = &mut self.backup {
                    for (((scope, page, key), val), shared) in edits.into_iter().zip(shared) {
                        let scopes: Vec<String> = if shared { b.scopes.keys().cloned().collect() } else { vec![scope] };
                        for s in scopes {
                            if let Some(Some(vals)) = b.scopes.get_mut(&s).and_then(|p| p.get_mut(&page).map(|x| x.as_mut())) {
                                vals.insert(key.clone(), val.clone());
                            }
                        }
                    }
                }
                self.note = Some((format!("Applied {n} change{}.", if n == 1 { "" } else { "s" }), true));
            }
            "compat" => {
                self.report = Some(v["report"].clone());
                let fw = v["firmware"].as_str().unwrap_or("").to_string();
                if v["result"] == "safe" {
                    self.guess = None;
                    self.note = Some((format!("Every menu page matches. Firmware {fw} is now marked as safe on this setup."), true));
                } else {
                    if let Some(g) = &mut self.guess {
                        g.tested = true;
                        let pages = v["pages"].as_array().cloned().unwrap_or_default();
                        let list = |p: &Value, k: &str| p[k].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect::<Vec<_>>();
                        let of = |k: &'static str| pages.iter().map(move |p| (p["page"].as_str().unwrap_or("").to_string(), list(p, k))).filter(|(_, l)| !l.is_empty());
                        g.locked = of("changed").map(|(p, l)| (p, l.join("; "))).collect();
                        g.new = of("new").collect();
                    }
                    self.note = Some((format!("Firmware {fw} differs in places. The parts that match can be used."), true));
                }
            }
            "clearFirmware" => {
                self.guess = None;
                self.note = Some(("This firmware is on the list of cleared versions. Everything can be used.".into(), true));
            }
            "applyCat" => {
                if let (Some(b), Some(c)) = (self.backup.as_mut(), self.cat_edit.take()) {
                    b.cat.inputs = c;
                }
                self.confirm_cat = false;
                self.note = Some(("CAT settings applied and checked on the amp.".into(), true));
            }
            "restoreAll" => {
                if let Some(b) = req.and_then(|r| serde_json::from_value::<Backup>(r["backup"].clone()).ok()) {
                    self.backup = Some(b);
                    self.edits.clear();
                    self.cat_edit = None;
                }
                self.note = Some(("Backup restored and checked on the amp.".into(), true));
            }
            _ => {}
        }
    }

    /// Both scopes: banks A/B, or the 2K's inputs 1/2.
    fn all_scopes(b: &Backup) -> [&'static str; 2] {
        if b.model == "2K-FA" { ["1", "2"] } else { ["A", "B"] }
    }

    /// A scope (bank or input) not read yet.
    fn missing_scope(&self) -> Option<String> {
        let b = self.backup.as_ref()?;
        Self::all_scopes(b).into_iter().find(|s| !b.scopes.contains_key(*s)).map(String::from)
    }

    /// Read one more scope. Reading a bank other than the active one switches to it and back.
    fn read_scope(&mut self, net: &Net, ctx: &egui::Context, scope: &str) {
        let unlock = self.allow_unlock;
        self.start(net, ctx, json!({ "action": "readAll", "only": scope, "cat": false, "allowUnlock": unlock }));
    }

    fn scope_name(&self, s: &str) -> String {
        if self.backup.as_ref().is_some_and(|b| b.model == "2K-FA") { format!("input {s}") } else { format!("bank {s}") }
    }

    /// Open the window; it reads the amp's settings straight away.
    pub fn open_window(&mut self) {
        if !self.open {
            self.open = true;
            self.want_read = true;
            self.fitted = false;
            self.open_at = self.win;
        }
    }

    pub fn show(&mut self, ctx: &egui::Context, net: &Net) {
        if !self.open {
            return;
        }
        let (busy, progress, reply) = {
            let mut sh = net.shared.lock().unwrap();
            (sh.settings_busy.clone(), sh.settings_progress.clone(), sh.settings_reply.take())
        };
        if let Some((action, v)) = reply {
            // A refusal or failure gets the warning tone; a finished change or restore the "done" chime.
            match (v["ok"] == true, action.as_str()) {
                (false, _) => net.cue(Cue::Warn),
                (true, "apply" | "restoreAll") => net.cue(Cue::TuneDone),
                _ => {}
            }
            self.on_reply(&action, v);
        }
        // Each time the window opens, read the amp first. If a job is still running (the window was
        // closed and opened again while it ran), wait for it and read afterwards.
        if self.want_read && busy.is_none() {
            self.want_read = false;
            let unlock = self.allow_unlock;
            self.start(net, ctx, json!({ "action": "readAll", "only": "active", "allowUnlock": unlock }));
            return self.show(ctx, net);
        }
        // A release we aren't sure about: see whether it was cleared since this version came out.
        if let Some(g) = self.guess.clone().filter(|g| !g.tested) {
            let mut listed = g.listed.lock().unwrap();
            match *listed {
                None if Arc::strong_count(&g.listed) == 2 => g.look_up(ctx), // no look-up running
                Some(true) if busy.is_none() => {
                    *listed = Some(false); // ask once
                    drop(listed);
                    self.start(net, ctx, json!({ "action": "clearFirmware", "model": g.model, "firmware": g.firmware, "menus": g.menus }));
                    return self.show(ctx, net);
                }
                _ => {}
            }
        }
        // CAT ERROR stopped a read: read again once the amp has shown its normal screen for 3 s.
        let cat_error = net.shared.lock().unwrap().msg.as_ref().is_some_and(|m| m["catError"] == true);
        if cat_error {
            self.cat_clear_at = None;
        } else if self.cat_clear_at.is_none() {
            self.cat_clear_at = Some(std::time::Instant::now());
        }
        if self.cat_wait.is_some() {
            ctx.request_repaint_after(std::time::Duration::from_millis(500));
            if busy.is_none() && self.cat_clear_at.is_some_and(|t| t.elapsed() >= std::time::Duration::from_secs(3)) {
                let req = self.cat_wait.take().unwrap();
                self.start(net, ctx, req);
                self.note = Some(("CAT error cleared: reading settings.".into(), true));
                return self.show(ctx, net);
            }
        }
        // The bank (2K: input) changed, from this window or on the amp: read the newly active one.
        // That saves nothing on the amp, since the switch already happened.
        if busy.is_none() && self.stale.is_none() {
            if let Some(b) = &self.backup {
                let now = net.shared.lock().unwrap().msg.as_ref().and_then(|m| {
                    let st = &m["status"];
                    if b.model == "2K-FA" { st["input"].as_u64().map(|i| i.to_string()) } else { st["bank"].as_str().map(String::from) }
                });
                if let Some(now) = now.filter(|n| *n != b.active && self.followed.as_deref() != Some(n.as_str())) {
                    self.followed = Some(now.clone());
                    // Already read (e.g. B, then back to A): just show it as the active one.
                    if b.scopes.contains_key(&now) {
                        if let Some(b) = &mut self.backup {
                            b.active = now.clone();
                        }
                        self.scope = now;
                        return self.show(ctx, net);
                    }
                    self.note = Some((format!("The amp is now on {} {now}: reading it.", if b.model == "2K-FA" { "input" } else { "bank" }), true));
                    let unlock = self.allow_unlock;
                    self.start(net, ctx, json!({ "action": "readAll", "only": "active", "cat": false, "allowUnlock": unlock }));
                    return self.show(ctx, net);
                }
            }
        }
        let id = egui::ViewportId::from_hash_of("spe-amp-settings");
        let mut vb = egui::ViewportBuilder::default().with_title("SPE Dash: amp settings").with_inner_size([544.0, 720.0]);
        if let Some([x, y, w, h]) = self.open_at {
            vb = vb.with_position([x, y]).with_inner_size([w.max(300.0), h.max(200.0)]);
        }
        ctx.show_viewport_immediate(id, vb, |ctx, _| {
            if !self.fitted {
                self.fitted = crate::onscreen::fit(ctx);
            }
            // Remember where the window is, so it opens there next time.
            let (outer, inner) = ctx.input(|i| (i.viewport().outer_rect, i.viewport().inner_rect));
            if let (Some(o), Some(r)) = (outer, inner) {
                self.win = Some([o.min.x, o.min.y, r.width(), r.height()]);
            }
            if ctx.input(|i| i.viewport().close_requested()) {
                self.open = false;
            }
            egui::CentralPanel::default().show(ctx, |ui| self.ui(ui, net, busy.as_deref(), progress.clone()));
        });
    }

    fn ui(&mut self, ui: &mut egui::Ui, net: &Net, busy: Option<&str>, progress: Option<(String, usize, usize)>) {
        let ctx = ui.ctx().clone();
        let idle = busy.is_none();
        ui.horizontal(|ui| {
            if ui.add_enabled(idle, egui::Button::new("READ SETTINGS")).clicked() {
                let unlock = self.allow_unlock;
                self.start(net, &ctx, json!({ "action": "readAll", "only": "active", "allowUnlock": unlock }));
            }
            let missing = self.missing_scope();
            let save = egui::Button::new("SAVE BACKUP");
            // A backup without every page can't be restored.
            let partly = self.guess.as_ref().is_some_and(|g| !g.locked.is_empty());
            let tip = match &missing {
                _ if partly => "Not possible while parts of the menus are locked.".into(),
                Some(m) => format!("Reads {} first (the amp switches to it and back, showing STORING twice), then saves both.", self.scope_name(m)),
                None => "Saves CAT and both banks to a file.".into(),
            };
            if ui.add_enabled(idle && self.backup.is_some() && !partly, save).on_hover_text(tip).clicked() {
                match missing {
                    Some(m) => {
                        self.save_after = true;
                        self.read_scope(net, &ctx, &m);
                        self.note = Some((format!("Reading {} for the backup first.", self.scope_name(&m)), true));
                    }
                    None => self.save_backup(),
                }
            }
            if let Some(b) = &self.backup {
                ui.label(RichText::new(format!("{}  firmware {}", b.model, b.firmware)).weak());
            }
        });
        if self.backup.as_ref().is_some_and(|b| b.model == "2K-FA") {
            ui.checkbox(&mut self.allow_unlock, "Allow COMBINER to be switched off briefly to reach INPUT 2");
        }
        if let Some(action) = busy {
            let (what, done, total) = progress.unwrap_or(("starting".into(), 0, 1));
            let frac = if total > 0 { done as f32 / total as f32 } else { 0.0 };
            let verb = match action {
                "readAll" | "read" => "Reading",
                "apply" => "Applying",
                "applyCat" => "Writing CAT",
                "restoreAll" => "Restoring",
                "compat" => "Testing",
                _ => "Working",
            };
            ui.add(egui::ProgressBar::new(frac).text(format!("{verb}: {what} ({done}/{total})")).animate(true));
            ui.ctx().request_repaint_after(std::time::Duration::from_millis(200));
        }
        if let Some((msg, ok)) = &self.note {
            ui.colored_label(if *ok { Color32::from_rgb(60, 170, 90) } else { Color32::from_rgb(220, 70, 60) }, msg);
        }
        if let Some(w) = &self.stale {
            egui::Frame::new()
                .fill(Color32::from_rgb(90, 30, 30))
                .stroke(egui::Stroke::new(1.0_f32, Color32::from_rgb(220, 70, 60)))
                .corner_radius(6.0)
                .inner_margin(egui::Margin::symmetric(10, 8))
                .show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(RichText::new(format!("⚠ {w}")).color(Color32::WHITE).strong());
                });
        }
        self.compat_ui(ui, net, idle);
        ui.separator();
        // Restore from a saved backup.
        if self.files.is_empty() {
            self.refresh_files();
        }
        ui.horizontal(|ui| {
            ui.label("Backups:");
            let names: Vec<String> = self.files.iter().map(|p| p.file_name().unwrap_or_default().to_string_lossy().into_owned()).collect();
            egui::ComboBox::from_id_salt("backup-file")
                .width(300.0)
                .selected_text(names.get(self.pick).cloned().unwrap_or_else(|| "none saved yet".into()))
                .show_ui(ui, |ui| {
                    for (i, n) in names.iter().enumerate() {
                        ui.selectable_value(&mut self.pick, i, n);
                    }
                });
            ui.checkbox(&mut self.confirm_restore, "confirm");
            let can = idle && self.confirm_restore && !self.files.is_empty();
            if ui.add_enabled(can, egui::Button::new("RESTORE")).clicked() {
                self.confirm_restore = false;
                match std::fs::read(&self.files[self.pick]).ok().and_then(|b| serde_json::from_slice::<Value>(&b).ok()) {
                    Some(b) => {
                        let unlock = self.allow_unlock;
                        self.start(net, &ctx, json!({ "action": "restoreAll", "backup": b, "allowUnlock": unlock }));
                    }
                    None => self.note = Some(("cannot read that backup file".into(), false)),
                }
            }
        });
        let Some(b) = self.backup.clone() else {
            ui.label(if busy.is_some() { "Reading the amp's settings…" } else { "Press READ SETTINGS to load the amp's settings." });
            return;
        };
        let two = b.model == "2K-FA";
        if let Some(hw) = &b.hardware {
            let identity = match (hw.series, &hw.hardware_code) {
                (Some(n), _) => format!("Series {n}"),
                (_, Some(code)) => format!("Hw {code}"),
                _ => "Series unreported".into(),
            };
            ui.label(format!("{} · {} · {} · {} bands", b.model, hw.release, identity, hw.bands.len()));
            if (b.model == "1.3K-FA" && hw.bands.contains(&4))
                || matches!(self.lib.as_ref().and_then(|l| l.nearest.as_deref()).unwrap_or(&b.firmware), "13_08_20_A" | "29_07_19_A") {
                ui.colored_label(Color32::from_rgb(230, 160, 40),
                    "Power settings can overlap across inputs on this firmware. Record them separately before shutdown.");
            }
        }
        ui.separator();
        self.cat_ui(ui, net, idle);
        ui.separator();
        ui.horizontal(|ui| {
            for s in Self::all_scopes(&b) {
                let label = if two { format!("INPUT {s}") } else { format!("BANK {s}") };
                let label = if s == b.active { format!("{label} (active)") } else if !b.scopes.contains_key(s) { format!("{label} (not read)") } else { label };
                // Picking a bank that hasn't been read reads it straight away.
                if ui.selectable_value(&mut self.scope, s.to_string(), label).clicked() && idle && !b.scopes.contains_key(s) {
                    self.read_scope(net, &ctx, s);
                }
            }
        });
        let scope = self.scope.clone();
        let Some(pages) = b.scopes.get(&scope) else {
            let name = self.scope_name(&scope);
            let cap = if two { format!("Input {scope}") } else { format!("Bank {scope}") };
            ui.label(if busy.is_some() { format!("Reading {name}…") } else { format!("{cap} not read.") });
            if ui.add_enabled(idle, egui::Button::new(format!("READ {}", name.to_uppercase()))).clicked() {
                self.read_scope(net, &ctx, &scope);
            }
            return;
        };
        // One label width for every page, so all the drop-down lists line up in one column.
        let font = egui::TextStyle::Body.resolve(ui.style());
        let label_w = pages
            .values()
            .flatten()
            .flat_map(|v| v.keys())
            .map(|k| ui.fonts_mut(|f| f.layout_no_wrap(k.clone(), font.clone(), Color32::WHITE).size().x))
            .fold(0.0f32, f32::max)
            + 12.0;
        // Lists only as wide as their longest choice on this page set (FAHRENHEIT is the longest on
        // every build so far), plus room for the arrow.
        let mut texts: Vec<String> = Vec::new();
        for (p, v) in pages {
            for (k, orig) in v.iter().flatten() {
                texts.extend(self.options(&scope, p, k));
                texts.push(orig.clone());
            }
        }
        let list_w = texts
            .into_iter()
            .map(|o| ui.fonts_mut(|f| f.layout_no_wrap(o, font.clone(), Color32::WHITE).size().x))
            .fold(0.0f32, f32::max)
            + ui.spacing().icon_width
            + ui.spacing().button_padding.x * 2.0
            + 4.0;
        egui::ScrollArea::vertical().max_height(ui.available_height() - 40.0).show(ui, |ui| {
            for (page, vals) in pages {
                let title = page_title(&scope, page, two);
                // Each section is a card with a tinted title bar (like the web page), so sections
                // stay apart in dark mode too. Click the bar to fold the section.
                let v = ui.visuals().clone();
                let id = ui.id().with(("section", &scope, page));
                let open = ui.data(|d| d.get_temp::<bool>(id)).unwrap_or(phase(page) != 4);
                let card = egui::Frame::new()
                    .fill(v.extreme_bg_color)
                    .stroke(egui::Stroke::new(1.0_f32, v.widgets.inactive.fg_stroke.color.gamma_multiply(0.45)))
                    .corner_radius(8.0);
                card.show(ui, |ui| {
                ui.set_width(ui.available_width());
                let bar = egui::Frame::new()
                    .fill(v.widgets.inactive.weak_bg_fill)
                    .corner_radius(egui::CornerRadius { nw: 8, ne: 8, sw: if open { 0 } else { 8 }, se: if open { 0 } else { 8 } })
                    .inner_margin(egui::Margin::symmetric(10, 7))
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.label(RichText::new(format!("{}  {title}", if open { "▼" } else { "▶" })).strong().size(14.5));
                    });
                if ui.interact(bar.response.rect, id.with("bar"), egui::Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                    ui.data_mut(|d| d.insert_temp(id, !open));
                }
                if open {
                egui::Frame::new().inner_margin(egui::Margin { left: 10, right: 10, top: 6, bottom: 8 }).show(ui, |ui| {
                    ui.spacing_mut().item_spacing.y = 6.0;
                    let Some(vals) = vals else {
                        ui.label(RichText::new("hidden by the CONFIG setting: cannot be read now").weak());
                        return;
                    };
                    egui::Grid::new((&scope, page, "grid")).num_columns(2).spacing([12.0, 6.0]).min_col_width(0.0).show(ui, |ui| {
                        for (key, orig) in vals {
                            ui.allocate_ui_with_layout(
                                egui::vec2(label_w, ui.spacing().interact_size.y),
                                egui::Layout::left_to_right(egui::Align::Center),
                                |ui| {
                                    ui.set_min_width(label_w);
                                    ui.label(key.as_str());
                                },
                            );
                            let k: Key = (scope.clone(), page.clone(), key.clone());
                            let mut cur = self.edits.get(&k).cloned().unwrap_or_else(|| orig.clone());
                            let opts = self.options(&scope, page, key);
                            ui.horizontal(|ui| {
                                ui.add_enabled_ui(idle, |ui| {
                                    egui::ComboBox::from_id_salt(&k).width(list_w).selected_text(&cur).show_ui(ui, |ui| {
                                        for o in &opts {
                                            ui.selectable_value(&mut cur, o.clone(), o);
                                        }
                                    });
                                });
                                if &cur != orig {
                                    ui.colored_label(Color32::from_rgb(230, 160, 40), format!("was {orig}"));
                                }
                            });
                            if &cur != orig {
                                self.edits.insert(k, cur);
                            } else {
                                self.edits.remove(&k);
                            }
                            ui.end_row();
                        }
                    });
                });
                }
                });
                ui.add_space(10.0);
            }
        });
        ui.separator();
        let mine: Vec<(Key, String)> = self.edits.iter().filter(|(k, _)| k.0 == scope).map(|(k, v)| (k.clone(), v.clone())).collect();
        let others = self.edits.len() - mine.len();
        ui.horizontal(|ui| {
            let label = format!("APPLY {} CHANGE{}", mine.len(), if mine.len() == 1 { "" } else { "S" });
            if ui.add_enabled(idle && !mine.is_empty() && self.stale.is_none(), egui::Button::new(label)).clicked() {
                let changes: Vec<Value> = mine.iter().map(|((_, p, k), v)| json!([p, k, v])).collect();
                self.start(net, &ctx, json!({ "action": "apply", "hardware": self.backup.as_ref().and_then(|b| b.hardware.as_ref()), "scope": scope, "changes": changes }));
            }
            if ui.add_enabled(idle && !self.edits.is_empty(), egui::Button::new("DISCARD CHANGES")).clicked() {
                self.edits.clear();
            }
            if others > 0 {
                ui.label(RichText::new(format!("{others} more on the other {}", if two { "input" } else { "bank" })).weak());
            }
        });
    }
}
