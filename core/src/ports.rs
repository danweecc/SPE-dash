//! The serial port list, labelled and sorted for the dashboards' port menus.

use crate::d2xx;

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

/// Port list sorted like the Node server's (COM2 before COM10), then the FTDI D2XX chips that
/// have no COM port (amps in USB ID mode), with the configured port added when it isn't present.
pub fn port_list(ports: Vec<serialport::SerialPortInfo>, d2xx: Vec<d2xx::Device>, current: Option<&str>) -> Vec<PortInfo> {
    let com_serials: Vec<String> = ports
        .iter()
        .filter_map(|p| match &p.port_type {
            serialport::SerialPortType::UsbPort(u) => u.serial_number.clone(),
            _ => None,
        })
        .collect();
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
    // A chip that also has a COM port is listed once, as the COM port (other programs, VSPE
    // included, can share it; a D2XX connection holds the chip).
    let mut usb_id: Vec<PortInfo> = d2xx
        .iter()
        .filter(|d| !d.serial.is_empty() && d2xx::serial_of(&d2xx::port_name(&d.serial)).is_some())
        .filter(|d| !com_serials.iter().any(|c| d2xx::same_chip(c, &d.serial)))
        .map(|d| {
            let what = if d.description.is_empty() { "FTDI".to_string() } else { d.description.clone() };
            PortInfo { path: d2xx::port_name(&d.serial), label: format!("{} ({what}, USB ID)", d.serial), present: true }
        })
        .collect();
    usb_id.sort_by(|a, b| a.path.cmp(&b.path));
    let mut current_entry = None;
    if let Some(c) = current {
        if !list.iter().chain(&usb_id).any(|p| p.path.eq_ignore_ascii_case(c)) {
            // D2XX hides the serial number of an open chip, so ours (when open) isn't listed.
            let shown = short_name(c);
            let label = if d2xx::serial_of(c).is_some() && d2xx.iter().any(|d| d.open && d.serial.is_empty()) {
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
    list
}

/// The ports on this computer (serial ports, then FTDI D2XX chips on Windows), with `current`
/// added when it isn't present.
pub fn list(current: Option<&str>) -> Result<Vec<PortInfo>, String> {
    serialport::available_ports().map(|p| port_list(p, d2xx::devices(), current)).map_err(|e| e.to_string())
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

    fn paths(l: &[PortInfo]) -> Vec<&str> {
        l.iter().map(|p| p.path.as_str()).collect()
    }

    #[test]
    fn usb_id_chips_follow_the_com_ports() {
        let l = port_list(
            vec![usb("COM10", "B111A"), usb("COM2", "C222A")],
            vec![dev("B111", "FT232R USB UART", false), dev("A6008XYZ", "SPE EXPERT", false)],
            None,
        );
        // B111 has a COM port (COM10): listed once, as the COM port.
        assert_eq!(paths(&l), ["COM2", "COM10", "FTDI:A6008XYZ"]);
        assert_eq!(l[2].label, "A6008XYZ (SPE EXPERT, USB ID)");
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
            vec![],
            None,
        );
        let labels: Vec<&str> = l.iter().map(|p| p.label.as_str()).collect();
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
            vec![],
            Some("/dev/tty.usbserial-A6008XYZ"),
        );
        // A configured tty. port that is hidden is still shown as what's set, but as present.
        assert_eq!(paths(&l), ["/dev/cu.usbserial-A6008XYZ", "/dev/tty.Bluetooth-Incoming-Port", "/dev/tty.usbserial-A6008XYZ"]);
    }

    #[test]
    fn current_d2xx_port() {
        // Open in this program: D2XX lists it without a serial number.
        let l = port_list(vec![usb("COM2", "C222A")], vec![dev("", "", true)], Some("FTDI:A6008XYZ"));
        assert_eq!(paths(&l), ["COM2", "FTDI:A6008XYZ"]);
        assert_eq!(l[1].label, "A6008XYZ (USB ID, in use)");
        assert!(l[1].present);
        let l = port_list(vec![], vec![], Some("FTDI:A6008XYZ"));
        assert_eq!(l[0].label, "A6008XYZ (not present)");
        assert!(!l[0].present);
        let l = port_list(vec![], vec![dev("A6008XYZ", "", false)], Some("FTDI:A6008XYZ"));
        assert_eq!(l, [PortInfo { path: "FTDI:A6008XYZ".into(), label: "A6008XYZ (FTDI, USB ID)".into(), present: true }]);
        let l = port_list(vec![usb("COM2", "x")], vec![], Some("COM7"));
        assert_eq!(paths(&l), ["COM2", "COM7"]);
        assert_eq!((l[0].present, l[1].present), (true, false));
    }
}
