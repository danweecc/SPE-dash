//! The serial port list, labelled and sorted for the dashboards' port menus.

pub struct PortInfo {
    pub path: String,
    pub label: String,
}

/// Port list sorted like the Node server's (COM2 before COM10), with the configured port
/// added when it isn't present.
pub fn port_list(ports: Vec<serialport::SerialPortInfo>, current: Option<&str>) -> Vec<PortInfo> {
    let mut list: Vec<PortInfo> = ports
        .into_iter()
        .map(|p| {
            let label = match &p.port_type {
                serialport::SerialPortType::UsbPort(u) => match (&u.product, &u.manufacturer) {
                    (Some(prod), _) if prod.contains(&p.port_name) => prod.clone(),
                    (Some(prod), _) => format!("{prod} ({})", p.port_name),
                    (None, Some(m)) => format!("{} · {m}", p.port_name),
                    (None, None) => p.port_name.clone(),
                },
                _ => p.port_name.clone(),
            };
            PortInfo { path: p.port_name, label }
        })
        .collect();
    if let Some(c) = current {
        if !list.iter().any(|p| p.path == c) {
            list.push(PortInfo { path: c.into(), label: format!("{c} (not present)") });
        }
    }
    let key = |s: &str| {
        let digits: String = s.chars().rev().take_while(char::is_ascii_digit).collect::<Vec<_>>().into_iter().rev().collect();
        (s[..s.len() - digits.len()].to_ascii_lowercase(), digits.parse::<u64>().unwrap_or(0))
    };
    list.sort_by(|a, b| key(&a.path).cmp(&key(&b.path)));
    list
}

/// The ports on this computer, with `current` added when it isn't present.
pub fn list(current: Option<&str>) -> Result<Vec<PortInfo>, String> {
    serialport::available_ports().map(|p| port_list(p, current)).map_err(|e| e.to_string())
}
