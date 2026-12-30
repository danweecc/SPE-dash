//! CAT settings for both inputs, read and written through the LCD and front-panel keys only (port
//! of tools/menu-settings/cat_settings.py).

use std::collections::HashSet;

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::engine::Engine;
use super::keys::{CAT, DISPLAY, INPUT, LEFT, RIGHT, SET};
use super::library::{CatProfile, Library};
use super::planner::{COMBINER, CONFIG};
use super::screen::{cut, rows, title};
use super::{abort, conflict, Changes, Device, MenuError, Result};

pub const SIDES: [&str; 2] = ["1", "2"];
const MODE_RADIOS: [&str; 4] = ["KENWOOD", "YAESU", "TEN-TEC", "ELECRAFT"];

/// One input's CAT settings: interface, and where it applies model, baud, civ, mode or cable.
pub type CatInput = IndexMap<String, Value>;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CatSnap {
    pub model: String,
    pub firmware: String,
    pub active_input: String,
    pub inputs: IndexMap<String, CatInput>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CatRestored {
    pub changed: Vec<String>,
    pub verified: Vec<String>,
}

fn s(v: &str) -> Value {
    Value::String(v.to_string())
}
fn get<'a>(x: &'a CatInput, k: &str) -> Option<&'a str> {
    x.get(k).and_then(|v| v.as_str())
}

/// Parse the CAT SETTING REPORT (both inputs side by side).
pub fn parse_report(frame: &[u8], profile: &CatProfile) -> Result<IndexMap<String, CatInput>> {
    let t = title(frame);
    if t != "CAT SETTING REPORT" && t != "CAT SETTINGS REPORT" {
        return abort("expected CAT report");
    }
    let lines = rows(frame);
    let mut inputs = IndexMap::new();
    for (n, side) in SIDES.iter().enumerate() {
        let col: Vec<String> = lines[1..5].iter().map(|l| cut(l, 20 * n, 20 * (n + 1)).trim().to_string()).collect();
        let (heading, cat, model, rate) = (&col[0], &col[1], &col[2], &col[3]);
        if heading != &format!("INPUT {side}") || !cat.starts_with("CAT : ") {
            return abort(format!("invalid CAT report column {side}"));
        }
        let radio = cat[6..].trim().to_string();
        let mut x = CatInput::new();
        if rate.is_empty() {
            if radio == "NONE" && model.is_empty() {
                x.insert("interface".into(), s("NONE"));
            } else if radio == "YAESU" && model == "TYPE:" && profile.interfaces.iter().any(|i| i == "BAND DATA") {
                x.insert("interface".into(), s("BAND DATA"));
            } else if radio == "YAESU" && model == "TYPE: BAND-DATA" {
                x.insert("interface".into(), s("YAESU"));
                x.insert("model".into(), s("BAND-DATA"));
            } else {
                return abort(format!("unknown nonserial CAT report: {cat} {model}"));
            }
            inputs.insert(side.to_string(), x);
            continue;
        }
        let baud = rate.strip_prefix("RATE: ").filter(|r| !r.is_empty() && r.chars().all(|c| c.is_ascii_digit()));
        if !model.starts_with("TYPE: ") || baud.is_none() {
            return abort(format!("missing CAT model or baud rate on INPUT {side}"));
        }
        x.insert("interface".into(), s(&radio));
        x.insert("model".into(), s(model[6..].trim()));
        x.insert("baud".into(), Value::from(baud.unwrap().parse::<u64>().unwrap()));
        inputs.insert(side.to_string(), x);
    }
    Ok(inputs)
}

fn civ_ok(v: &str, max: u32) -> bool {
    if v == "DISABLED" {
        return true;
    }
    let b = v.as_bytes();
    b.len() == 3 && b[2] == b'h' && b[..2].iter().all(|c| c.is_ascii_digit() || (b'A'..=b'F').contains(c))
        && u32::from_str_radix(&v[..2], 16).map(|n| n <= max).unwrap_or(false)
}

pub fn validate_cat(lib: &Library, snap: &CatSnap) -> Result<()> {
    let profile = &lib.cat;
    if snap.model != lib.model || snap.firmware != lib.firmware {
        return conflict("wrong CAT model or firmware");
    }
    if !SIDES.contains(&snap.active_input.as_str())
        || snap.inputs.keys().map(|k| k.as_str()).collect::<HashSet<_>>() != SIDES.iter().copied().collect()
    {
        return conflict("expected CAT settings for both inputs");
    }
    for (side, x) in &snap.inputs {
        let radio = get(x, "interface").unwrap_or("");
        if !profile.interfaces.iter().any(|i| i == radio) {
            return conflict(format!("unknown interface on INPUT {side}: {radio}"));
        }
        let mut fields: HashSet<&str> = ["interface"].into_iter().collect();
        if radio != "NONE" && radio != "BAND DATA" {
            fields.insert("model");
            let model = get(x, "model").unwrap_or("");
            let ok = match profile.models.get(radio) {
                Some(list) => list.iter().any(|m| m == model),
                None => model == "ALL",
            };
            if !ok {
                return conflict(format!("invalid {radio} model {model}"));
            }
            if model != "BAND-DATA" {
                fields.insert("baud");
                let baud = x.get("baud").and_then(|v| v.as_u64());
                if !baud.map(|b| profile.rates.contains(&(b as u32))).unwrap_or(false) {
                    return conflict(format!("invalid CAT baud on INPUT {side}"));
                }
                if MODE_RADIOS.contains(&radio) {
                    if let Some(option) = &profile.option {
                        fields.insert(option.as_str());
                        if !get(x, option).map(|v| profile.choices.iter().any(|c| c == v)).unwrap_or(false) {
                            return conflict(format!("invalid CAT {option} on INPUT {side}"));
                        }
                    }
                }
            }
            if radio == "ICOM" && profile.civ_max > 0 {
                fields.insert("civ");
                if !get(x, "civ").map(|v| civ_ok(v, profile.civ_max)).unwrap_or(false) {
                    return conflict(format!("invalid CI-V address on INPUT {side}"));
                }
            }
        }
        let have: HashSet<&str> = x.keys().map(|k| k.as_str()).collect();
        if have != fields {
            return conflict(format!("wrong CAT fields on INPUT {side}"));
        }
    }
    Ok(())
}

fn expect<D: Device>(e: &mut Engine<D>, heading: &str) -> Result<()> {
    let t = title(&e.scr()?);
    if t != heading {
        return abort(format!("expected {heading}, got {t}"));
    }
    Ok(())
}

/// Read which INPUT is active (and switch to `side` if given). Leaves the amp home unless `stay`.
pub fn select<D: Device>(e: &mut Engine<D>, side: Option<&str>, stay: bool) -> Result<String> {
    e.go_home()?;
    e.key(SET)?;
    let t = title(&e.scr()?);
    let Some(mut actual) = t.strip_prefix("SETUP OPTIONS vs. INPUT ").filter(|x| *x == "1" || *x == "2").map(|x| x.to_string()) else {
        return abort("cannot identify INPUT");
    };
    if let Some(side) = side {
        if actual != side {
            e.key(DISPLAY)?;
            expect(e, "HOME")?;
            e.key(INPUT)?;
            e.key(SET)?;
            expect(e, &format!("SETUP OPTIONS vs. INPUT {side}"))?;
            actual = side.to_string();
        }
    }
    if e.two {
        e.scope = Some(actual.clone());
    }
    if !stay {
        e.key(DISPLAY)?;
        expect(e, "HOME")?;
    }
    Ok(actual)
}

fn choose<D: Device>(e: &mut Engine<D>, heading: &str, label: &str) -> Result<()> {
    let mut seen = HashSet::new();
    for _ in 0..40 {
        expect(e, heading)?;
        let current = e.here()?.0 .2;
        if current == label {
            e.key(SET)?;
            return Ok(());
        }
        if !seen.insert(current) {
            break;
        }
        e.key(RIGHT)?;
    }
    abort(format!("{label} missing from {heading}"))
}

fn enter<D: Device>(e: &mut Engine<D>, side: &str, x: &CatInput) -> Result<()> {
    select(e, Some(side), true)?;
    choose(e, &format!("SETUP OPTIONS vs. INPUT {side}"), "CAT")?;
    let radio = get(x, "interface").unwrap_or("").to_string();
    choose(e, &format!("SET CAT INTERFACE ON INPUT {side}"), &radio)?;
    if e.lib.cat.models.contains_key(&radio) {
        let model = get(x, "model").unwrap_or("").to_string();
        choose(e, &format!("SET {radio} MODEL ON INPUT {side}"), &model)?;
    }
    Ok(())
}

fn address<D: Device>(e: &mut Engine<D>, side: &str) -> Result<String> {
    expect(e, &format!("SET CIV ADDRESS ON INPUT {side}"))?;
    let line = rows(&e.scr()?)[3].trim().to_string();
    if let Some(rest) = line.strip_prefix("CI-V ADDRESS:") {
        let v = rest.trim();
        if v == "DISABLED" || civ_ok(v, 0xFF) {
            return Ok(v.to_string());
        }
    }
    abort("unexpected CI-V display")
}

fn option<D: Device>(e: &mut Engine<D>, side: &str) -> Result<String> {
    let name = e.lib.cat.option.clone().unwrap_or_default();
    let heading = if name == "mode" { format!("CAT MODE ON INPUT {side}") } else { format!("CAT CABLE TYPE INPUT {side}") };
    expect(e, &heading)?;
    let prefix = format!("CAT {}:", name.to_uppercase());
    for line in &rows(&e.scr()?)[1..5] {
        if line.trim().starts_with(&prefix) {
            let value = line.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if e.lib.cat.choices.iter().any(|c| c == value) {
                return Ok(value.to_string());
            }
        }
    }
    abort("unrecognized CAT option")
}

/// Read both inputs: the CAT report, plus the CI-V and mode/cable previews where they apply.
/// Only branches whose next screen is a preview are entered (SET in the address editor commits).
pub fn read<D: Device>(e: &mut Engine<D>) -> Result<CatSnap> {
    let active = select(e, None, false)?;
    let f = e.key(CAT)?;
    let mut inputs = parse_report(&f, &e.lib.cat)?;
    e.key(CAT)?;
    e.key(CAT)?;
    expect(e, "HOME")?;
    let sides: Vec<String> = inputs.keys().cloned().collect();
    let mut entered = false;
    for side in sides {
        let x = inputs[&side].clone();
        let radio = get(&x, "interface").unwrap_or("").to_string();
        let civ = radio == "ICOM" && e.lib.cat.civ_max > 0;
        let opt = if MODE_RADIOS.contains(&radio.as_str()) && x.contains_key("baud") { e.lib.cat.option.clone() } else { None };
        if !(civ || opt.is_some()) {
            continue;
        }
        enter(e, &side, &x)?;
        entered = true;
        if civ {
            let v = address(e, &side)?;
            inputs[&side].insert("civ".into(), s(&v));
        }
        if let Some(o) = opt {
            let v = option(e, &side)?;
            inputs[&side].insert(o, s(&v));
        }
        e.key(DISPLAY)?;
        expect(e, "HOME")?;
    }
    // Opening an input's CAT pages selects that input: go back to the one that was active.
    if entered {
        select(e, Some(&active), false)?;
    }
    let snap = CatSnap { model: e.lib.model.clone(), firmware: e.lib.firmware.clone(), active_input: active, inputs };
    validate_cat(&e.lib, &snap)?;
    Ok(snap)
}

/// Check a target before any write. An unset CI-V address (00h) cannot be dialled back.
pub fn preflight<D: Device>(e: &mut Engine<D>, snap: &CatSnap) -> Result<()> {
    validate_cat(&e.lib, snap)?;
    let zeros: Vec<String> = snap.inputs.iter().filter(|(_, x)| get(x, "civ") == Some("00h")).map(|(k, _)| k.clone()).collect();
    if !zeros.is_empty() {
        let active = select(e, None, false)?;
        for side in zeros {
            let mut icom = CatInput::new();
            icom.insert("interface".into(), s("ICOM"));
            enter(e, &side, &icom)?;
            let observed = address(e, &side)?;
            e.key(DISPLAY)?;
            if observed != "00h" {
                select(e, Some(&active), false)?;
                return conflict(format!("INPUT {side}: 00h cannot be restored from {observed}"));
            }
        }
        select(e, Some(&active), false)?;
    }
    Ok(())
}

fn set_address<D: Device>(e: &mut Engine<D>, side: &str, target: &str) -> Result<()> {
    let current = address(e, side)?;
    if current != target {
        if target == "00h" {
            return conflict("00h is not selectable");
        }
        e.key(INPUT)?;
        if address(e, side)? != "DISABLED" {
            return abort("INPUT did not disable CI-V");
        }
        if target != "DISABLED" {
            let limit = e.lib.cat.civ_max;
            let number = u32::from_str_radix(&target[..2], 16).unwrap_or(0);
            let backwards = number > limit + 1 - number;
            let steps = if backwards { limit + 1 - number } else { number };
            for j in 1..=steps {
                e.key(if backwards { LEFT } else { RIGHT })?;
                let want = format!("{:02X}h", if backwards { limit + 1 - j } else { j });
                if address(e, side)? != want {
                    return abort("CI-V step failed");
                }
            }
        }
    }
    if address(e, side)? != target {
        return abort("wrong CI-V preview");
    }
    e.key(SET)?;
    Ok(())
}

fn write<D: Device>(e: &mut Engine<D>, side: &str, x: &CatInput) -> Result<()> {
    enter(e, side, x)?;
    let radio = get(x, "interface").unwrap_or("").to_string();
    let confirm_none = e.lib.cat.confirm_none;
    if radio == "NONE" && confirm_none {
        if !title(&e.scr()?).contains("'NONE' IS SELECTED") || e.here()?.0 .2 != "NO [*]" {
            return abort("unexpected NONE confirmation");
        }
        e.key(RIGHT)?;
        if e.here()?.0 .2 != "YES [ ]" {
            return abort("expected YES");
        }
        e.key(SET)?;
        if e.here()?.0 .2 != "YES [*]" {
            return abort("YES not selected");
        }
        e.key(RIGHT)?;
        if e.here()?.0 .2 != "SAVE" {
            return abort("expected SAVE");
        }
        e.key(SET)?;
    }
    if let Some(civ) = get(x, "civ") {
        set_address(e, side, civ)?;
    }
    if let Some(opt) = e.lib.cat.option.clone() {
        if let Some(want) = get(x, &opt) {
            if option(e, side)? != want {
                e.key(RIGHT)?;
                if e.here()?.0 .2 != format!("CAT {}:", opt.to_uppercase()) {
                    return abort("wrong mode focus");
                }
                e.key(SET)?;
                if option(e, side)? != want {
                    return abort("mode change failed");
                }
                e.key(RIGHT)?;
            }
            if e.here()?.0 .2 != "SAVE" {
                return abort("mode SAVE not selected");
            }
            e.key(SET)?;
        }
    }
    if let Some(baud) = x.get("baud").and_then(|v| v.as_u64()) {
        let heading = format!("SET CAT BAUD-RATE ON INPUT {side}");
        expect(e, &heading)?;
        let screen = rows(&e.scr()?);
        if cut(&screen[1], 0, 20).trim() != format!("CAT : {radio}") {
            return abort("different interface on the CAT rate page");
        }
        if let Some(civ) = get(x, "civ") {
            if cut(&screen[3], 0, 20).trim() != format!("ADDRESS: {civ}") {
                return abort("CI-V confirmation mismatch before baud save");
            }
        }
        choose(e, &heading, &baud.to_string())?;
    }
    let f = e.scr()?;
    if rows(&f).concat().contains("STORING DATA") {
        e.go_home()?;
    } else if e.lib.early_2k() && title(&f) == "HOME" {
        // The 2K can finish the save between LCD polls. Require a settled
        // home screen here and the exact per-input CAT readback in restore().
        e.dev.after_store()?;
        expect(e, "HOME")?;
    } else if radio == "NONE" && confirm_none && title(&f) == "HOME" {
        // Confirm NONE returns directly home; a following report can show stale labels until the
        // save has been reloaded.
        e.dev.after_store()?;
        expect(e, "HOME")?;
    } else {
        return abort("CAT save did not finish");
    }
    Ok(())
}

pub fn restore<D: Device>(e: &mut Engine<D>, snap: &CatSnap, allow_unlock: bool) -> Result<CatRestored> {
    preflight(e, snap)?;
    let current = read(e)?;
    let changed: Vec<String> = SIDES.iter().filter(|sd| snap.inputs[**sd] != current.inputs[**sd]).map(|x| x.to_string()).collect();
    let locked = e.two && e.combiner()?;
    if locked && snap.active_input == "2" {
        return conflict("INPUT 2 cannot remain active with COMBINER");
    }
    let unlock = locked && changed.iter().any(|x| x == "2");
    let mut one = Changes::new();
    if unlock {
        if !allow_unlock {
            return conflict("temporarily disabling COMBINER requires allow_unlock");
        }
        one.insert((CONFIG.into(), COMBINER.into()), "off".into());
        e.apply_raw(&one)?;
        if e.combiner()? {
            return abort("COMBINER still active");
        }
    }
    let body = (|| -> Result<()> {
        for side in &changed {
            write(e, side, &snap.inputs[side])?;
            if read(e)?.inputs[side] != snap.inputs[side] {
                return abort(format!("CAT readback failed on INPUT {side}"));
            }
        }
        select(e, Some(&snap.active_input), false)?;
        if &read(e)? != snap {
            return abort("CAT verification failed after restore");
        }
        Ok(())
    })();
    if unlock {
        e.select_scope("1")?;
        one.insert((CONFIG.into(), COMBINER.into()), "on".into());
        e.apply_raw(&one)?;
        if !e.combiner()? {
            return abort("COMBINER failed to relock");
        }
    }
    body?;
    Ok(CatRestored { changed, verified: SIDES.iter().map(|x| x.to_string()).collect() })
}

impl From<serde_json::Error> for MenuError {
    fn from(e: serde_json::Error) -> Self {
        MenuError::Abort(format!("json: {e}"))
    }
}

/// The CI-V addresses an ICOM input can take: DISABLED, then 00h up to the firmware's maximum.
pub fn civ_choices(profile: &CatProfile) -> Vec<String> {
    std::iter::once("DISABLED".to_string()).chain((0..=profile.civ_max).map(|n| format!("{n:02X}h"))).collect()
}

/// The models an interface offers (ALL where the firmware lists none).
pub fn model_choices(profile: &CatProfile, interface: &str) -> Vec<String> {
    match interface {
        "NONE" | "BAND DATA" => vec![],
        _ => profile.models.get(interface).cloned().unwrap_or_else(|| vec!["ALL".into()]),
    }
}

/// An edited input made valid for validate_cat: exactly the fields its interface needs, keeping
/// the edited values where they are allowed and filling the rest with the first choice (the
/// previous baud rate is kept across an interface change).
pub fn normalize(profile: &CatProfile, x: &CatInput) -> CatInput {
    let radio = get(x, "interface").unwrap_or("NONE").to_string();
    let mut out = CatInput::new();
    out.insert("interface".into(), s(&radio));
    let models = model_choices(profile, &radio);
    if models.is_empty() {
        return out;
    }
    let model = get(x, "model").filter(|m| models.iter().any(|c| c == m)).unwrap_or(&models[0]).to_string();
    out.insert("model".into(), s(&model));
    if model != "BAND-DATA" {
        let baud = x.get("baud").and_then(|v| v.as_u64()).filter(|b| profile.rates.contains(&(*b as u32)));
        out.insert("baud".into(), Value::from(baud.unwrap_or(*profile.rates.last().unwrap_or(&9600) as u64)));
        if MODE_RADIOS.contains(&radio.as_str()) {
            if let (Some(option), Some(first)) = (&profile.option, profile.choices.first()) {
                let v = get(x, option).filter(|v| profile.choices.iter().any(|c| c == v)).unwrap_or(first).to_string();
                out.insert(option.clone(), s(&v));
            }
        }
    }
    if radio == "ICOM" && profile.civ_max > 0 {
        let v = get(x, "civ").filter(|v| civ_ok(v, profile.civ_max)).unwrap_or("DISABLED").to_string();
        out.insert("civ".into(), s(&v));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalize_gives_each_interface_its_fields() {
        let lib = Library::by_build(0).unwrap();
        let p = &lib.cat;
        let mut x = CatInput::new();
        x.insert("interface".into(), s("KENWOOD"));
        x.insert("model".into(), s("FT897"));
        x.insert("baud".into(), Value::from(9600));
        x.insert("civ".into(), s("5Eh"));
        let n = normalize(p, &x);
        assert_eq!(serde_json::to_value(&n).unwrap(), serde_json::json!({"interface": "KENWOOD", "model": "ALL", "baud": 9600}));
        x.insert("interface".into(), s("ICOM"));
        let n = normalize(p, &x);
        assert_eq!(n["civ"], "5Eh");
        x.insert("interface".into(), s("NONE"));
        assert_eq!(normalize(p, &x).len(), 1);
        assert_eq!(civ_choices(p).len(), p.civ_max as usize + 2);
    }
}
