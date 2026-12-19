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
const LIBS: &[&str] = libs!("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10");

impl Library {
    /// All built-in libraries.
    pub fn all() -> Vec<Library> {
        LIBS.iter().map(|s| serde_json::from_str(s).expect("built-in menu library")).collect()
    }
    /// The library for a firmware version as SYSTEM INFO shows it, e.g. "09_11_21_B_V3".
    pub fn for_firmware(firmware: &str) -> Option<Library> {
        let want = firmware.trim().trim_end_matches(".pk1").trim_end_matches(".pk2").trim_end_matches(".pk3").trim_end_matches(".pk4");
        Self::all().into_iter().find(|l| l.firmware == want)
    }
    pub fn by_build(build: usize) -> Option<Library> {
        Self::all().into_iter().find(|l| l.build == build)
    }
    pub fn stops(&self, page: &str) -> &[Stop] {
        if page == "MAIN" { &self.main.stops } else { &self.pages[page].stops }
    }
}
