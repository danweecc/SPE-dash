//! Validation of a proposed SET state before any key is pressed (port of planner.py).

use std::collections::{HashMap, HashSet};

use super::library::Library;
use super::screen::squash;
use super::{conflict, Changes, Pages, Result, Values};

pub const FAN: &str = "POWER-SUPPLY FAN";
pub const FAN_MODE: &str = "FAN MODE";
pub const CONFIG: &str = "OTHER SETTINGS";
pub const COMBINER: &str = "COMBINER MODE";
pub const MODES: [&str; 3] = ["REMOTE ANTENNA SWITCH", "SO2R MATRIX ANTENNA SWITCH", COMBINER];

/// Restore order: CONFIG, other settings, tunable antennas, RX antennas, antenna grids.
pub fn phase(page: &str) -> u8 {
    if page == CONFIG {
        0
    } else if page.starts_with("TUNABLE") || page.starts_with("TUNEABLE") {
        2
    } else if page.starts_with("RX-") {
        3
    } else if page.starts_with("SET ANTENNA") {
        4
    } else {
        1
    }
}

/// A stop is identified by its help line (row 6), or its label where the help line is generic.
pub fn stop_key(help: &str, label: &str) -> String {
    let h = squash(help).replace("TUNEABLE", "TUNABLE");
    if !h.is_empty() && !h.contains("SELECT") { h } else { squash(label) }
}

/// "SET 1st ANTENNA ON 160m BAND" -> Some("160m").
pub fn slot_band(key: &str) -> Option<&str> {
    let rest = key.strip_prefix("SET ")?;
    let (ord, rest) = rest.split_once(' ')?;
    if !["1st", "2nd", "3rd"].contains(&ord) {
        return None;
    }
    let band = rest.strip_prefix("ANTENNA ON ")?.strip_suffix(" BAND")?;
    let digits = band.strip_suffix('m')?;
    if digits.is_empty() || !digits.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    Some(band)
}

/// "NO", or a port 1-6 with an optional local-bypass "b".
pub fn is_assignment(v: &str) -> bool {
    if v == "NO" {
        return true;
    }
    let b: Vec<char> = v.chars().collect();
    match b.as_slice() {
        [p] => ('1'..='6').contains(p),
        [p, 'b'] => ('1'..='6').contains(p),
        _ => false,
    }
}

fn enabled_modes(pages: &Pages) -> Vec<&'static str> {
    let empty = Values::new();
    let config = pages.get(CONFIG).and_then(|v| v.as_ref()).unwrap_or(&empty);
    MODES.iter().copied().filter(|k| config.get(*k).map(|v| v == "on").unwrap_or(false)).collect()
}

/// Validate one proposed state, including unchanged slots. `complete`: a full snapshot must have
/// every page and exactly the controls the library expects.
pub fn validate(lib: &Library, pages: &Pages, complete: bool) -> Result<()> {
    let two = lib.model == "2K-FA";
    let enabled = enabled_modes(pages);
    if enabled.len() > 1 {
        return conflict(format!("exclusive CONFIG modes: {}", enabled.join(", ")));
    }
    let ports = if two || !enabled.is_empty() { 6 } else { 4 };
    if complete {
        let have: HashSet<&str> = pages.keys().map(|s| s.as_str()).collect();
        let mut want: HashSet<&str> = lib.pages.keys().map(|s| s.as_str()).collect();
        want.insert("MAIN");
        want.retain(|p| !lib.locked.contains_key(*p));
        if have != want {
            return conflict("incomplete SET snapshot");
        }
    }
    let empty = Values::new();
    let tun = pages
        .iter()
        .find(|(p, _)| phase(p) == 2)
        .and_then(|(_, v)| v.as_ref())
        .unwrap_or(&empty);
    for (page, values) in pages {
        if page != "MAIN" && !lib.pages.contains_key(page) {
            return conflict(format!("unknown page {page}"));
        }
        let mut allowed: HashMap<String, HashSet<String>> = lib
            .stops(page)
            .iter()
            .filter(|st| st.kind == "cycle")
            .map(|st| (stop_key(&st.help, &st.label), st.values.clone().unwrap_or_default().into_iter().collect()))
            .collect();
        if page == FAN && lib.early_2k() {
            allowed.insert(FAN_MODE.into(), ["Normal", "Quiet"].map(String::from).into_iter().collect());
            // Backups made before fan support contained an empty map. Leave it alone.
            if values.as_ref().is_some_and(|m| m.is_empty()) { continue; }
        }
        if phase(page) == 2 {
            for port in 5..=ports {
                allowed.insert(format!("SET ANTENNA {port} AS TUNABLE TYPE"), ["Yes", "No"].iter().map(|s| s.to_string()).collect());
            }
        }
        // Some releases add ports 5-6 to the RX-only page in these modes, the others hide it. On an
        // unlisted release (lib.nearest) either is right: go by whether the amp showed the page.
        let expands = match lib.nearest {
            Some(_) => !two && values.as_ref().is_some_and(|v| !v.is_empty()),
            None => matches!(lib.build, 12..=14 | 20 | 29 | 31..=33 | 37),
        };
        let expanded_rx = expands && phase(page)==3 && !enabled.is_empty();
        if expanded_rx {
            for port in 5..=6 {
                allowed.insert(format!("SET ANTENNA {port} AS RX-ONLY"), ["Yes", "No"].iter().map(|s|s.to_string()).collect());
            }
        }
        let hidden = phase(page) == 3 && !enabled.is_empty() && !two && !expanded_rx;
        if complete {
            if hidden && values.is_some() {
                return conflict("RX ANT must be hidden");
            }
            if !hidden {
                let ok = values.as_ref().map(|v| {
                    v.keys().collect::<HashSet<_>>() == allowed.keys().collect::<HashSet<_>>()
                });
                if ok != Some(true) {
                    return conflict(format!("missing or unexpected fields on {page}"));
                }
            }
        }
        let Some(values) = values.as_ref().filter(|v| !v.is_empty()) else { continue };
        for (key, value) in values {
            if !allowed.contains_key(key) {
                return conflict(format!("unknown setting {key}"));
            }
            if page == CONFIG {
                allowed.insert(key.clone(), ["on", "off"].iter().map(|s| s.to_string()).collect());
            }
            if phase(page) != 4 && !allowed[key].contains(value) {
                return conflict(format!("{value} unavailable for {key}"));
            }
        }
        if phase(page) == 3 {
            if hidden {
                return conflict(format!("RX ANT is hidden by {}", enabled[0]));
            }
            if values.values().filter(|v| *v == "Yes" || *v == "RX Only").count() > 1 {
                return conflict("only one RX-only port is allowed");
            }
        }
        if phase(page) != 4 {
            continue;
        }
        let mut used = HashSet::new();
        for (key, value) in values {
            let Some(band) = slot_band(key).filter(|_| is_assignment(value)) else {
                return conflict(format!("invalid assignment {key}: {value}"));
            };
            if value == "NO" {
                continue;
            }
            let port = &value[..1];
            if port.parse::<usize>().unwrap_or(9) > ports {
                return conflict(format!("ANT{port} unavailable on {page}"));
            }
            if !used.insert((band.to_string(), port.to_string())) {
                return conflict(format!("duplicate ANT{port} on {band}"));
            }
            if value.ends_with('b') && tun.get(&format!("SET ANTENNA {port} AS TUNABLE TYPE")).map(|s| s.as_str()) != Some("No") {
                return conflict(format!("ANT{port} must be non-tunable for bypass"));
            }
        }
    }
    Ok(())
}

/// Validate the state that `changes` would produce from `current` (hidden pages and settings the
/// firmware clears are modelled as the 1.3K/1.5K/2K firmware behaves in Menu Lab).
pub fn proposed(lib: &Library, current: &Pages, changes: &Changes) -> Result<()> {
    let mut pages: Pages = current.iter().map(|(p, v)| (p.clone(), Some(v.clone().unwrap_or_default()))).collect();
    for ((page, key), value) in changes {
        let Some(Some(vals)) = pages.get_mut(page) else {
            return conflict(format!("unknown page {page}"));
        };
        if !vals.contains_key(key) && ![2, 3].contains(&phase(page)) {
            return conflict(format!("unknown setting {key}"));
        }
        vals.insert(key.clone(), value.clone());
    }
    let changed = |p: &str, k: &str| changes.get(&(p.to_string(), k.to_string())).map(|v| v.as_str());
    // Selecting a mode deselects an unrequested previous mode.
    if MODES.iter().any(|k| changed(CONFIG, k) == Some("on")) {
        if let Some(Some(config)) = pages.get_mut(CONFIG) {
            for k in MODES {
                if changed(CONFIG, k).is_none() {
                    config.insert(k.to_string(), "off".into());
                }
            }
        }
    }
    if lib.model != "2K-FA" {
        let enabled = pages
            .get(CONFIG)
            .and_then(|v| v.as_ref())
            .map(|c| c.values().any(|v| v == "on"))
            .unwrap_or(false);
        let names: Vec<String> = pages.keys().cloned().collect();
        for pg in names {
            let touched = changes.keys().any(|c| c.0 == pg);
            if phase(&pg) == 3 && enabled && (lib.nearest.is_some() || !matches!(lib.build, 12..=14 | 20 | 29 | 31..=33 | 37)) && !touched {
                pages.insert(pg.clone(), Some(Values::new()));
            }
            if matches!(phase(&pg), 2 | 3) && !enabled {
                if let Some(Some(vals)) = pages.get_mut(&pg) {
                    vals.retain(|k, _| {
                        !((k.starts_with("SET ANTENNA 5 ") || k.starts_with("SET ANTENNA 6 ")) && changed(&pg, k).is_none())
                    });
                }
            }
        }
    }
    validate(lib, &pages, false)
}

/// The values each cycle stop can take, by page and stop key, from the firmware's library (for
/// editors that have no library of their own, such as the web page). CONFIG pages are on/off and
/// tunable-antenna pages Yes/No; antenna grids are left out (their ports depend on other settings).
pub fn choices(lib: &Library) -> indexmap::IndexMap<String, indexmap::IndexMap<String, Vec<String>>> {
    let mut out = indexmap::IndexMap::new();
    let pages = std::iter::once(("MAIN", &lib.main.stops)).chain(lib.pages.iter().map(|(n, p)| (n.as_str(), &p.stops)));
    for (name, stops) in pages {
        if phase(name) == 4 {
            continue;
        }
        let mut m: indexmap::IndexMap<String, Vec<String>> = indexmap::IndexMap::new();
        for st in stops.iter().filter(|s| s.kind == "cycle") {
            let vals = m.entry(stop_key(&st.help, &st.label)).or_default();
            for v in st.values.clone().unwrap_or_default() {
                let c = super::engine::canon(&v);
                if !vals.contains(&c) {
                    vals.push(c);
                }
            }
        }
        if name == FAN && lib.early_2k() {
            m.insert(FAN_MODE.into(), vec!["Normal".into(), "Quiet".into()]);
        }
        out.insert(name.to_string(), m);
    }
    out
}
