//! Read, back up, change and restore the amp's SET and CAT settings by pressing front-panel keys
//! and reading the LCD after every key. A Rust port of tools/menu-settings (engine.py, planner.py,
//! cat_settings.py), checked against SPE Menu Lab with the same tests.
//!
//! Nothing here sends a key the planner has not validated, and nothing uses OFF (which saves
//! pending edits) or the keys that reset, erase or update the amp.

pub mod cat;
pub mod engine;
pub mod jobs;
pub mod hardware;
pub mod library;
pub mod planner;
pub mod screen;

use indexmap::IndexMap;

pub use engine::Engine;
pub use library::Library;

/// Front-panel key codes used by the engine. Anything else is refused by `Device` users.
pub mod keys {
    pub const INPUT: u8 = 0x01;
    pub const TUNE: u8 = 0x09;
    pub const DISPLAY: u8 = 0x0C;
    pub const CAT: u8 = 0x0E;
    pub const LEFT: u8 = 0x0F;
    pub const RIGHT: u8 = 0x10;
    pub const SET: u8 = 0x11;
    /// The only keys the engine ever presses.
    pub const ALLOWED: &[u8] = &[INPUT, TUNE, DISPLAY, CAT, LEFT, RIGHT, SET];
}

/// Values of one page: stop key (its help line) -> value text. `None` = the page cannot be opened
/// now (hidden by another setting); an empty map = nothing known.
pub type Values = IndexMap<String, String>;
pub type Pages = IndexMap<String, Option<Values>>;
/// Requested changes: (page, stop key) -> value, in the order given.
pub type Changes = IndexMap<(String, String), String>;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum MenuError {
    /// Stop: something unexpected on screen. Pages saved before this point stay saved.
    Abort(String),
    /// The target is impossible on this amp (refused before any key where it can be predicted).
    Conflict(String),
    /// A value is not offered by this stop right now.
    NotOffered(String),
    /// A page cannot be opened right now (switched off by another setting).
    Unavailable(String),
    /// The amp showed CAT ERROR (before the job, or part way through it, which drops the amp to
    /// its home screen). Try again once the error has cleared.
    CatError(String),
}

impl MenuError {
    pub fn msg(&self) -> &str {
        match self {
            MenuError::Abort(m) | MenuError::Conflict(m) | MenuError::NotOffered(m) | MenuError::Unavailable(m) | MenuError::CatError(m) => m,
        }
    }
    pub fn is_conflict(&self) -> bool {
        matches!(self, MenuError::Conflict(_))
    }
}

impl std::fmt::Display for MenuError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let kind = match self {
            MenuError::Abort(_) => "abort",
            MenuError::Conflict(_) => "conflict",
            MenuError::NotOffered(_) => "not offered",
            MenuError::Unavailable(_) => "unavailable",
            MenuError::CatError(_) => "CAT error",
        };
        write!(f, "{kind}: {}", self.msg())
    }
}
impl std::error::Error for MenuError {}

pub type Result<T> = std::result::Result<T, MenuError>;

pub(crate) fn abort<T>(m: impl Into<String>) -> Result<T> {
    Err(MenuError::Abort(m.into()))
}
pub(crate) fn conflict<T>(m: impl Into<String>) -> Result<T> {
    Err(MenuError::Conflict(m.into()))
}

/// Something that can press a key and show the LCD: the amp link, or Menu Lab in tests.
pub trait Device {
    /// Press one key and return the settled frame afterwards.
    fn press(&mut self, key: u8) -> Result<Vec<u8>>;
    /// The current frame (the last one, or a fresh poll).
    fn screen(&mut self) -> Result<Vec<u8>>;
    /// Called while the LCD shows STORING DATA: wait until the save has finished.
    fn after_store(&mut self) -> Result<Vec<u8>>;
}

impl<D: Device + ?Sized> Device for &mut D {
    fn press(&mut self, key: u8) -> Result<Vec<u8>> {
        (**self).press(key)
    }
    fn screen(&mut self) -> Result<Vec<u8>> {
        (**self).screen()
    }
    fn after_store(&mut self) -> Result<Vec<u8>> {
        (**self).after_store()
    }
}
