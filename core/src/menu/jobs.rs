//! JSON requests for the settings engine, shared by spe-server (POST /api/settings) and the app's
//! local mode. Each request runs to completion on the amp thread; status polling pauses meanwhile.
//!
//! Requests ({"action": ...}):
//! - identify {refresh?}: firmware from SYSTEM INFO (also one with no built-in library)
//! A release that isn't built in uses the nearest one's library ("nearest" in the answer, unless
//! the releases before and after have the same menus).
//! - read: the current bank/input's SET pages (+ CAT report and SYSTEM INFO text)
//! - compat: compare every menu page with the library, for a release that isn't built in; changes no
//!   settings. Answers {result: "safe" | "partial", pages, report}
//! - readAll {allowUnlock?}: full backup (CAT both inputs, SET both banks / both 2K inputs)
//! - apply {changes: [[page, stop, value], ...], scope?}: change only these values
//! - restoreAll {backup, allowUnlock?}: bring the amp back to a backup (differences only)

use serde_json::{json, Value};

use super::engine::{Backup, Engine};
use super::keys::CAT;
use super::library::{Library, Tested};
use super::screen::{cat_error, rows, title};
use super::{Changes, Device, MenuError, Result};

/// Read SYSTEM INFO (home -> CAT -> CAT): the firmware, and its library if there is one.
pub fn identify<D: Device>(dev: &mut D) -> Result<(Option<Library>, Ident)> {
    let any = Library::by_build(0).expect("built-in library");
    let mut e = Engine::new(dev, any);
    let info = (|| -> Result<Vec<String>> {
        e.go_home()?;
        let f = e.key(CAT)?;
        if !title(&f).starts_with("CAT SETTING") {
            e.go_home()?;
            return Err(MenuError::Abort(format!("CAT showed {}, not the CAT report", title(&f))));
        }
        // Second CAT screen: SYSTEM INFO (model, firmware, series, IP). Its title row can carry a
        // warning instead (Menu Lab shows "Calibration Invalidated"), so match on the content.
        let f = e.key(CAT)?;
        // The last two rows are the status bar (input, band, antenna...), not part of SYSTEM INFO.
        let info: Vec<String> = rows(&f).iter().take(6).map(|r| r.trim_end().to_string()).collect();
        if title(&f) != "HOME" {
            e.key(CAT)?; // third CAT returns home
        }
        e.go_home()?;
        if !info.iter().any(|r| r.contains("EXPERT")) {
            return Err(MenuError::Abort(format!("expected SYSTEM INFO, got {}", title(&f))));
        }
        Ok(info)
    })()?;
    let mut lib = Library::for_system_info(&info);
    let (firmware, model) = match &lib {
        Some(l) => (l.firmware.clone(), l.model.clone()),
        None => {
            let shown = || info.iter().map(|s| s.trim()).filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" / ");
            let fw = shown_release(&info).ok_or_else(|| MenuError::Abort(format!("no firmware version found on SYSTEM INFO: {}", shown())))?;
            let row = info.iter().find_map(|r| r.trim().strip_prefix("EXPERT")).unwrap_or("");
            // "1.5K-FA Rel.17_04_20_E" or "1.5K TAURUS": the model is one word, or two on a Taurus.
            let mut words = row.split_whitespace();
            let mut model = words.next().unwrap_or("").to_string();
            if words.next().is_some_and(|w| w == "TAURUS") {
                model += " TAURUS";
            }
            lib = Library::nearest(&model, &fw);
            (fw, lib.as_ref().map_or(model, |l| l.model.clone()))
        }
    };
    let known = lib.is_some();
    Ok((lib, Ident { firmware, model, known, info }))
}

/// The release as SYSTEM INFO shows it, suffix included: "Rel.17_04_20_E/8m" -> "17_04_20_E/8m".
/// Releases start with a date (dd_mm_yy).
fn shown_release(rows: &[String]) -> Option<String> {
    rows.iter().flat_map(|r| r.split_whitespace()).map(|w| w.strip_prefix("Rel.").unwrap_or(w)).find(|w| {
        let b = w.as_bytes();
        b.len() >= 8 && b[..8].iter().enumerate().all(|(i, c)| if i % 3 == 2 { *c == b'_' } else { c.is_ascii_digit() })
    }).map(String::from)
}

/// Passes keys and frames through, and notes whether any frame showed CAT ERROR, so a job that
/// stops can say why (the error drops the amp out of its menus to the home screen).
struct Watch<D: Device> {
    dev: D,
    cat: bool,
}

impl<D: Device> Watch<D> {
    fn saw(&mut self, f: Result<Vec<u8>>) -> Result<Vec<u8>> {
        if let Ok(f) = &f {
            self.cat |= cat_error(f);
        }
        f
    }
}

impl<D: Device> Device for Watch<D> {
    fn press(&mut self, key: u8) -> Result<Vec<u8>> {
        let f = self.dev.press(key);
        self.saw(f)
    }
    fn screen(&mut self) -> Result<Vec<u8>> {
        let f = self.dev.screen();
        self.saw(f)
    }
    fn after_store(&mut self) -> Result<Vec<u8>> {
        let f = self.dev.after_store();
        self.saw(f)
    }
}

/// Refusal while the amp shows CAT ERROR, or a read it cut short (nothing on the amp changed).
pub const CAT_ERROR_FIRST: &str = "CAT error preventing settings reading. Clear CAT error first.";

/// A job that stopped after CAT ERROR showed up part way through (why it stopped goes to the log).
fn cat_error_during(action: &str, why: &str) -> String {
    crate::log!("settings: CAT ERROR during the job ({why})");
    if matches!(action, "identify" | "read" | "readAll" | "compat") {
        CAT_ERROR_FIRST.into()
    } else {
        "CAT error interrupted the change. Clear CAT error, then READ SETTINGS.".into()
    }
}

fn err(e: MenuError) -> Value {
    json!({ "ok": false, "error": e.msg(), "kind": format!("{e:?}").split('(').next().unwrap_or("").to_lowercase() })
}

fn changes_from(v: &Value) -> std::result::Result<Changes, String> {
    let list = v.as_array().ok_or("changes must be a list of [page, stop, value]")?;
    let mut c = Changes::new();
    for item in list {
        let t: Vec<&str> = item.as_array().map(|a| a.iter().filter_map(|x| x.as_str()).collect()).unwrap_or_default();
        if t.len() != 3 {
            return Err("each change is [page, stop, value]".into());
        }
        c.insert((t[0].to_string(), t[1].to_string()), t[2].to_string());
    }
    Ok(c)
}

/// What SYSTEM INFO told us about the amp (kept between requests).
#[derive(Clone, Debug, Default)]
pub struct Ident {
    pub firmware: String,
    /// The library's model (two models can share a firmware name).
    pub model: String,
    /// There is a settings library for it, its own or the nearest release's. Without one only the
    /// INFO tab can use what was read.
    pub known: bool,
    /// The SYSTEM INFO screen's text rows (model, firmware, series, IP address).
    pub info: Vec<String>,
}

impl Ident {
    /// Model, firmware, series and IP address as shown on SYSTEM INFO.
    pub fn json(&self) -> Value {
        let rows: Vec<&str> = self.info.iter().map(|r| r.trim()).filter(|r| !r.is_empty()).collect();
        let model = rows.iter().find(|r| r.starts_with("EXPERT")).map(|r| r.to_string());
        let series = rows.iter().find(|r| r.to_lowercase().contains("series")).map(|r| r.to_string());
        let ip = rows.iter().find_map(|r| r.strip_prefix("IP ADDR:")).map(|r| r.trim().to_string())
            .map(|ip| if ip == "0.0.0.0" { "not set".to_string() } else { ip });
        json!({ "firmware": self.firmware, "model": model, "series": series, "ip": ip })
    }
}

/// Run one request. `firmware` caches the identified firmware between requests (cleared by
/// identify with refresh, or when the amp changes).
pub fn run<D: Device>(dev: D, req: &Value, firmware: &mut Option<Ident>, progress: impl FnMut(&str, usize, usize) + Send + 'static) -> Value {
    let action = req["action"].as_str().unwrap_or("");
    // CAT ERROR on screen: don't start. When it newly appears it throws the amp out of any menu.
    let mut dev = Watch { dev, cat: false };
    match dev.screen() {
        Ok(f) if cat_error(&f) => return err(MenuError::CatError(CAT_ERROR_FIRST.into())),
        Err(e) => return err(e),
        Ok(_) => {}
    }
    let allow_unlock = req["allowUnlock"].as_bool().unwrap_or(false);
    if matches!(action, "readAll" | "restoreAll" | "apply" | "applyCat" | "compat") || (action == "identify" && req["refresh"].as_bool().unwrap_or(false)) {
        *firmware = None;
    }
    let cached = firmware.as_ref().map(|f| Library::find(&f.model, &f.firmware).filter(|_| f.known));
    let mut lib = match cached {
        Some(lib) => lib,
        None => match identify(&mut dev) {
            Ok((lib, ident)) => {
                *firmware = Some(ident);
                lib
            }
            Err(e) if dev.cat => return err(MenuError::CatError(cat_error_during(action, e.msg()))),
            Err(e) => return err(e),
        },
    };
    // Releases that passed the compatibility test ("tested", from the settings file).
    let tested: Vec<Tested> = serde_json::from_value(req["tested"].clone()).unwrap_or_default();
    let tested = lib.as_ref().and_then(|l| tested.into_iter().find(|t| t.is_for(l)));
    if let (Some(l), Some(t)) = (&mut lib, &tested) {
        l.cleared |= t.safe;
    }
    let Some(lib) = lib else {
        // The version can be shown, but without a library its menus can't be read or changed.
        let id = firmware.as_ref().unwrap();
        if action == "identify" {
            return json!({ "ok": true, "info": id.json(), "model": id.model, "firmware": id.firmware });
        }
        return err(MenuError::Conflict(format!("firmware {} on the {} is not in the settings library yet", id.firmware, id.model)));
    };
    if req["_lcdOnly"] == true && action != "identify" && !lib.early_2k() {
        return err(MenuError::Conflict("LCD-only settings require a recognized early 2K-FA release".into()));
    }
    let mut head = json!({ "model": lib.model, "firmware": lib.firmware, "build": lib.build });
    let guess = lib.guess().map(String::from);
    if let Some(n) = &guess {
        head["nearest"] = json!(n);
        head["tested"] = json!(tested.is_some());
    }
    let with_head = |mut v: Value| {
        if let (Some(o), Some(h)) = (v.as_object_mut(), head.as_object()) {
            for (k, x) in h {
                o.entry(k.clone()).or_insert(x.clone());
            }
        }
        v
    };
    // A failure on a guessed release says which one, so the dashboards can still offer the test.
    let err = |e: MenuError| if guess.is_some() { with_head(err(e)) } else { err(e) };
    // With guessed menus a failed read most likely means its menus differ, so say whose were used.
    let unlisted = guess.as_ref().map(|n| format!("Firmware {} isn't on the list, and its menus were not as in {n}", lib.firmware));
    let explain = |e: MenuError| match (&unlisted, e) {
        (Some(u), MenuError::Conflict(m)) => MenuError::Conflict(format!("{u}: {m}")),
        (Some(u), MenuError::Abort(m)) => MenuError::Abort(format!("{u}: {m}")),
        (_, e) => e,
    };
    let mut lib = lib;
    let hardware = if matches!(action, "readAll" | "restoreAll" | "apply" | "applyCat" | "compat") {
        let info = &firmware.as_ref().unwrap().info;
        match super::hardware::inspect(&mut dev, &lib, info) {
            Ok(hw) if !dev.cat => Some(hw),
            Ok(_) => return err(MenuError::CatError(CAT_ERROR_FIRST.into())),
            Err(x) if dev.cat => return err(MenuError::CatError(cat_error_during(action, x.msg()))),
            Err(x) if guess.is_some() || action == "compat" => {
                // Only the antenna page and the band list are off: lock that page, keep the rest.
                if let Err(x) = Engine::new(&mut dev, lib.clone()).go_home() {
                    return err(x);
                }
                if let Some(p) = lib.pages.keys().find(|p| super::planner::phase(p) == 4).cloned() {
                    lib.locked.insert(p, x.msg().to_string());
                }
                None
            }
            Err(x) => return err(x),
        }
    } else { None };
    if matches!(action, "apply" | "applyCat") && req.get("hardware").is_some() && req["hardware"] != json!(hardware) {
        return err(MenuError::Conflict("hardware changed since READ SETTINGS".into()));
    }
    let lib = lib.with_hardware(hardware.as_ref());
    let mut e = Engine::new(dev, lib);
    e.log = Box::new(|m| crate::log!("settings: {m}"));
    e.progress = Box::new(progress);
    // With guessed menus every page is compared first. One that differs is locked: left out of the
    // read, and no change on it is accepted. Settings the menus lack are listed as new.
    let mut survey = Vec::new();
    if action == "compat" || (guess.is_some() && matches!(action, "readAll" | "restoreAll" | "apply" | "applyCat")) {
        survey = match e.survey() {
            Ok(_) if e.dev.cat => return err(MenuError::CatError(CAT_ERROR_FIRST.into())),
            Ok(s) => s,
            Err(x) => return err(if e.dev.cat { MenuError::CatError(cat_error_during("read", x.msg())) } else { explain(x) }),
        };
        for c in &mut survey {
            if let Some(why) = e.lib.locked.get(&c.page) {
                c.changed.insert(0, why.clone());
            }
            if !c.changed.is_empty() {
                e.lib.locked.insert(c.page.clone(), c.changed.join("; "));
            }
        }
        let locked = &e.lib.locked;
        let refuse = |what: &str, p: &str| err(MenuError::Conflict(format!("{what} can't be changed on firmware {}: it differs from {} ({})", e.lib.firmware, e.lib.nearest.as_deref().unwrap_or("the known menus"), locked[p])));
        match action {
            "restoreAll" if !locked.is_empty() => return refuse("this backup can't be restored, because a part", locked.keys().next().unwrap()),
            "applyCat" if locked.contains_key("CAT") => return refuse("CAT", "CAT"),
            "apply" => {
                let pages: Vec<&str> = req["changes"].as_array().into_iter().flatten().filter_map(|c| c[0].as_str()).collect();
                if let Some(p) = pages.iter().find(|p| locked.contains_key(**p)) {
                    return refuse(p, p);
                }
            }
            _ => {}
        }
    }
    let with_cat = !e.lib.locked.contains_key("CAT");
    let out: Result<Value> = match action {
        "identify" => Ok(json!({ "info": firmware.as_ref().map(|f| f.json()) })),
        "read" => e.read().map_err(&explain).map(|s| serde_json::to_value(s).unwrap()),
        // "only": "active" (or a scope name) reads one scope; "cat": false skips the CAT settings.
        "readAll" => e.read_some(allow_unlock, req["only"].as_str(), req["cat"].as_bool().unwrap_or(true) && with_cat).map_err(&explain).map(|mut s| {
            s.hardware = hardware.clone();
            let mut v = serde_json::to_value(s).unwrap();
            if req["choices"] == true {
                v["choices"] = serde_json::to_value(super::planner::choices(&e.lib)).unwrap();
                v["catProfile"] = serde_json::to_value(&e.lib.cat).unwrap();
            }
            if guess.is_some() {
                v["locked"] = json!(e.lib.locked);
                v["new"] = json!(survey.iter().filter(|c| !c.new.is_empty()).map(|c| (&c.page, &c.new)).collect::<indexmap::IndexMap<_, _>>());
            }
            v
        }),
        "compat" => {
            let bad = survey.iter().any(|c| !c.changed.is_empty() || !c.new.is_empty());
            let result = if bad { "partial" } else { "safe" };
            // Users may post the report in public: leave the IP address out.
            let info: Vec<&String> = firmware.as_ref().unwrap().info.iter().filter(|r| !r.contains("IP ADDR")).collect();
            Ok(json!({ "result": result, "pages": survey, "report": {
                "report": "SPE Dash firmware compatibility", "app": env!("CARGO_PKG_VERSION"),
                "model": e.lib.model, "firmware": e.lib.firmware, "menus": e.lib.nearest, "result": result,
                "systemInfo": info, "hardware": hardware, "pages": survey,
            } }))
        }
        "apply" => match changes_from(&req["changes"]) {
            Err(m) => Err(MenuError::Conflict(m)),
            Ok(c) => (|| {
                if let Some(scope) = req["scope"].as_str() {
                    e.select_scope(scope)?;
                }
                e.apply(&c)?;
                Ok(json!({ "applied": c.len() }))
            })(),
        },
        // CAT for both inputs (only an input that differs is written; its CI-V editor is never opened
        // unless the address changed). The target is checked against the firmware's choices first.
        "applyCat" => match serde_json::from_value::<super::cat::CatSnap>(req["cat"].clone()) {
            Err(x) => Err(MenuError::Conflict(format!("not CAT settings: {x}"))),
            Ok(c) => super::cat::validate_cat(&e.lib, &c).and_then(|_| e.restore_cat(&c, allow_unlock)).map(|r| serde_json::to_value(r).unwrap()),
        },
        "restoreAll" => match serde_json::from_value::<Backup>(req["backup"].clone()) {
            Err(x) => Err(MenuError::Conflict(format!("not a settings backup: {x}"))),
            Ok(b) => hardware.as_ref().unwrap().check(b.hardware.as_ref()).and_then(|_| e.restore_all(&b, allow_unlock, 4)).map(|r| serde_json::to_value(r).unwrap()),
        },
        _ => Err(MenuError::Conflict(format!("unknown settings action '{action}'"))),
    };
    match out {
        Ok(mut v) => {
            v["ok"] = json!(true);
            with_head(v)
        }
        Err(x) if e.dev.cat => err(MenuError::CatError(cat_error_during(action, x.msg()))),
        Err(x) => err(x),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::menu::screen::FRAME_LEN;

    /// Home, the CAT report and SYSTEM INFO, stepped through with CAT.
    struct Screens {
        info: Vec<&'static str>,
        at: usize,
        keys: usize,
    }

    impl Device for Screens {
        fn press(&mut self, key: u8) -> Result<Vec<u8>> {
            assert_eq!(key, CAT, "only CAT may be pressed");
            self.keys += 1;
            self.at = (self.at + 1) % 3;
            self.screen()
        }
        fn screen(&mut self) -> Result<Vec<u8>> {
            let rows = match self.at {
                0 => vec!["", "", "", "", "", "", "IN  BAND ANT BNK  CAT   OUT   SWR  TEMP"],
                1 => vec!["CAT SETTING REPORT"],
                _ => self.info.clone(),
            };
            let mut f = vec![0; FRAME_LEN];
            for (r, t) in rows.iter().enumerate() {
                for (c, b) in t.bytes().enumerate() {
                    f[9 + r * 40 + c] = b - 32;
                }
            }
            Ok(f)
        }
        fn after_store(&mut self) -> Result<Vec<u8>> {
            self.screen()
        }
    }

    fn amp(model: &'static str, release: &'static str) -> Screens {
        let info = vec!["SYSTEM INFO", "", model, release, "Second Series", "", "IN  BAND ANT BNK  CAT   OUT   SWR  TEMP", "1   60m  1   A  BDATA  LOW  --.--  21 C"];
        Screens { info, at: 0, keys: 0 }
    }

    #[test]
    fn a_release_without_a_library_is_still_shown() {
        // A model with no library at all.
        let mut dev = amp("EXPERT 3K-FA", "Rel.17_04_20_F/8m");
        let mut fw = None;
        let v = run(&mut dev, &json!({ "action": "identify" }), &mut fw, |_, _, _| {});
        assert_eq!(v["ok"], true, "{v}");
        assert_eq!(v["info"], json!({ "firmware": "17_04_20_F/8m", "model": "EXPERT 3K-FA", "series": "Second Series", "ip": null }));
        assert_eq!((dev.at, dev.keys), (0, 3), "back on the home screen");
        // Its settings stay closed, and what was read is kept.
        for action in ["read", "readAll", "apply", "applyCat", "restoreAll"] {
            let v = run(&mut dev, &json!({ "action": action }), &mut fw, |_, _, _| {});
            assert_eq!((v["ok"].as_bool(), v["kind"].as_str()), (Some(false), Some("conflict")), "{action}: {v}");
            assert!(v["error"].as_str().unwrap().contains("17_04_20_F/8m on the 3K-FA is not in the settings library"), "{v}");
            assert_eq!(fw.as_ref().unwrap().firmware, "17_04_20_F/8m");
        }
    }

    #[test]
    fn identify_exact_and_nearest_libraries() {
        // As a user's 1.5K-FA shows it (26 Dec 2026).
        let mut dev = amp("EXPERT 1.5K-FA", "Rel.17_04_20_E/8m");
        let mut fw = None;
        for _ in 0..2 {
            let v = run(&mut dev, &json!({ "action": "identify" }), &mut fw, |_, _, _| {});
            assert_eq!((v["ok"].as_bool(), v["build"].as_u64(), v["firmware"].as_str()), (Some(true), Some(29), Some("17_04_20_E")), "{v}");
            assert!(v["nearest"].is_null(), "exact library: {v}");
            assert_eq!(v["info"]["firmware"], "17_04_20_E");
        }
        assert_eq!(dev.keys, 3, "the second one is from memory");
        // Newer than any built in: the menus are a guess, and the answer says so.
        let v = run(&mut amp("EXPERT 1.5K-FA", "Rel.01_01_27_A_V3"), &json!({ "action": "identify" }), &mut None, |_, _, _| {});
        assert_eq!((v["ok"].as_bool(), v["nearest"].as_str(), v["tested"].as_bool()), (Some(true), Some("08_06_26_A_V3"), Some(false)), "{v}");
        let v = run(&mut amp("EXPERT 1.5K TAURUS", "Rel.01_01_27_A_T"), &json!({ "action": "identify" }), &mut None, |_, _, _| {});
        assert_eq!((v["ok"].as_bool(), v["model"].as_str(), v["nearest"].as_str()), (Some(true), Some("1.5K-FA Taurus"), Some("08_06_26_A_T")), "{v}");
        // Once it passed the test it is like any other.
        let ask = |safe: bool| json!({ "action": "identify", "tested": [{ "model": "1.5K-FA", "firmware": "01_01_27_A_V3", "menus": "08_06_26_A_V3", "safe": safe }] });
        let v = run(&mut amp("EXPERT 1.5K-FA", "Rel.01_01_27_A_V3"), &ask(true), &mut None, |_, _, _| {});
        assert!(v["ok"] == true && v["nearest"].is_null(), "{v}");
        let v = run(&mut amp("EXPERT 1.5K-FA", "Rel.01_01_27_A_V3"), &ask(false), &mut None, |_, _, _| {});
        assert!(v["nearest"] == "08_06_26_A_V3" && v["tested"] == true, "{v}");
    }

    #[test]
    fn a_known_release_keeps_its_library() {
        let mut dev = amp("EXPERT 1.5K-FA", "Rel.13_05_21_A/8m");
        let v = run(&mut dev, &json!({ "action": "identify" }), &mut None, |_, _, _| {});
        assert_eq!((v["ok"].as_bool(), v["build"].as_u64()), (Some(true), Some(3)), "{v}");
        assert_eq!(v["info"]["firmware"], "13_05_21_A");
    }

    #[test]
    fn no_release_on_the_screen_is_an_error() {
        let mut dev = amp("EXPERT 1.5K-FA", "");
        let mut fw = None;
        let v = run(&mut dev, &json!({ "action": "identify" }), &mut fw, |_, _, _| {});
        assert_eq!(v["ok"], false, "{v}");
        assert!(v["error"].as_str().unwrap().ends_with("on SYSTEM INFO: SYSTEM INFO / EXPERT 1.5K-FA / Second Series"), "status bar left out: {v}");
        assert!(fw.is_none());
    }

    #[test]
    fn releases_as_the_amps_show_them() {
        for (row, want) in [
            ("EXPERT 2K-FA Rel.13_08_20_D/3s", Some("13_08_20_D/3s")),
            ("08_06_26_A_V3", Some("08_06_26_A_V3")),
            ("EXPERT 1.3K-FA Hw:013", None),
            ("IP ADDR: 192.168.1.20", None),
        ] {
            assert_eq!(shown_release(&[row.to_string()]).as_deref(), want, "{row}");
        }
    }
}
