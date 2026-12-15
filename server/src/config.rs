//! Settings: config.json (same keys as the old Node server's), then command-line overrides.

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::path::{Path, PathBuf};

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase", default)]
pub struct PollMs {
    pub tx: u64,
    pub operate: u64,
    pub standby: u64,
    pub offline: u64,
}
impl Default for PollMs {
    fn default() -> Self {
        Self { tx: 150, operate: 300, standby: 1000, offline: 2000 }
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase", default)]
pub struct Config {
    /// COM3 on Windows (COM1 when sharing through VSPE), /dev/tty.usbserial-… on macOS,
    /// /dev/ttyUSB0 on Linux. Also changeable from the dashboard's port menu (saved here).
    pub serial_port: String,
    pub baud_rate: u32,
    /// Which protocol the amp speaks: "fa" (1.3K-FA, 1.5K-FA, 2K-FA at baudRate), "1k" (the
    /// original 1K-FA, always 9600 baud) or "auto": while no amp has answered yet, alternate
    /// between the two every few unanswered requests; the first answer saves the result here.
    pub amp_protocol: String,
    /// "::" listens on IPv6 and IPv4; "0.0.0.0" IPv4 only; "127.0.0.1" this machine only.
    pub http_host: String,
    pub http_port: u16,
    pub poll_ms: PollMs,
    /// Replies normally arrive in ~32 ms.
    pub response_timeout_ms: u64,
    /// Quick STATUS re-requests after a missed reply.
    pub max_retries: u32,
    /// Keys are toggles; the amp sometimes runs a key but drops its ACK, so never resend (1).
    pub cmd_tries: u32,
    pub cmd_ack_timeout_ms: u64,
    /// Delay before reading back status after an ACKed key.
    pub after_cmd_ms: u64,
    pub offline_after_ms: u64,
    /// Send RCU_OFF on connect. Leave false while KTerm shares the port.
    pub disable_rcu_on_connect: bool,
    /// LCD-frame request interval while watching the TUNE LED.
    pub lcd_tick_ms: u64,
    /// Also watch the TUNE LED all the time in STANDBY (catches a front-panel TUNE before the
    /// carrier). Costs one 371-byte LCD frame per lcdTickMs while in STANDBY.
    pub watch_tune_led_in_standby: bool,
    /// Temperature unit the amp is set to show: "auto" (guess from the first reading after the
    /// amp comes online: below 58 is °C, 58 or more °F), "C" or "F". STATUS has no unit field.
    /// Also changeable from the dashboards (saved here).
    pub temp_unit: String,
    /// Log file (relative to this file's folder); "" = console only. The previous run's log is
    /// kept as <name>.old.<ext>.
    pub log_file: String,
    /// Serve the web page from this folder instead of the copy built into the program
    /// (relative to this file's folder); "" = built-in.
    pub public_dir: String,
    pub debug: bool,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            serial_port: if cfg!(windows) { "COM3" } else { "/dev/ttyUSB0" }.into(),
            baud_rate: 115_200,
            amp_protocol: "auto".into(),
            http_host: "::".into(),
            http_port: 8080,
            poll_ms: PollMs::default(),
            response_timeout_ms: 150,
            max_retries: 3,
            cmd_tries: 1,
            cmd_ack_timeout_ms: 150,
            after_cmd_ms: 60,
            offline_after_ms: 4000,
            disable_rcu_on_connect: false,
            lcd_tick_ms: 300,
            watch_tune_led_in_standby: false,
            temp_unit: "auto".into(),
            log_file: "logs/server.log".into(),
            public_dir: String::new(),
            debug: false,
        }
    }
}

pub const HELP: &str = "\
spe-server: SPE Expert amplifier dashboard server

USAGE: spe-server [OPTIONS]

  --config <file>   settings file (default: config.json next to the program;
                    written with the defaults if it doesn't exist)
  --port <n>        HTTP/WebSocket port (config: httpPort, default 8080)
  --host <addr>     listen address (config: httpHost, default \"::\" = all)
  --serial <name>   amp serial port, e.g. COM3, /dev/ttyUSB0 (config: serialPort)
  --list-ports      list serial ports and exit
  --save            write the settings file (defaults + file + the options above) and exit
  --version         print the version and exit
  --help            this text

Command-line values override config.json for this run only. Every setting is described
in the README (Server settings).";

pub struct Cli {
    pub config: Option<PathBuf>,
    pub port: Option<u16>,
    pub host: Option<String>,
    pub serial: Option<String>,
    pub list_ports: bool,
    pub save: bool,
}

pub fn parse_args(args: impl Iterator<Item = String>) -> Result<Cli, String> {
    let mut cli = Cli { config: None, port: None, host: None, serial: None, list_ports: false, save: false };
    let mut it = args.peekable();
    while let Some(a) = it.next() {
        let (key, inline) = match a.split_once('=') {
            Some((k, v)) => (k.to_string(), Some(v.to_string())),
            None => (a.clone(), None),
        };
        let mut val = |name: &str| inline.clone().or_else(|| it.next()).ok_or(format!("{name} needs a value"));
        match key.as_str() {
            "--config" => cli.config = Some(val("--config")?.into()),
            "--port" => cli.port = Some(val("--port")?.parse().map_err(|_| "--port must be a number 1-65535")?),
            "--host" => cli.host = Some(val("--host")?),
            "--serial" => cli.serial = Some(val("--serial")?),
            "--list-ports" => cli.list_ports = true,
            "--save" => cli.save = true,
            "--help" | "-h" | "/?" => return Err(HELP.into()),
            "--version" | "-V" => return Err(format!("spe-server {} (built {})", env!("CARGO_PKG_VERSION"), env!("BUILD_DATE"))),
            _ => return Err(format!("unknown option {a}\n\n{HELP}")),
        }
    }
    Ok(cli)
}

/// Default settings file: config.json next to the program.
pub fn default_path() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(Path::to_path_buf))
        .unwrap_or_else(|| PathBuf::from("."))
        .join("config.json")
}

/// Loads the settings file (creating it with the defaults when missing).
/// Returns the settings and a note for the log.
pub fn load(path: &Path) -> Result<(Config, String), String> {
    if !path.exists() {
        let mut cfg = Config::default();
        let mut note = format!("created {} with the default settings", path.display());
        if let Some(p) = only_usb_port() {
            note += &format!(" (serial port {p}: the only USB serial port)");
            cfg.serial_port = p;
        }
        write_json(path, &serde_json::to_value(&cfg).unwrap())?;
        return Ok((cfg, note));
    }
    let text = std::fs::read_to_string(path).map_err(|e| format!("cannot read {}: {e}", path.display()))?;
    let mut cfg: Config = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    keep_older_installs_on_fa(&mut cfg, &text);
    Ok((cfg, format!("settings from {}", path.display())))
}

/// A settings file from before ampProtocol existed belongs to a 1.3K/1.5K/2K-FA (nothing else
/// worked then): keep it on that protocol rather than trying 9600 baud whenever the amp is off.
fn keep_older_installs_on_fa(cfg: &mut Config, text: &str) {
    if serde_json::from_str::<Value>(text).is_ok_and(|v| v.get("ampProtocol").is_none()) {
        cfg.amp_protocol = "fa".into();
    }
}

/// The amp's port on a first run: the only USB serial port, if there is exactly one
/// (on a Mac the call-out device, /dev/cu.*, which doesn't wait for a carrier).
fn only_usb_port() -> Option<String> {
    let usb: Vec<String> = serialport::available_ports()
        .ok()?
        .into_iter()
        .filter(|p| matches!(p.port_type, serialport::SerialPortType::UsbPort(_)))
        .map(|p| p.port_name)
        .filter(|n| !n.starts_with("/dev/tty.")) // macOS lists each port twice
        .collect();
    (usb.len() == 1).then(|| usb[0].clone())
}

/// Saves one string setting into the settings file, keeping everything else as it is on disk.
fn save_key(path: &Path, key: &str, val: &str) -> Result<(), String> {
    let mut v: Value = std::fs::read_to_string(path)
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_else(|| serde_json::json!({}));
    v[key] = Value::String(val.into());
    write_json(path, &v)
}

/// Saves the serial port into the settings file.
pub fn save_serial_port(path: &Path, port: &str) -> Result<(), String> {
    save_key(path, "serialPort", port)
}

/// Saves the detected amp protocol ("fa" or "1k").
pub fn save_amp_protocol(path: &Path, proto: &str) -> Result<(), String> {
    save_key(path, "ampProtocol", proto)
}

/// Saves the temperature unit setting ("auto", "C" or "F").
pub fn save_temp_unit(path: &Path, unit: &str) -> Result<(), String> {
    save_key(path, "tempUnit", unit)
}

/// A tempUnit value as "auto", "C" or "F"; None if it is none of those.
pub fn temp_unit_setting(s: &str) -> Option<&'static str> {
    match s.trim().to_ascii_uppercase().trim_start_matches('°') {
        "AUTO" | "" => Some("auto"),
        "C" => Some("C"),
        "F" => Some("F"),
        _ => None,
    }
}

pub fn write_json(path: &Path, v: &Value) -> Result<(), String> {
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let text = serde_json::to_string_pretty(v).unwrap() + "\n";
    std::fs::write(path, text).map_err(|e| format!("cannot write {}: {e}", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_node_config_unchanged() {
        let old = r#"{ "serialPort": "COM1", "baudRate": 115200, "httpHost": "::", "httpPort": 8080,
            "pollMs": { "tx": 150, "operate": 300, "standby": 1000, "offline": 2000 },
            "disableRcuOnConnect": false, "debug": false }"#;
        let c: Config = serde_json::from_str(old).unwrap();
        assert_eq!((c.serial_port.as_str(), c.http_port, c.poll_ms.standby), ("COM1", 8080, 1000));
        assert_eq!(c.lcd_tick_ms, 300); // missing keys take the defaults
        assert_eq!(c.amp_protocol, "auto");
        assert_eq!(c.temp_unit, "auto");
        let mut c: Config = serde_json::from_str(old).unwrap();
        keep_older_installs_on_fa(&mut c, old);
        assert_eq!(c.amp_protocol, "fa"); // an existing file without the key: no protocol probing
        let mut c: Config = serde_json::from_str(r#"{ "ampProtocol": "auto" }"#).unwrap();
        keep_older_installs_on_fa(&mut c, r#"{ "ampProtocol": "auto" }"#);
        assert_eq!(c.amp_protocol, "auto");
    }

    #[test]
    fn partial_poll_ms_keeps_other_defaults() {
        let c: Config = serde_json::from_str(r#"{ "pollMs": { "tx": 100 } }"#).unwrap();
        assert_eq!((c.poll_ms.tx, c.poll_ms.operate), (100, 300));
    }

    #[test]
    fn temp_unit_values() {
        assert_eq!(temp_unit_setting("Auto"), Some("auto"));
        assert_eq!(temp_unit_setting("f"), Some("F"));
        assert_eq!(temp_unit_setting("°C"), Some("C"));
        assert_eq!(temp_unit_setting("K"), None);
    }

    #[test]
    fn cli_overrides() {
        let a = ["--port", "8090", "--serial=COM5"].iter().map(|s| s.to_string());
        let c = parse_args(a).unwrap();
        assert_eq!((c.port, c.serial.as_deref()), (Some(8090), Some("COM5")));
        assert!(parse_args(["--bogus".to_string()].into_iter()).is_err());
    }
}
