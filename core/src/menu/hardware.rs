use super::keys::DISPLAY;
use super::screen::rows;
use super::{conflict, Device, Engine, Library, MenuError, Result};
use serde::{Deserialize, Serialize};

/// Only evidence visible over the remote connection. Never infer a missing series.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct Hardware {
    pub series: Option<u8>,
    pub hardware_code: Option<String>,
    pub bands: Vec<u16>,
    pub release: String,
}

impl Hardware {
    pub fn identify(info: &[String], lib: &Library, grid: &[String]) -> Result<Self> {
        let mut series = None;
        let mut hardware_code = None;
        let mut release = None;
        for line in info {
            let text = line.trim();
            if text.to_ascii_lowercase().contains("series") {
                let number = match text.to_ascii_lowercase().as_str() {
                    "first series" => 1,
                    "second series" => 2,
                    "third series" => 3,
                    _ => return conflict("unrecognised hardware series"),
                };
                if series.replace(number).is_some() {
                    return conflict("ambiguous hardware series");
                }
            }
            if let Some((_, code)) = text.split_once("Hw:") {
                let code = code.trim();
                if code.len() != 3
                    || !code.bytes().all(|c| c.is_ascii_digit())
                    || hardware_code.replace(code.to_owned()).is_some()
                {
                    return conflict("invalid hardware code");
                }
            }
            let token = lib.firmware.trim_end_matches("_15s");
            for word in text.split_whitespace() {
                let word = word.trim_start_matches("Rel.");
                if word.split('/').next() == Some(token)
                    && release.replace(word.to_string()).is_some()
                {
                    return conflict("ambiguous release");
                }
            }
        }
        let release = release.ok_or_else(|| MenuError::Conflict("missing release".into()))?;
        let mut bands = Vec::new();
        for line in grid.iter().skip(1).take(4) {
            for pair in line.split_whitespace().collect::<Vec<_>>().windows(2) {
                if pair[1] == "m:" {
                    bands.push(
                        pair[0]
                            .parse::<u16>()
                            .map_err(|_| MenuError::Conflict("invalid band label".into()))?,
                    );
                }
            }
        }
        bands.sort_unstable();
        let mut expected = vec![6, 10, 12, 15, 17, 20, 30, 40, 80, 160];
        if lib.build != 24 {
            expected.insert(8, 60);
        }
        if lib.firmware.ends_with("_V3") && series.is_none() {
            return conflict("missing V3 hardware series");
        }
        if lib.build == 9 && hardware_code.is_none() {
            return conflict("missing hardware code");
        }
        let four = match lib.build {
            9 | 11 => true,
            12..=14 => bands.contains(&4),
            _ if lib.model == "1.3K-FA" && lib.firmware.ends_with("_V3") => series == Some(1),
            _ => false,
        };
        if four {
            expected.insert(0, 4);
        }
        if bands != expected {
            return conflict("antenna bands disagree with hardware profile");
        }
        Ok(Self {
            series,
            hardware_code,
            bands,
            release,
        })
    }

    pub fn check(&self, saved: Option<&Self>) -> Result<()> {
        match saved {
            Some(other) if other == self => Ok(()),
            Some(_) => {
                conflict("hardware series, code, release or band layout differs from backup")
            }
            None => {
                conflict("backup lacks hardware identification. Read and save a fresh backup first")
            }
        }
    }
}

impl Library {
    /// Include the two extra cursor stops only when observed on the live grid.
    pub fn with_hardware(mut self, hw: Option<&Hardware>) -> Self {
        if hw.is_some_and(|h| h.bands.contains(&4)) && self.model == "1.3K-FA" {
            if let Some((_, grid)) = self
                .pages
                .iter_mut()
                .find(|(name, _)| name.starts_with("SET ANTENNA "))
            {
                if !grid.stops.iter().any(|s| s.help.ends_with("ON 4m BAND")) {
                    let extra: Vec<_> = grid
                        .stops
                        .iter()
                        .filter(|s| s.help.ends_with("ON 6m BAND"))
                        .cloned()
                        .map(|mut s| {
                            s.pos[0] += 1;
                            s.help = s.help.replace("ON 6m BAND", "ON 4m BAND");
                            s
                        })
                        .collect();
                    let idx = grid.stops.len().saturating_sub(1);
                    grid.stops.splice(idx..idx, extra);
                }
            }
        }
        self
    }
}

/// No SAVE, bank switch, INPUT change or configuration edits during identification.
pub fn inspect<D: Device>(dev: &mut D, lib: &Library, info: &[String]) -> Result<Hardware> {
    let grid = lib
        .pages
        .keys()
        .find(|p| p.starts_with("SET ANTENNA "))
        .ok_or_else(|| MenuError::Conflict("missing antenna library".into()))?;
    let mut engine = Engine::new(dev, lib.clone());
    engine.open_page(grid)?;
    let frame = engine.scr()?;
    engine.key(DISPLAY)?;
    engine.go_home()?;
    Hardware::identify(info, lib, &rows(&frame))
}
