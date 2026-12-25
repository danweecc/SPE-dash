//! spe-server: the SPE Expert amplifier dashboard server, as one program.
//! Owns the amp's serial port, polls it, and serves the dashboard: the web page (built in),
//! a WebSocket (/ws) that pushes status changes and takes key presses, and a small HTTP API.
//! Settings: config.json next to the program (see config.rs, or run with --help).

mod cli;
mod web;

use spe_core::config;

use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};

// ---------- log: "HH:MM:SS.mmm message" (UTC) to the console and the log file ----------
static LOG_FILE: OnceLock<Mutex<Option<std::fs::File>>> = OnceLock::new();

pub fn log_line(msg: &str) {
    let ms = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or(0);
    let t = (ms % 86_400_000) as u64;
    let line = format!("{:02}:{:02}:{:02}.{:03} {msg}", t / 3_600_000, t / 60_000 % 60, t / 1000 % 60, t % 1000);
    // Ignore errors: run as a boot task there may be no console.
    let _ = writeln!(std::io::stdout(), "{line}");
    if let Some(f) = LOG_FILE.get() {
        if let Some(f) = f.lock().unwrap().as_mut() {
            let _ = writeln!(f, "{line}");
        }
    }
}

#[macro_export]
macro_rules! log {
    ($($t:tt)*) => { $crate::log_line(&format!($($t)*)) };
}

/// Opens the log file, keeping the previous run's as <name>.old.<ext>.
fn open_log(path: &Path) {
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    if path.exists() {
        let stem = path.file_stem().and_then(|s| s.to_str()).unwrap_or("server");
        let old = match path.extension().and_then(|e| e.to_str()) {
            Some(ext) => path.with_file_name(format!("{stem}.old.{ext}")),
            None => path.with_file_name(format!("{stem}.old")),
        };
        let _ = std::fs::rename(path, old);
    }
    let f = std::fs::OpenOptions::new().create(true).append(true).open(path).ok();
    if f.is_none() {
        eprintln!("cannot write the log file {}", path.display());
    }
    let _ = LOG_FILE.set(Mutex::new(f));
}

fn list_ports() {
    match spe_core::ports::list(None) {
        Ok(l) => {
            if l.ports.is_empty() {
                println!("no serial ports or FTDI devices found");
            }
            for p in l.ports {
                println!("{:<24} {}", p.path, p.label);
            }
            if let Some(n) = l.note {
                println!("{n}");
            }
        }
        Err(e) => println!("cannot list serial ports: {e}"),
    }
}

fn main() {
    let cli = match cli::parse_args(std::env::args().skip(1)) {
        Ok(c) => c,
        Err(msg) => {
            println!("{msg}");
            std::process::exit(if msg.starts_with("unknown") || msg.contains("needs") || msg.contains("must") { 2 } else { 0 });
        }
    };
    if cli.list_ports {
        return list_ports();
    }
    let cfg_path: PathBuf = cli.config.clone().unwrap_or_else(cli::default_path);
    let mut cfg_path = std::path::absolute(&cfg_path).unwrap_or(cfg_path);
    if cli.demo {
        cfg_path = cfg_path.with_file_name("demo").join("config.json");
    }
    let (mut cfg, note) = match config::load(&cfg_path) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(1);
        }
    };
    if let Some(p) = cli.port {
        cfg.http_port = p;
    }
    if let Some(h) = cli.host {
        cfg.http_host = h;
    }
    if let Some(s) = cli.serial {
        cfg.serial_port = s;
    }
    if cli.demo {
        cfg.serial_port = "SIM".into();
        cfg.amp_protocol = "fa".into();
        cfg.port_released = false;
    }
    if cli.save {
        // For installers: a complete settings file with every key, keeping existing values.
        match config::write_json(&cfg_path, &serde_json::to_value(&cfg).unwrap()) {
            Ok(()) => println!("saved {}", cfg_path.display()),
            Err(e) => {
                eprintln!("{e}");
                std::process::exit(1);
            }
        }
        return;
    }
    let dir = cfg_path.parent().map(Path::to_path_buf).unwrap_or_default();
    if !cfg.log_file.is_empty() {
        open_log(&dir.join(&cfg.log_file));
    }
    spe_core::logging::set_logger(log_line);
    log!("spe-server {} (built {}): {note}", env!("CARGO_PKG_VERSION"), env!("BUILD_DATE"));

    let rt = tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build().expect("runtime");
    if let Err(e) = rt.block_on(web::serve(cfg, cfg_path, dir)) {
        log!("{e}");
        std::process::exit(1);
    }
}
