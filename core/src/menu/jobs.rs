//! JSON requests for the settings engine, shared by spe-server (POST /api/settings) and the app's
//! local mode. Each request runs to completion on the amp thread; status polling pauses meanwhile.
//!
//! Requests ({"action": ...}):
//! - identify {refresh?}: firmware from SYSTEM INFO, matched to a built-in library
//! - read: the current bank/input's SET pages (+ CAT report and SYSTEM INFO text)
//! - readAll {allowUnlock?}: full backup (CAT both inputs, SET both banks / both 2K inputs)
//! - apply {changes: [[page, stop, value], ...], scope?}: change only these values
//! - restoreAll {backup, allowUnlock?}: bring the amp back to a backup (differences only)

use serde_json::{json, Value};

use super::engine::{Backup, Engine};
use super::keys::CAT;
use super::library::Library;
use super::screen::{cat_error, rows, title};
use super::{Changes, Device, MenuError, Result};

/// Find the firmware on SYSTEM INFO (home -> CAT -> CAT) and its library.
pub fn identify<D: Device>(dev: &mut D) -> Result<(Library, Vec<String>)> {
    let any = Library::by_build(0).expect("built-in library");
    let mut e = Engine::new(dev, any);
    let r = (|| -> Result<(Library, Vec<String>)> {
        e.go_home()?;
        let f = e.key(CAT)?;
        if !title(&f).starts_with("CAT SETTING") {
            e.go_home()?;
            return Err(MenuError::Abort(format!("CAT showed {}, not the CAT report", title(&f))));
        }
        // Second CAT screen: SYSTEM INFO (model, firmware, series, IP). Its title row can carry a
        // warning instead (Menu Lab shows "Calibration Invalidated"), so match on the content.
        let f = e.key(CAT)?;
        let info: Vec<String> = rows(&f).iter().map(|r| r.trim_end().to_string()).collect();
        if title(&f) != "HOME" {
            e.key(CAT)?; // third CAT returns home
        }
        e.go_home()?;
        if !info.iter().any(|r| r.contains("EXPERT")) {
            return Err(MenuError::Abort(format!("expected SYSTEM INFO, got {}", title(&f))));
        }
        match Library::for_system_info(&info) {
            Some(lib) => Ok((lib, info)),
            None => Err(MenuError::Conflict(format!(
                "this firmware is not in the settings library yet (SYSTEM INFO: {})",
                info.iter().map(|s| s.trim()).filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" / ")
            ))),
        }
    })();
    r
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
    if matches!(action, "identify" | "read" | "readAll") {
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
    if matches!(action, "readAll" | "restoreAll" | "apply" | "applyCat") || (action == "identify" && req["refresh"].as_bool().unwrap_or(false)) {
        *firmware = None;
    }
    let lib = match firmware.as_ref().and_then(|f| Library::find(&f.model, &f.firmware)) {
        Some(lib) => lib,
        None => {
            match identify(&mut dev) {
                Ok((lib, info)) => {
                    *firmware = Some(Ident { firmware: lib.firmware.clone(), model: lib.model.clone(), info: info.into_iter().take(6).collect() });
                    lib
                }
                Err(e) if dev.cat => return err(MenuError::CatError(cat_error_during(action, e.msg()))),
                Err(e) => return err(e),
            }
        }
    };
    let head = json!({ "model": lib.model, "firmware": lib.firmware, "build": lib.build });
    let hardware = if matches!(action, "readAll" | "restoreAll" | "apply" | "applyCat") {
        let info = &firmware.as_ref().unwrap().info;
        match super::hardware::inspect(&mut dev, &lib, info) {
            Ok(hw) if !dev.cat => Some(hw),
            Ok(_) => return err(MenuError::CatError(CAT_ERROR_FIRST.into())),
            Err(x) if dev.cat => return err(MenuError::CatError(cat_error_during(action, x.msg()))),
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
    let out: Result<Value> = match action {
        "identify" => Ok(json!({ "info": firmware.as_ref().map(|f| f.json()) })),
        "read" => e.read().map(|s| serde_json::to_value(s).unwrap()),
        // "only": "active" (or a scope name) reads one scope; "cat": false skips the CAT settings.
        "readAll" => e.read_some(allow_unlock, req["only"].as_str(), req["cat"].as_bool().unwrap_or(true)).map(|mut s| {
            s.hardware = hardware.clone();
            let mut v = serde_json::to_value(s).unwrap();
            if req["choices"] == true {
                v["choices"] = serde_json::to_value(super::planner::choices(&e.lib)).unwrap();
                v["catProfile"] = serde_json::to_value(&e.lib.cat).unwrap();
            }
            v
        }),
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
            if let (Some(o), Some(h)) = (v.as_object_mut(), head.as_object()) {
                for (k, x) in h {
                    o.entry(k.clone()).or_insert(x.clone());
                }
                o.insert("ok".into(), json!(true));
            }
            v
        }
        Err(x) if e.dev.cat => err(MenuError::CatError(cat_error_during(action, x.msg()))),
        Err(x) => err(x),
    }
}

