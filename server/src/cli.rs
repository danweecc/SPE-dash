//! Command line: options that override config.json for one run.

use std::path::{Path, PathBuf};

pub const HELP: &str = "\
spe-server: SPE Expert amplifier dashboard server

USAGE: spe-server [OPTIONS]

  --config <file>   settings file (default: config.json next to the program;
                    written with the defaults if it doesn't exist)
  --port <n>        HTTP/WebSocket port (config: httpPort, default 8080)
  --host <addr>     listen address (config: httpHost, default \"::\" = all)
  --serial <name>   amp serial port, e.g. COM3, /dev/ttyUSB0, or FTDI:<serial number>
                    for an amp in USB ID mode (Windows, D2XX) (config: serialPort)
  --demo            try the dashboard with a simulated amp: no serial port is used, and
                    settings go to a demo folder next to the settings file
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
    pub demo: bool,
}

pub fn parse_args(args: impl Iterator<Item = String>) -> Result<Cli, String> {
    let mut cli = Cli { config: None, port: None, host: None, serial: None, list_ports: false, save: false, demo: false };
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
            "--demo" => cli.demo = true,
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cli_overrides() {
        let a = ["--port", "8090", "--serial=COM5"].iter().map(|s| s.to_string());
        let c = parse_args(a).unwrap();
        assert_eq!((c.port, c.serial.as_deref()), (Some(8090), Some("COM5")));
        assert!(parse_args(["--bogus".to_string()].into_iter()).is_err());
    }
}
