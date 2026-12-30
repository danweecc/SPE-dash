//! Per-firmware menu libraries (core/menu-libs, exported by tools/menu-settings/export_libs.py).
//! A library says what kind each cursor stop is and whether a page keeps edits in scratch memory
//! or changes them live. Positions are never trusted for navigation: the engine walks each page.

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Stop {
    pub pos: [usize; 2],
    pub label: String,
    pub help: String,
    pub kind: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub values: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub to: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mode: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Page {
    pub from: usize,
    pub stops: Vec<Stop>,
    pub mode: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Main {
    pub stops: Vec<Stop>,
}

/// The CAT choices one firmware offers (from the Menu Lab graphs).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CatProfile {
    pub interfaces: Vec<String>,
    pub models: IndexMap<String, Vec<String>>,
    pub rates: Vec<u32>,
    pub option: Option<String>,
    pub choices: Vec<String>,
    pub confirm_none: bool,
    pub civ_max: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Library {
    pub build: usize,
    pub model: String,
    pub firmware: String,
    pub pages: IndexMap<String, Page>,
    pub main: Main,
    pub cat: CatProfile,
    /// Set when the amp's release isn't built in: the release whose menus are used instead.
    #[serde(skip)]
    pub nearest: Option<String>,
    /// With `nearest`: the releases before and after have the same menus, so this one's are taken
    /// to be the same too (Daniel's rule). Otherwise they are a guess until a full read matches.
    #[serde(skip)]
    pub between_equals: bool,
    /// With `nearest`: the compatibility test passed on this release (here or by another user).
    #[serde(skip)]
    pub cleared: bool,
    /// Parts of the menus that differ on this amp (page, or "CAT"), with why. They are left out
    /// of reads and can't be changed.
    #[serde(skip)]
    pub locked: IndexMap<String, String>,
}

macro_rules! libs {
    ($($n:literal),*) => { &[$(include_str!(concat!("../../menu-libs/", $n, ".json"))),*] };
}
const LIBS: &[&str] = libs!("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "44");

/// Releases that aren't built in and passed the compatibility test. The dashboards also fetch this
/// file from GitHub, so a release can be cleared without a new version of SPE Dash.
const CLEARED: &str = include_str!("../../menu-libs/cleared.json");
pub const CLEARED_URL: &str = "https://raw.githubusercontent.com/danweecc/SPE-dash/main/core/menu-libs/cleared.json";

/// One tested release: which release's menus it was tested with, and how it went.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Tested {
    pub model: String,
    pub firmware: String,
    /// The release whose menus were used. Cleared only for these.
    pub menus: String,
    /// Everything matched. Otherwise some parts are locked.
    #[serde(default = "yes")]
    pub safe: bool,
}

fn yes() -> bool {
    true
}

impl Tested {
    pub fn is_for(&self, lib: &Library) -> bool {
        self.model == lib.model && self.firmware == lib.firmware && lib.nearest.as_deref() == Some(self.menus.as_str())
    }
}

impl Library {
    pub fn early_2k(&self) -> bool {
        self.model == "2K-FA" && matches!(self.firmware.as_str(),
            "14_10_11_D" | "12_05_12_G" | "12_05_12_I" | "12_05_12_Jq" |
            "10_11_12_B" | "23_11_12_H" | "19_03_13_R")
    }

    /// The release whose menus are used without knowing that they are right.
    pub fn guess(&self) -> Option<&str> {
        self.nearest.as_deref().filter(|_| !self.between_equals && !self.cleared)
    }
    /// All built-in libraries.
    pub fn all() -> Vec<Library> {
        LIBS.iter().map(|s| serde_json::from_str(s).expect("built-in menu library")).collect()
    }
    /// For a release that isn't built in: the library of the nearest release (by date) for the same
    /// model, under the shown release's name. The Taurus (_T) and V3 releases have menus of their
    /// own, so those only stand in for each other.
    pub fn nearest(model: &str, firmware: &str) -> Option<Library> {
        // SYSTEM INFO says "1.5K-FA", but "1.5K TAURUS" and "1.0K TAURUS" on a Taurus.
        let base = |m: &str| m.split_whitespace().next().unwrap_or("").trim_end_matches("-FA").replace("1.0K", "1K");
        let taurus = |m: &str| m.to_ascii_uppercase().contains("TAURUS");
        let family = |f: &str| if f.ends_with("_T") { 2 } else { f.ends_with("_V3") as u8 };
        let firmware = bare_firmware(firmware).split('/').next().unwrap_or("");
        let day = release_day(firmware)?;
        // Only R is qualified for the new 60 m profile. In particular H is closer
        // to March 2013 in time but still uses the ten-band May 2011 layout.
        let mut near: Vec<(i32, Library)> = Self::all().into_iter()
            .filter(|l| l.build != 44 || firmware == l.firmware)
            .filter(|l| base(&l.model) == base(model) && (!taurus(model) || taurus(&l.model)))
            .filter(|l| taurus(model) || family(&l.firmware) == family(firmware))
            .filter_map(|l| Some((release_day(&l.firmware)? - day, l)))
            .collect();
        near.sort_by_key(|(d, _)| d.abs());
        let menus = |l: &Library| serde_json::to_string(&(&l.pages, &l.main, &l.cat)).ok();
        let before = near.iter().find(|(d, _)| *d <= 0).and_then(|(_, l)| menus(l));
        let after = near.iter().find(|(d, _)| *d >= 0).and_then(|(_, l)| menus(l));
        let between_equals = before.is_some() && before == after;
        let mut lib = near.into_iter().next()?.1;
        lib.between_equals = between_equals;
        lib.nearest = Some(std::mem::replace(&mut lib.firmware, firmware.to_string()));
        let cleared: Vec<Tested> = serde_json::from_str(CLEARED).expect("built-in list of cleared releases");
        lib.cleared = cleared.iter().any(|t| t.safe && t.is_for(&lib));
        Some(lib)
    }
    /// The library for a model and firmware as a snapshot or backup records them, else the nearest.
    pub fn find(model: &str, firmware: &str) -> Option<Library> {
        let want = bare_firmware(firmware);
        Self::all().into_iter().find(|l| l.model == model && l.firmware == want).or_else(|| Self::nearest(model, want))
    }
    /// The library for the SYSTEM INFO screen's rows ("EXPERT 1.5K-FA", "08_06_26_A_T", ...;
    /// the 2K-FA: "EXPERT 2K-FA Rel.08_06_26_A").
    /// The firmware must match a whole word exactly: a prefix match took 08_06_26_A_T (Taurus) and
    /// 08_06_26_A_V3 for the 2K-FA's 08_06_26_A. When two models share a version name, the model
    /// row decides.
    pub fn for_system_info(rows: &[String]) -> Option<Library> {
        // Version names are letters, digits and '_'; anything else separates them. The 2K-FA
        // shows its version on the model row: "EXPERT 2K-FA Rel.08_06_26_A".
        let words: Vec<&str> = rows.iter().flat_map(|r| r.split(|c: char| !(c.is_ascii_alphanumeric() || c == '_'))).collect();
        let model_row = rows.iter().map(|r| r.trim()).find(|r| r.starts_with("EXPERT")).unwrap_or("");
        let shown_model = model_row.trim_start_matches("EXPERT").trim();
        let mut hits: Vec<Library> = Self::all().into_iter().filter(|l| words.contains(&l.firmware.as_str()) || (l.build == 9 && words.contains(&"31_07_18_C") && rows.iter().any(|r| r.contains("31_07_18_C/15s")))).collect();
        if !hits.is_empty() {
            // "1.5K-FA Taurus" -> "1.5K-FA": the screen shows the base model.
            let base = |m: &str| m.split_whitespace().next().unwrap_or("").to_string();
            hits.retain(|l| match shown_model {
                "1.5K TAURUS" => l.model == "1.5K-FA Taurus",
                "1.0K TAURUS" => l.model == "1K Taurus",
                _ => base(&l.model) == base(shown_model),
            });
        }
        if hits.len() == 1 { hits.pop() } else { None }
    }
    pub fn by_build(build: usize) -> Option<Library> {
        Self::all().into_iter().find(|l| l.build == build)
    }
    pub fn stops(&self, page: &str) -> &[Stop] {
        if page == "MAIN" { &self.main.stops } else { &self.pages[page].stops }
    }
}

/// A release's date (dd_mm_yy) as a rough day count, for comparing releases.
fn release_day(firmware: &str) -> Option<i32> {
    let mut n = firmware.split('_').map(|x| x.parse::<i32>().ok());
    let (d, m, y) = (n.next()??, n.next()??, n.next()??);
    Some(y * 372 + m * 31 + d)
}

fn bare_firmware(s: &str) -> &str {
    let s = s.trim();
    [".pk1", ".pk2", ".pk3", ".pk4", ".pk5"].iter().find_map(|x| s.strip_suffix(x)).unwrap_or(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn info(model: &str, fw: &str) -> Vec<String> {
        vec!["              SYSTEM INFO".into(), format!("             EXPERT {model}"), format!("             {fw}"), String::new()]
    }

    #[test]
    fn early_2k_grid_and_fan_profiles() {
        for release in ["14_10_11_D", "12_05_12_G", "12_05_12_I", "12_05_12_Jq",
                        "10_11_12_B", "23_11_12_H", "19_03_13_R"] {
            let l = Library::find("2K-FA", release).unwrap();
            assert!(l.early_2k());
            assert_eq!(l.guess(), None);
            assert_eq!(l.cleared, release != "19_03_13_R");
            let march = release == "19_03_13_R";
            assert_eq!(l.build, if march {44} else {24});
            let stops = l.stops("SET ANTENNA vs. INPUT 1");
            assert_eq!(stops.len(), if march {34} else {31});
            assert_eq!(stops.iter().filter(|s| s.help.ends_with(" ON 60m BAND")).count(), if march {3} else {0});
            let choices = crate::menu::planner::choices(&l);
            assert_eq!(choices["POWER-SUPPLY FAN"]["FAN MODE"], ["Normal", "Quiet"]);
        }
        assert!(!Library::find("2K-FA", "19_03_13_X").unwrap().early_2k());
        assert!(!Library::find("2K-FA", "13_08_20_D").unwrap().early_2k());
    }

    #[test]
    fn every_build_is_found_from_its_own_system_info() {
        for l in Library::all() {
            let shown = l.model.split_whitespace().next().unwrap();
            let got = Library::for_system_info(&info(shown, &l.firmware)).expect(&l.firmware);
            assert_eq!(got.build, l.build, "{} {}", l.model, l.firmware);
        }
    }

    #[test]
    fn taurus_is_not_taken_for_the_2k() {
        let got = Library::for_system_info(&info("1.5K-FA", "08_06_26_A_T")).unwrap();
        assert_eq!(got.model, "1.5K-FA Taurus");
        assert_eq!(Library::for_system_info(&info("2K-FA", "08_06_26_A")).unwrap().model, "2K-FA");
        // As Menu Lab shows the 2K-FA's SYSTEM INFO.
        let two_k: Vec<String> = ["SYSTEM INFO", "EXPERT 2K-FA Rel.08_06_26_A", "CE/FCC COMPLIANT"].map(String::from).to_vec();
        assert_eq!(Library::for_system_info(&two_k).unwrap().build, 5);
    }

    #[test]
    fn unknown_firmware_is_not_matched_by_prefix() {
        assert!(Library::for_system_info(&info("1.5K-FA", "08_06_26_A_T2")).is_none());
        assert!(Library::for_system_info(&info("1.5K-FA", "15_03_25_A_T")).is_none());
    }

    #[test]
    fn previously_surveyed_releases_have_exact_libraries() {
        for (shown, build) in [("17_04_20_E/8m", 29), ("09_04_21_B", 30)] {
            let lib = Library::for_system_info(&info("1.5K-FA", shown)).unwrap();
            assert_eq!(lib.build, build);
            assert!(lib.nearest.is_none());
        }
        for (model, fw, id) in [
            ("1.5K TAURUS", "28_03_25_A_T", 34),
            ("1.5K TAURUS", "29_04_25_A_T", 35),
            ("1.0K TAURUS", "08_06_26_A", 25),
            ("2K-FA", "08_06_26_A", 5),
        ] {
            assert_eq!(Library::for_system_info(&info(model, fw)).unwrap().build, id);
        }
        assert!(Library::for_system_info(&info("1.0K TAURUS", "08_06_26_A_T")).is_none());
    }

    #[test]
    fn an_unlisted_release_uses_the_nearest_menus() {
        for (model, shown, want, sure) in [
            ("1.5K-FA", "01_05_20_A/8m", Some("17_04_20_E"), true),
            ("1.5K-FA", "01_03_21_A", Some("09_04_21_B"), true),
            ("1.5K-FA", "01_09_21_A_V3", Some("28_09_21_A_V3"), false), // not 01_07_21_A: V3 menus differ
            ("1.5K-FA", "01_01_26_A_V3", Some("29_07_25_A_V3"), false), // the CAT choices changed
            ("1.5K-FA", "01_01_27_A_T", Some("08_06_26_A_T"), false),
            ("1.5K TAURUS", "01_01_27_A_T", Some("08_06_26_A_T"), false),
            ("1.5K TAURUS", "01_04_25_A_T", Some("28_03_25_A_T"), true),
            ("1.0K TAURUS", "01_01_27_A", Some("08_06_26_A"), false),
            ("1.3K-FA", "01_01_27_A_V3", Some("08_06_26_A_V3"), false),
            ("2K-FA", "01_01_27_A", Some("08_06_26_A"), false),
            ("2K-FA", "01_01_23_A", Some("13_08_20_D"), true),
            ("2K-FA", "01_01_27_A_V3", None, false),
            ("3K-FA", "01_01_27_A", None, false),
            ("1.5K-FA", "unknown", None, false),
        ] {
            let got = Library::nearest(model, shown);
            assert_eq!(got.as_ref().and_then(|l| l.nearest.as_deref()), want, "{model} {shown}");
            if let Some(l) = got {
                assert_eq!(l.between_equals, sure, "{model} {shown}");
                assert_eq!(l.firmware, shown.split('/').next().unwrap());
            }
        }
        assert!(Library::find("1.5K-FA", "29_07_19_A").unwrap().nearest.is_none());
        assert_eq!(Library::find("1.5K-FA", "17_04_20_E").unwrap().build, 29);
    }

    #[test]
    fn a_test_clears_a_release_only_for_the_menus_it_used() {
        let lib = Library::nearest("1.5K-FA", "01_01_27_A_V3").unwrap();
        assert_eq!(lib.guess(), Some("08_06_26_A_V3"));
        let t: Tested = serde_json::from_str(r#"{"model":"1.5K-FA","firmware":"01_01_27_A_V3","menus":"08_06_26_A_V3"}"#).unwrap();
        assert!(t.safe && t.is_for(&lib));
        assert!(!Tested { menus: "24_01_24_A_V3".into(), ..t.clone() }.is_for(&lib));
        assert!(!Tested { model: "1.3K-FA".into(), ..t }.is_for(&lib));
        // Between two with the same menus, and built in: nothing to test.
        assert_eq!(Library::nearest("1.5K-FA", "17_04_20_E").unwrap().guess(), None);
        assert_eq!(Library::by_build(0).unwrap().guess(), None);
    }

    #[test]
    fn find_uses_the_model() {
        assert_eq!(Library::find("1.5K-FA", "08_06_26_A_V3").unwrap().model, "1.5K-FA");
        assert_eq!(Library::find("1.3K-FA", "08_06_26_A_V3").unwrap().model, "1.3K-FA");
    }
}
