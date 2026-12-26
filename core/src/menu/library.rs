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
}

macro_rules! libs {
    ($($n:literal),*) => { &[$(include_str!(concat!("../../menu-libs/", $n, ".json"))),*] };
}
const LIBS: &[&str] = libs!("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24");

/// Releases whose firmware we don't have, with the build whose library they use: (model, firmware,
/// build). The 1.5K-FA's menus are the same in July 2019 (build 20) and May 2021 (build 3), so
/// April 2020 is taken to match. Those two differ only with a CONFIG mode on: the RX-only page
/// grows in 2019 and is hidden in 2021. Which one 2020 does is unknown; a page that isn't as
/// expected stops the job.
const SAME_MENUS: &[(&str, &str, usize)] = &[("1.5K-FA", "17_04_20_E", 20)];

impl Library {
    /// All built-in libraries, then the releases that share one (SAME_MENUS).
    pub fn all() -> Vec<Library> {
        let mut all: Vec<Library> = LIBS.iter().map(|s| serde_json::from_str(s).expect("built-in menu library")).collect();
        for (model, firmware, build) in SAME_MENUS {
            let mut lib = all.iter().find(|l| l.build == *build).expect("built-in menu library").clone();
            assert_eq!(lib.model, *model);
            lib.firmware = firmware.to_string();
            all.push(lib);
        }
        all
    }
    /// The library for a model and firmware as a snapshot or backup records them.
    pub fn find(model: &str, firmware: &str) -> Option<Library> {
        let want = bare_firmware(firmware);
        Self::all().into_iter().find(|l| l.model == model && l.firmware == want)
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
            hits.retain(|l| base(&l.model) == base(shown_model));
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

fn bare_firmware(s: &str) -> &str {
    let s = s.trim();
    [".pk1", ".pk2", ".pk3", ".pk4"].iter().find_map(|x| s.strip_suffix(x)).unwrap_or(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn info(model: &str, fw: &str) -> Vec<String> {
        vec!["              SYSTEM INFO".into(), format!("             EXPERT {model}"), format!("             {fw}"), String::new()]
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
    fn a_release_between_two_equal_ones_uses_their_menus() {
        let lib = |b| Library::by_build(b).unwrap();
        let menus = |l: &Library| serde_json::to_string(&(&l.pages, &l.main, &l.cat)).unwrap();
        assert_eq!(menus(&lib(20)), menus(&lib(3)));
        assert_eq!(lib(20).firmware, "29_07_19_A");
        // As a user's amp shows it.
        let got = Library::for_system_info(&["SYSTEM INFO", "EXPERT 1.5K-FA", "Rel.17_04_20_E/8m", "Second Series"].map(String::from)).unwrap();
        assert_eq!((got.build, got.firmware.as_str()), (20, "17_04_20_E"));
        assert_eq!(menus(&got), menus(&lib(20)));
        assert!(Library::find("1.5K-FA", "17_04_20_E").is_some());
        assert!(Library::find("1.3K-FA", "17_04_20_E").is_none());
    }

    #[test]
    fn find_uses_the_model() {
        assert_eq!(Library::find("1.5K-FA", "08_06_26_A_V3").unwrap().model, "1.5K-FA");
        assert_eq!(Library::find("1.3K-FA", "08_06_26_A_V3").unwrap().model, "1.3K-FA");
    }
}
