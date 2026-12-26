//! The serial port list, labelled and sorted for the dashboards' port menus.

use crate::{d2xx, log};
use std::sync::Mutex;

#[derive(Debug, PartialEq)]
pub struct PortInfo {
    pub path: String,
    pub label: String,
    /// False for the configured port when it isn't on this computer now: listed so the
    /// dashboards can show what is set, but not offered as a choice.
    pub present: bool,
}

/// A port's name as the dashboards show it, kept short for the header: "COM3",
/// "ttyUSB0" (Linux, no "/dev/"), "usbserial-A6008XYZ" (macOS call-out device, no "/dev/cu."),
/// and an FTDI D2XX (USB ID) port by its serial number.
pub fn short_name(path: &str) -> &str {
    if let Some(s) = d2xx::serial_of(path) {
        return s;
    }
    let p = path.strip_prefix("/dev/").unwrap_or(path);
    p.strip_prefix("cu.").filter(|r| !r.is_empty()).unwrap_or(p)
}

/// The port menu's contents.
#[derive(Debug, Default, PartialEq)]
pub struct PortList {
    pub ports: Vec<PortInfo>,
    /// Why a USB ID the user expects may be missing, shown under the ports.
    pub note: Option<String>,
}

/// The FTDI serial number behind a COM port, when Windows names it: FTDI's driver adds the port
/// letter ("A6008XYZA"). Not for the chips with several ports, where the letter is part of the
/// serial number D2XX uses.
fn chip_of_com_port(p: &serialport::SerialPortInfo) -> Option<String> {
    let serialport::SerialPortType::UsbPort(u) = &p.port_type else { return None };
    if u.vid != 0x0403 || matches!(u.pid, 0x6010 | 0x6011 | 0x6040..=0x6049) {
        return None;
    }
    let s = u.serial_number.as_deref()?.strip_suffix('A')?;
    d2xx::serial_of(&d2xx::port_name(s)).map(String::from)
}

/// Port list sorted like the Node server's (COM2 before COM10), then every FTDI D2XX chip by its
/// serial number (USB ID), with the configured port added when it isn't present.
pub fn port_list(ports: Vec<serialport::SerialPortInfo>, scan: d2xx::Scan, current: Option<&str>) -> PortList {
    let d2xx = scan.devices;
    // A chip that also has a COM port is offered both ways, as SPE's Term lists it by USB ID too.
    let com_of = |serial: &str| {
        ports.iter().find_map(|p| match &p.port_type {
            serialport::SerialPortType::UsbPort(u) if d2xx::same_chip(u.serial_number.as_deref()?, serial) => Some(p.port_name.clone()),
            _ => None,
        })
    };
    let usb_id_entry = |serial: &str, what: &str| {
        let what = if what.is_empty() { "FTDI" } else { what };
        let also = com_of(serial).map(|c| format!(", same as {c}")).unwrap_or_default();
        PortInfo { path: d2xx::port_name(serial), label: format!("{serial} ({what}, USB ID{also})"), present: true }
    };
    let mut usb_id: Vec<PortInfo> = d2xx
        .iter()
        .filter(|d| d2xx::serial_of(&d2xx::port_name(&d.serial)).is_some())
        .map(|d| usb_id_entry(&d.serial, &d.description))
        .collect();
    // D2XX hides the serial number of a chip that is open, also when it's open as its COM port
    // (by us, too: the first run picks the COM port). Windows still tells which chip that is.
    let mut hidden = d2xx.iter().filter(|d| d.open && d.serial.is_empty()).count();
    let ours_hidden = hidden > 0
        && current.is_some_and(|c| d2xx::serial_of(c).is_some() && !usb_id.iter().any(|p| p.path.eq_ignore_ascii_case(c)));
    let com_chips: Vec<String> = ports.iter().filter_map(chip_of_com_port).map(|s| d2xx::port_name(&s)).collect();
    // The configured USB ID is one of the hidden ones; a COM port of the same chip is that one.
    if ours_hidden && !com_chips.iter().any(|p| current.is_some_and(|c| p.eq_ignore_ascii_case(c))) {
        hidden -= 1;
    }
    for path in com_chips {
        if hidden > 0 && !usb_id.iter().any(|p| p.path.eq_ignore_ascii_case(&path)) {
            usb_id.push(usb_id_entry(short_name(&path), ""));
            hidden -= 1;
        }
    }
    let note = match scan.error {
        Some(e) => Some(format!("No USB IDs: {e}")),
        None if hidden > 0 => Some("An FTDI device is open in another program (SPE's Term?): close it to see its USB ID".into()),
        None => None,
    };
    // macOS lists each port twice: /dev/tty.X (waits for a carrier) and /dev/cu.X (doesn't, and
    // is the one to use). Only the cu. one is offered.
    let names: Vec<String> = ports.iter().map(|p| p.port_name.clone()).collect();
    let mut list: Vec<PortInfo> = ports
        .into_iter()
        .filter(|p| !p.port_name.strip_prefix("/dev/tty.").is_some_and(|x| names.contains(&format!("/dev/cu.{x}"))))
        .map(|p| {
            // The short name first (it's what the closed menu shows), then what the USB device
            // calls itself, without a repeat of the port name ("USB Serial Port (COM3)").
            let name = short_name(&p.port_name).to_string();
            let what = match &p.port_type {
                serialport::SerialPortType::UsbPort(u) => u
                    .product
                    .as_deref()
                    .map(|prod| prod.replace(&format!(" ({})", p.port_name), "").replace(&p.port_name, "").trim().to_string())
                    .filter(|s| !s.is_empty())
                    .or_else(|| u.manufacturer.clone()),
                _ => None,
            };
            let label = match what {
                Some(w) => format!("{name} ({w})"),
                None => name,
            };
            PortInfo { path: p.port_name, label, present: true }
        })
        .collect();
    usb_id.sort_by(|a, b| a.path.cmp(&b.path));
    let mut current_entry = None;
    if let Some(c) = current {
        if !list.iter().chain(&usb_id).any(|p| p.path.eq_ignore_ascii_case(c)) {
            // D2XX hides the serial number of an open chip, so ours (when open) isn't listed.
            let shown = short_name(c);
            let label = if ours_hidden {
                format!("{shown} (USB ID, in use)")
            } else {
                format!("{shown} (not present)")
            };
            // Our own open D2XX chip is there, just not listed by D2XX.
            let present = label.ends_with("(USB ID, in use)");
            current_entry = Some(PortInfo { path: c.into(), label, present });
        }
    }
    let key = |s: &str| {
        let digits: String = s.chars().rev().take_while(char::is_ascii_digit).collect::<Vec<_>>().into_iter().rev().collect();
        (s[..s.len() - digits.len()].to_ascii_lowercase(), digits.parse::<u64>().unwrap_or(0))
    };
    // The configured port sorts with its kind: a COM port among the COM ports, D2XX at the end.
    let current_d2xx = current_entry.take_if(|c| d2xx::serial_of(&c.path).is_some());
    list.extend(current_entry);
    list.sort_by(|a, b| key(&a.path).cmp(&key(&b.path)));
    list.extend(usb_id);
    list.extend(current_d2xx);
    PortList { ports: list, note }
}

/// The ports on this computer (serial ports, then FTDI D2XX chips on Windows), with `current`
/// added when it isn't present. What D2XX found goes to the log whenever it changes.
pub fn list(current: Option<&str>) -> Result<PortList, String> {
    static LOGGED: Mutex<Option<d2xx::Scan>> = Mutex::new(None);
    let ports = serialport::available_ports().map_err(|e| e.to_string())?;
    let scan = d2xx::scan();
    if cfg!(windows) {
        let mut last = LOGGED.lock().unwrap();
        if last.as_ref() != Some(&scan) {
            log!("USB ID (FTDI D2XX): {}", describe(&scan));
            *last = Some(scan.clone());
        }
    }
    let mut list = port_list(ports, scan, current.filter(|p| *p != "LAB"));
    // For testing only: listed when it was chosen on the command line or in the settings file.
    if current == Some("LAB") {
        list.ports.push(PortInfo { path: "LAB".into(), label: "LAB (Startup Lab, localhost)".into(), present: true });
    }
    Ok(list)
}

/// The scan in words, for the log.
fn describe(scan: &d2xx::Scan) -> String {
    if let Some(e) = &scan.error {
        return e.clone();
    }
    if scan.devices.is_empty() {
        return "no devices".into();
    }
    let dev = |d: &d2xx::Device| {
        let serial = if d.serial.is_empty() { "serial number hidden" } else { &d.serial };
        format!("{serial} ({}{})", if d.description.is_empty() { "no description" } else { &d.description }, if d.open { ", open" } else { "" })
    };
    scan.devices.iter().map(dev).collect::<Vec<_>>().join("; ")
}

#[cfg(test)]
mod tests {
    use super::*;
    use serialport::{SerialPortInfo, SerialPortType, UsbPortInfo};

    fn usb(name: &str, serial: &str) -> SerialPortInfo {
        SerialPortInfo {
            port_name: name.into(),
            port_type: SerialPortType::UsbPort(UsbPortInfo {
                vid: 0x0403,
                pid: 0x6001,
                serial_number: Some(serial.into()),
                manufacturer: Some("FTDI".into()),
                product: None,
            }),
        }
    }

    fn dev(serial: &str, desc: &str, open: bool) -> d2xx::Device {
        d2xx::Device { serial: serial.into(), description: desc.into(), open }
    }

    fn scan(devices: Vec<d2xx::Device>) -> d2xx::Scan {
        d2xx::Scan { devices, error: None }
    }

    fn paths(l: &[PortInfo]) -> Vec<&str> {
        l.iter().map(|p| p.path.as_str()).collect()
    }

    #[test]
    fn usb_id_chips_follow_the_com_ports() {
        let l = port_list(
            vec![usb("COM10", "B111A"), usb("COM2", "C222A")],
            scan(vec![dev("B111", "FT232R USB UART", false), dev("A6008XYZ", "SPE EXPERT", false)]),
            None,
        );
        // B111 has a COM port too (COM10): offered both ways.
        assert_eq!(paths(&l.ports), ["COM2", "COM10", "FTDI:A6008XYZ", "FTDI:B111"]);
        assert_eq!(l.ports[2].label, "A6008XYZ (SPE EXPERT, USB ID)");
        assert_eq!(l.ports[3].label, "B111 (FT232R USB UART, USB ID, same as COM10)");
        assert_eq!(l.note, None);
    }

    #[test]
    fn chip_open_as_its_com_port_keeps_its_usb_id() {
        // D2XX hides the serial number while we have the COM port open.
        let l = port_list(vec![usb("COM3", "A6008XYZA")], scan(vec![dev("", "", true)]), Some("COM3"));
        assert_eq!(paths(&l.ports), ["COM3", "FTDI:A6008XYZ"]);
        assert_eq!(l.ports[1].label, "A6008XYZ (FTDI, USB ID, same as COM3)");
        assert_eq!(l.note, None);
        // Without D2XX (Mac, Linux, no driver) nothing is made up.
        let l = port_list(vec![usb("COM3", "A6008XYZA")], scan(vec![]), Some("COM3"));
        assert_eq!(paths(&l.ports), ["COM3"]);
        // The configured USB ID, open through D2XX, while its COM port exists: once.
        let l = port_list(vec![usb("COM3", "A6008XYZA")], scan(vec![dev("", "", true)]), Some("FTDI:A6008XYZ"));
        assert_eq!(paths(&l.ports), ["COM3", "FTDI:A6008XYZ"]);
        assert_eq!(l.note, None);
    }

    #[test]
    fn note_says_why_a_usb_id_is_missing() {
        let l = port_list(vec![usb("COM2", "C222A")], scan(vec![dev("C222", "", false), dev("", "", true)]), Some("COM2"));
        assert_eq!(paths(&l.ports), ["COM2", "FTDI:C222"]);
        assert!(l.note.unwrap().contains("open in another program"));
        let l = port_list(vec![], d2xx::Scan { devices: vec![], error: Some("no driver".into()) }, None);
        assert_eq!(l.note.as_deref(), Some("No USB IDs: no driver"));
        assert!(l.ports.is_empty());
    }

    fn plain(name: &str) -> SerialPortInfo {
        SerialPortInfo { port_name: name.into(), port_type: SerialPortType::Unknown }
    }

    fn usb_named(name: &str, product: Option<&str>, maker: Option<&str>) -> SerialPortInfo {
        SerialPortInfo {
            port_name: name.into(),
            port_type: SerialPortType::UsbPort(UsbPortInfo {
                vid: 0x0403,
                pid: 0x6001,
                serial_number: None,
                manufacturer: maker.map(Into::into),
                product: product.map(Into::into),
            }),
        }
    }

    #[test]
    fn short_names_and_labels() {
        assert_eq!(short_name("COM3"), "COM3");
        assert_eq!(short_name("/dev/ttyUSB0"), "ttyUSB0");
        assert_eq!(short_name("/dev/ttyACM0"), "ttyACM0");
        assert_eq!(short_name("/dev/cu.usbserial-A6008XYZ"), "usbserial-A6008XYZ");
        assert_eq!(short_name("FTDI:A6008XYZ"), "A6008XYZ");
        let l = port_list(
            vec![
                usb_named("COM3", Some("USB Serial Port (COM3)"), Some("FTDI")),
                usb_named("/dev/ttyUSB0", Some("FT232R USB UART"), Some("FTDI")),
                usb_named("/dev/ttyACM0", None, Some("Arduino")),
                plain("/dev/ttyAMA0"),
            ],
            scan(vec![]),
            None,
        );
        let labels: Vec<&str> = l.ports.iter().map(|p| p.label.as_str()).collect();
        assert_eq!(labels, ["ttyACM0 (Arduino)", "ttyAMA0", "ttyUSB0 (FT232R USB UART)", "COM3 (USB Serial Port)"]);
    }

    #[test]
    fn mac_lists_the_call_out_device_once() {
        let l = port_list(
            vec![
                usb_named("/dev/tty.usbserial-A6008XYZ", Some("FT232R USB UART"), None),
                usb_named("/dev/cu.usbserial-A6008XYZ", Some("FT232R USB UART"), None),
                plain("/dev/tty.Bluetooth-Incoming-Port"),
            ],
            scan(vec![]),
            Some("/dev/tty.usbserial-A6008XYZ"),
        );
        // A configured tty. port that is hidden is still shown as what's set, but as present.
        assert_eq!(paths(&l.ports), ["/dev/cu.usbserial-A6008XYZ", "/dev/tty.Bluetooth-Incoming-Port", "/dev/tty.usbserial-A6008XYZ"]);
    }

    #[test]
    fn current_d2xx_port() {
        // Open in this program: D2XX lists it without a serial number.
        let l = port_list(vec![usb("COM2", "C222A")], scan(vec![dev("", "", true)]), Some("FTDI:A6008XYZ"));
        assert_eq!(paths(&l.ports), ["COM2", "FTDI:A6008XYZ"]);
        assert_eq!(l.ports[1].label, "A6008XYZ (USB ID, in use)");
        assert!(l.ports[1].present);
        let l = port_list(vec![], scan(vec![]), Some("FTDI:A6008XYZ"));
        assert_eq!(l.ports[0].label, "A6008XYZ (not present)");
        assert!(!l.ports[0].present);
        let l = port_list(vec![], scan(vec![dev("A6008XYZ", "", false)]), Some("FTDI:A6008XYZ"));
        assert_eq!(l.ports, [PortInfo { path: "FTDI:A6008XYZ".into(), label: "A6008XYZ (FTDI, USB ID)".into(), present: true }]);
        let l = port_list(vec![usb("COM2", "x")], scan(vec![]), Some("COM7"));
        assert_eq!(paths(&l.ports), ["COM2", "COM7"]);
        assert_eq!((l.ports[0].present, l.ports[1].present), (true, false));
    }

    #[test]
    fn lab_is_listed_only_when_chosen() {
        let has = |current| list(current).unwrap().ports.iter().any(|p| p.path == "LAB");
        assert!(!has(None) && !has(Some("COM1")));
        assert!(has(Some("LAB")));
    }
}
