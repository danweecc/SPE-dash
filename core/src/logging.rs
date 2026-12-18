//! Where the amp code's log lines go: set once by the program (spe-server's log file, the app's
//! local log); until then, stdout.

use std::sync::OnceLock;

static LOGGER: OnceLock<fn(&str)> = OnceLock::new();

/// Sends every later log line to `f`. Only the first call counts.
pub fn set_logger(f: fn(&str)) {
    let _ = LOGGER.set(f);
}

pub fn line(msg: &str) {
    match LOGGER.get() {
        Some(f) => f(msg),
        None => println!("{msg}"),
    }
}

#[macro_export]
macro_rules! log {
    ($($t:tt)*) => { $crate::logging::line(&format!($($t)*)) };
}
