//! FINE-TUNE window: starts the ATU search (spe_core amp/finetune.rs) and shows its state, which
//! comes with every status message as "fineTune". The window keeps its size: the list of settings
//! tried scrolls inside it. Same layout and texts as public/finetune.html.

use crate::net::{swr_text, vnum, vstr, window_id, Net};
use crate::sound::Cue;
use crate::{bold, button, Pal};
use eframe::egui::{self, Align, Color32, CornerRadius, Frame, Layout, Margin, RichText, Sense, Stroke, Vec2};
use serde_json::{json, Value};
use std::time::{Duration, Instant};

const SIZE: [f32; 2] = [430.0, 560.0];
const SMALLEST: [f32; 2] = [380.0, 470.0];
const RED: Color32 = Color32::from_rgb(0xc6, 0x2f, 0x2f);
const DARK_RED: Color32 = Color32::from_rgb(0x7d, 0x1a, 0x1a);

#[derive(Default)]
pub struct FineTune {
    open: bool,
    fitted: bool,
    /// Position and size [x, y, w, h], and where it was when opened.
    pub win: Option<[f32; 4]>,
    open_at: Option<[f32; 4]>,
    /// Why the last button press was refused.
    note: String,
    /// Phase last seen, for the sounds.
    phase: Option<String>,
    siren: Option<Instant>,
    /// List shown: REVERT instead of TRIED.
    saved: bool,
    history: Vec<Value>,
    /// `at` of the save whose REVERT waits for a second click.
    sure: Option<u64>,
    scenes: Vec<(String, String)>,
    scene: String,
    asked_sim: bool,
    held: Option<Instant>,
}

/// What the big box says: colour, headline, small print.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Tone {
    Plain,
    Go,
    Bad,
    Halt,
}

/// A running search that this app started.
fn mine(f: &Value) -> bool {
    f["running"] == true && f["window"] == window_id()
}

fn swr(v: &Value) -> String {
    match v.as_f64() {
        Some(x) if x > 0.0 => swr_text(x as f32),
        _ => "—".into(),
    }
}

/// Why START is off, or "".
fn blocked(m: &Value) -> &'static str {
    let st = &m["status"];
    if m["online"] != true || !st.is_object() {
        "The amp is not connected"
    } else if m.get("fineTune").is_none() {
        "This server is too old for fine-tuning: update it"
    } else if st["model"] != "13K" {
        "Only for the 1.3K-FA for now"
    } else if st["atu"] == "t" {
        "Tunable antenna: the amp keeps its ATU off"
    } else if st["atu"] != "a" {
        "The ATU is off (bypassed) on this antenna. Turn it on in AMP SETTINGS"
    } else if st["operate"] == true {
        "Put the amp in STANDBY first"
    } else if st["tx"] == true {
        "Stop transmitting first"
    } else {
        ""
    }
}

fn message(f: &Value, why: &str) -> (Tone, String, String) {
    let say = |t, a: &str, b: &str| (t, a.to_string(), b.to_string());
    if f["stopTx"] == true {
        return say(Tone::Halt, "STOP TRANSMITTING", "");
    }
    let err = {
        let e = vstr(&f["error"]);
        let mut c = e.chars();
        c.next().map(|x| x.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
    };
    match f["phase"].as_str().unwrap_or("") {
        "checking" => say(Tone::Plain, "Opening MANUAL TUNE…", "Don't transmit yet"),
        "waiting" if f["putback"] == true => say(Tone::Go, "TRANSMIT NOW", "The amp only saves while you transmit (10 to 20 W)"),
        "waiting" => say(Tone::Go, "TRANSMIT NOW", "10 to 20 W, steady carrier"),
        "searching" => say(Tone::Go, "Searching…", "Keep transmitting"),
        "saving" => say(Tone::Go, "Checking and saving…", "Keep transmitting"),
        "leaving" => say(Tone::Plain, "Checking the stored match…", ""),
        "saved" if f["putback"] == true => say(Tone::Go, "REVERTED", "The old match is stored again"),
        "saved" => (
            Tone::Go,
            format!("SAVED: SWR {} → {}", swr(&f["storedSwr"]), swr(&f["best"]["swr"])),
            if f["complete"] == false { "Time ran out. CONTINUE looks further" } else { "Read back from the amp" }.into(),
        ),
        "nobetter" => say(
            Tone::Plain,
            "Nothing better found",
            if f["complete"] == false { "The stored match is unchanged. CONTINUE looks further" } else { "The stored match is unchanged" },
        ),
        "check" => say(Tone::Bad, "CHECK THE AMP", &err),
        "failed" => say(Tone::Bad, "Stopped, nothing saved", &err),
        _ if why.contains("ATU") => say(Tone::Bad, "ATU OFF", why),
        _ => say(Tone::Plain, "Ready", if why.is_empty() { "Saves the match only if it is better. STOP saves nothing" } else { why }),
    }
}

fn lc(v: &Value) -> [String; 2] {
    match (v["l"].as_f64(), v["c"].as_f64()) {
        (Some(l), Some(c)) => [format!("{l:.2}"), format!("{c:.1} {}", vstr(&v["side"]))],
        _ => ["—".into(), "—".into()],
    }
}

/// One line of right-aligned cells at fixed shares of the width, the first one left-aligned.
fn line(ui: &mut egui::Ui, shares: &[f32], cells: &[(String, Color32)], size: f32, strong: bool) {
    let h = size * 1.5;
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
    let font = egui::FontId::new(size, if strong { bold() } else { egui::FontFamily::Proportional });
    let mut x = rect.left();
    for (i, ((t, c), s)) in cells.iter().zip(shares).enumerate() {
        let right = x + rect.width() * s;
        if i == 0 {
            ui.painter().text(egui::pos2(x + 2.0, rect.center().y), egui::Align2::LEFT_CENTER, t, font.clone(), *c);
        } else {
            ui.painter().text(egui::pos2(right - 4.0, rect.center().y), egui::Align2::RIGHT_CENTER, t, font.clone(), *c);
        }
        x = right;
    }
}

impl FineTune {
    pub fn open_window(&mut self) {
        if !self.open {
            self.open = true;
            self.fitted = false;
            self.open_at = self.win;
            self.asked_sim = false;
            self.note.clear();
        }
    }

    /// Whether closing the app has to wait: the first close stops a running search, a second one
    /// within 20 s closes anyway. A search started from another window is left alone.
    pub fn hold_close(&mut self, ctx: &egui::Context, net: &Net) -> bool {
        let running = net.shared.lock().unwrap().msg.as_ref().is_some_and(|m| mine(&m["fineTune"]));
        if !running || self.held.is_some_and(|t| t.elapsed() < Duration::from_secs(20)) {
            return false;
        }
        self.held = Some(Instant::now());
        self.open_window();
        self.note = "Stopping first. Then close again".into();
        net.fine_tune(json!({ "action": "stop" }), false, ctx);
        true
    }

    pub fn show(&mut self, ctx: &egui::Context, net: &Net, p: &Pal, flash: bool) {
        let (m, up, replies) = {
            let mut sh = net.shared.lock().unwrap();
            (sh.msg.clone().unwrap_or_default(), sh.ws_up, std::mem::take(&mut sh.fine_replies))
        };
        for (action, v) in replies {
            match action.as_str() {
                "history" => self.history = v["history"].as_array().cloned().unwrap_or_default(),
                "sim" => {
                    let list = v["scenes"].as_array().cloned().unwrap_or_default();
                    self.scenes = list.iter().map(|s| (vstr(&s["name"]), vstr(&s["label"]))).collect();
                    self.scene = vstr(&v["scene"]);
                }
                _ if v["ok"] == true => self.note.clear(),
                _ => {
                    self.note = vstr(&v["error"]);
                    net.cue(Cue::Warn);
                }
            }
        }
        if !self.open {
            self.phase = None;
            return;
        }
        let f = &m["fineTune"];
        let running = f["running"] == true;
        let mine = mine(f);
        self.sounds(ctx, net, f, up);

        let mut vb = egui::ViewportBuilder::default().with_title("SPE Dash: fine-tune ATU").with_inner_size(SIZE).with_min_inner_size(SMALLEST);
        if let Some([x, y, w, h]) = self.open_at {
            vb = vb.with_position([x, y]).with_inner_size([w.max(SMALLEST[0]), h.max(SMALLEST[1])]);
        }
        ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("spe-fine-tune"), vb, |ctx, _| {
            if !self.fitted {
                self.fitted = crate::onscreen::fit(ctx);
            }
            let (outer, inner) = ctx.input(|i| (i.viewport().outer_rect, i.viewport().inner_rect));
            if let (Some(o), Some(r)) = (outer, inner) {
                self.win = Some([o.min.x, o.min.y, r.width(), r.height()]);
            }
            if ctx.input(|i| i.viewport().close_requested()) {
                if mine && up {
                    // The window tells when to stop transmitting, so it stays until the end.
                    ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
                    self.note = "Press STOP first".into();
                } else {
                    self.open = false;
                }
            }
            egui::CentralPanel::default().frame(Frame::new().fill(p.bg).inner_margin(Margin::same(12))).show(ctx, |ui| self.ui(ui, net, p, &m, up, flash));
        });
        if running {
            ctx.request_repaint_after(Duration::from_millis(100));
        }
    }

    fn sounds(&mut self, ctx: &egui::Context, net: &Net, f: &Value, up: bool) {
        let halt = f["stopTx"] == true || (!up && f["running"] == true);
        let phase = format!("{}{}", vstr(&f["phase"]), if halt { " stop" } else { "" });
        if self.phase.as_deref() != Some(&phase) {
            if self.phase.is_some() {
                match phase.as_str() {
                    "saved" | "waiting" => net.cue(Cue::TuneDone),
                    "failed" | "check" => net.cue(Cue::Warn),
                    _ => {}
                }
            }
            if f["running"] != true {
                net.fine_tune(json!({ "action": "history" }), false, ctx);
            } else if phase == "checking" {
                self.saved = false;
            }
            self.phase = Some(phase);
        }
        if halt && self.siren.is_none_or(|t| t.elapsed() > Duration::from_millis(1200)) {
            net.cue(Cue::Alarm);
            self.siren = Some(Instant::now());
        } else if !halt {
            self.siren = None;
        }
    }

    fn act(&mut self, ui: &egui::Ui, net: &Net, mut req: Value) {
        req["window"] = json!(window_id());
        net.cue(Cue::Click);
        net.fine_tune(req, false, ui.ctx());
    }

    fn ui(&mut self, ui: &mut egui::Ui, net: &Net, p: &Pal, m: &Value, up: bool, flash: bool) {
        let (f, st) = (&m["fineTune"], &m["status"]);
        let running = f["running"] == true;
        let phase = f["phase"].as_str().unwrap_or("");
        let why = blocked(m);
        ui.spacing_mut().item_spacing = Vec2::new(6.0, 8.0);
        if crate::net::vstr(&m["serialPort"]).split(':').next() == Some("SIM") {
            self.sim_bar(ui, net, p, st["tx"] == true, running);
        }

        // The big box has a fixed height, so nothing below it moves.
        let (tone, big, small) = match (up, running) {
            (false, true) => (Tone::Halt, "STOP TRANSMITTING".to_string(), "No connection to the server".to_string()),
            (false, false) => (Tone::Plain, "Not connected".into(), String::new()),
            _ if !running && !phase.is_empty() && why.contains("ATU") => message(&Value::Null, why),
            _ => message(f, why),
        };
        let bright = !flash || ui.input(|i| i.time) % 0.5 < 0.25;
        let (fill, ink) = match tone {
            Tone::Plain => (p.panel, p.text),
            Tone::Go => (p.ok_bg, p.green_ink),
            Tone::Bad => (p.bad_bg, p.red_ink),
            Tone::Halt => (if bright { RED } else { DARK_RED }, Color32::WHITE),
        };
        if tone == Tone::Halt && flash {
            ui.ctx().request_repaint_after(Duration::from_millis(100));
        }
        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 88.0), Sense::hover());
        ui.painter().rect(rect, CornerRadius::same(8), fill, Stroke::new(1.0_f32, p.line), egui::StrokeKind::Inside);
        let mut inner = ui.new_child(egui::UiBuilder::new().max_rect(rect.shrink(8.0)).layout(Layout::top_down(Align::Center)));
        inner.set_clip_rect(rect);
        inner.spacing_mut().item_spacing.y = 2.0;
        inner.add_space(if small.is_empty() { 18.0 } else if small.len() > 65 { 0.0 } else { 9.0 });
        inner.label(RichText::new(big).size(if tone == Tone::Halt { 25.0 } else { 20.0 }).color(ink).family(bold()));
        if !small.is_empty() {
            inner.label(RichText::new(small).size(12.5).color(ink));
        }

        let air = f["air"].as_f64().filter(|_| running);
        let share = air.map_or(0.0, |a| (a / f["airMax"].as_f64().unwrap_or(25.0)) as f32);
        ui.add(egui::ProgressBar::new(share).desired_height(8.0).corner_radius(CornerRadius::same(4)).fill(if share > 0.0 { p.amber } else { p.panel2 }))
            .on_hover_text("Time on the air");

        ui.horizontal(|ui| {
            let b = |ui: &mut egui::Ui, t: &str, en: bool, fg, fill, line| button(ui, t, 94.0, 34.0, 14.0, fg, fill, line, en, 8);
            if !running {
                if b(ui, "START", why.is_empty() && up, p.green_ink, p.ok_bg, p.ok_line) {
                    self.act(ui, net, json!({ "action": "start" }));
                }
                if f["complete"] == false && b(ui, "CONTINUE", why.is_empty() && up, p.text, p.on_bg, p.on_line) {
                    self.act(ui, net, json!({ "action": "start", "continue": true }));
                }
            } else if b(ui, "STOP", phase != "leaving", p.red_ink, p.danger_bg, p.danger_line) {
                self.act(ui, net, json!({ "action": "stop" }));
            }
            let t = if !self.note.is_empty() {
                self.note.clone()
            } else if let Some(k) = f["khz"].as_f64() {
                format!("{:.3} MHz, sub-band {}", k / 1000.0, f["row"])
            } else {
                String::new()
            };
            ui.add(egui::Label::new(RichText::new(t).size(12.5).color(if self.note.is_empty() { p.dim } else { p.amber_ink })).truncate());
        });

        Frame::new().fill(p.panel).stroke(Stroke::new(1.0_f32, p.line)).corner_radius(CornerRadius::same(8)).inner_margin(Margin::symmetric(10, 6)).show(ui, |ui| {
            ui.spacing_mut().item_spacing.y = 1.0;
            let sh = [0.34, 0.18, 0.28, 0.2];
            line(ui, &sh, &["", "L (µH)", "C (pF)", "SWR ATU"].map(|t| (t.to_string(), p.dim)), 12.0, false);
            let row = |ui: &mut egui::Ui, name: &str, v: &Value, s: &Value, ink| {
                let [l, c] = lc(v);
                line(ui, &sh, &[(name.to_string(), p.dim), (l, p.text), (c, p.text), (swr(s), ink)], 15.5, true);
            };
            let saved = phase == "saved";
            row(ui, if saved { "BEFORE" } else { "STORED" }, &f["stored"], &f["storedSwr"], p.text);
            row(ui, if saved { "STORED NOW" } else { "BEST" }, &f["best"], &f["best"]["swr"], p.green_ink);
            row(ui, "ATU OFF ≈", &Value::Null, &f["antSwr"], p.text);
        });

        let live = if up && st["tx"] == true {
            format!("Now: SWR ATU {}, ANT {}, {:.0} W on the amp's meter", swr(&st["swrAtu"]), swr(&st["swrAnt"]), vnum(&st["power"]))
        } else {
            "Receiving".into()
        };
        ui.add(egui::Label::new(RichText::new(live).size(12.0).color(p.dim)).truncate());

        let steps = f["steps"].as_array().cloned().unwrap_or_default();
        ui.horizontal(|ui| {
            for (saved, t) in [(false, format!("TRIED ({})", steps.len())), (true, format!("REVERT ({})", self.history.len()))] {
                let on = self.saved == saved;
                let (fg, fill, ln) = if on { (p.text, p.panel2, p.hover_line) } else { (p.dim, p.panel, p.line) };
                if button(ui, &t, 130.0, 24.0, 11.5, fg, fill, ln, true, 6) {
                    self.saved = saved;
                    self.sure = None;
                }
            }
        });
        // The list takes the rest of the window and scrolls inside it.
        let h = ui.available_height();
        Frame::new().fill(p.panel).stroke(Stroke::new(1.0_f32, p.line)).corner_radius(CornerRadius::same(8)).inner_margin(Margin::symmetric(10, 6)).show(ui, |ui| {
            let h = (h - 14.0).max(40.0);
            ui.set_height(h);
            ui.set_width(ui.available_width());
            egui::ScrollArea::vertical().id_salt(self.saved).max_height(h).auto_shrink([false, false]).stick_to_bottom(!self.saved).show(ui, |ui| {
                ui.spacing_mut().item_spacing.y = 1.0;
                if self.saved { self.saved_list(ui, net, p, running) } else { tried_list(ui, p, &steps, &f["best"]) }
            });
        });
    }

    fn saved_list(&mut self, ui: &mut egui::Ui, net: &Net, p: &Pal, running: bool) {
        if self.history.is_empty() {
            ui.label(RichText::new("No saves to revert yet").size(12.5).color(p.dim));
        } else {
            ui.label(RichText::new("Stores an old match again. You will be asked to transmit: the amp only saves while you do.").size(12.0).color(p.dim));
        }
        for h in self.history.clone() {
            let at = h["at"].as_u64().unwrap_or(0);
            let when = chrono::DateTime::from_timestamp_millis(at as i64).map(|t| t.with_timezone(&chrono::Local).format("%d %b %H:%M").to_string()).unwrap_or_default();
            let txt = |v: &Value, s: &Value| format!("{} / {} ({})", lc(v)[0], lc(v)[1], swr(s));
            ui.horizontal(|ui| {
                ui.set_height(34.0);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let sure = self.sure == Some(at);
                    let (t, fg) = if sure { ("SURE?", p.amber_ink) } else { ("REVERT", p.text) };
                    if button(ui, t, 74.0, 24.0, 11.0, fg, p.panel2, p.line, !running, 6) {
                        if sure {
                            self.sure = None;
                            self.act(ui, net, json!({ "action": "putback", "at": at }));
                        } else {
                            self.sure = Some(at);
                        }
                    }
                    ui.with_layout(Layout::top_down(Align::Min), |ui| {
                        ui.spacing_mut().item_spacing.y = 0.0;
                        let mhz = format!("{:.3} MHz, {when}{}", vnum(&h["khz"]) / 1000.0, if h["saved"] == true { "" } else { ", not saved" });
                        ui.add(egui::Label::new(RichText::new(mhz).size(12.0).color(p.text)).truncate()).on_hover_text(vstr(&h["place"]));
                        if sure {
                            ui.label(RichText::new("Be ready to transmit 10 to 20 W").size(11.5).color(p.amber_ink));
                            return;
                        }
                        ui.add(egui::Label::new(RichText::new(format!("{} → {}", txt(&h["old"], &h["oldSwr"]), txt(&h["new"], &h["newSwr"]))).size(11.5).color(p.dim)).truncate());
                    });
                });
            });
        }
    }

    /// The simulated radio's controls.
    fn sim_bar(&mut self, ui: &mut egui::Ui, net: &Net, p: &Pal, tx: bool, running: bool) {
        if !self.asked_sim {
            self.asked_sim = true;
            net.fine_tune(json!({}), true, ui.ctx());
        }
        ui.horizontal(|ui| {
            ui.label(RichText::new("SIMULATED").size(12.0).color(p.amber_ink).family(bold()));
            let now = self.scenes.iter().find(|s| s.0 == self.scene).map(|s| s.1.clone()).unwrap_or_default();
            ui.add_enabled_ui(!running, |ui| {
                egui::ComboBox::from_id_salt("scene").width(180.0).selected_text(RichText::new(now).size(12.0)).show_ui(ui, |ui| {
                    for (name, label) in &self.scenes {
                        if ui.selectable_label(*name == self.scene, label).clicked() {
                            net.fine_tune(json!({ "scene": name }), true, ui.ctx());
                        }
                    }
                });
            });
            let (fg, fill) = if tx { (Color32::WHITE, RED) } else { (p.text, p.panel2) };
            if button(ui, if tx { "UNKEY RADIO" } else { "KEY RADIO" }, 100.0, 26.0, 11.5, fg, fill, p.line, true, 6) {
                net.fine_tune(json!({ "key": !tx }), true, ui.ctx());
            }
        });
    }
}

fn tried_list(ui: &mut egui::Ui, p: &Pal, steps: &[Value], best: &Value) {
    let sh = [0.12, 0.24, 0.32, 0.32];
    if steps.is_empty() {
        ui.label(RichText::new("Settings tried show here").size(12.5).color(p.dim));
        return;
    }
    line(ui, &sh, &["", "L (µH)", "C (pF)", "SWR ATU"].map(|t| (t.to_string(), p.dim)), 11.5, false);
    for (i, s) in steps.iter().enumerate() {
        let [l, c] = lc(s);
        let weak = s["weak"] == true;
        let is_best = !best.is_null() && (&s["l"], &s["c"]) == (&best["l"], &best["c"]);
        let ink = if weak { p.dim } else if is_best { p.green_ink } else { p.text };
        let r = if weak { format!("{} (low power)", swr(&s["swr"])) } else { swr(&s["swr"]) };
        line(ui, &sh, &[(format!("{}", i + 1), p.dim), (l, ink), (c, ink), (r, ink)], 12.5, false);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn texts() {
        let ready = json!({ "online": true, "fineTune": null, "status": { "model": "13K", "atu": "a", "operate": false, "tx": false } });
        assert_eq!(blocked(&ready), "");
        let mut off = ready.clone();
        off["status"]["atu"] = json!("b");
        assert_eq!(message(&Value::Null, blocked(&off)).1, "ATU OFF");
        assert_eq!(message(&json!({ "phase": "searching", "stopTx": true }), "").0, Tone::Halt);
        let f = json!({ "phase": "saved", "storedSwr": 1.33, "best": { "swr": 1.04 }, "complete": true });
        assert_eq!(message(&f, "").1, "SAVED: SWR 1.33 → 1.04");
        assert_eq!(message(&json!({ "phase": "failed", "error": "the carrier stopped" }), "").2, "The carrier stopped");
        assert_eq!(lc(&json!({ "l": 0.35, "c": 65.0, "side": "Hi" })), ["0.35".to_string(), "65.0 Hi".to_string()]);
    }
}
