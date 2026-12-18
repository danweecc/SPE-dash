//! SPE Expert 1K-FA (the original 1 kW model): its own, older protocol.
//! Reference: SPE "EXPERT 1K-FA Communication Protocol Specifications" Rev 1.0.
//!
//! 9600 baud, 8N1. Same framing as the newer models (55 55 55 CNT DATA CHK from the host,
//! AA AA AA CNT DATA CHK from the amp, CHK = sum(DATA) & 0xFF), but:
//!   - keys are two bytes: KEY_ON (0x10) + a key code of its own (see `key_code`);
//!   - with the console update (RCU) off, the amp answers a key with a STATUS packet, and
//!     RCU_OFF (0x81) is the "catch-all" request that only returns STATUS;
//!   - STATUS is binary: AA AA AA 1E, then 30 data bytes starting with 0x80, then CHK;
//!   - there is no model ID, no memory bank, and power is HALF / FULL instead of L / M / H;
//!   - in OPERATE the SWR word carries the PA gain instead: SWR comes from forward and
//!     reverse power then.
//! The ACK is AA AA AA 01 06 06 (NAK 0x15, unknown command 0xFF).

use crate::protocol::{profile, Status};

/// Model ID used for the 1K-FA in the status JSON (it reports none): "10K", like 13K / 20K.
pub const MODEL: &str = "10K";
pub const BAUD: u32 = 9600;
pub const KEY_ON: u8 = 0x10;
/// Status request: RCU_OFF does nothing else, and returns a STATUS packet.
pub const POLL: u8 = 0x81;
pub const ACK: u8 = 0x06;
/// CNT of a STATUS packet, and its length with sync, CNT and CHK.
pub const STATUS_CNT: u8 = 0x1e;
pub const STATUS_LEN: usize = 3 + 1 + 30 + 1;

/// The dashboard's key names -> 1K-FA key codes. The 1K-FA has no backlight commands; its
/// MODE key (HALF / FULL) takes the place of POWER (L / M / H).
pub fn key_code(name: &str) -> Option<u8> {
    Some(match name {
        "l_minus" => 0x30,
        "l_plus" => 0x31,
        "c_minus" => 0x32,
        "c_plus" => 0x33,
        "tune" => 0x34,
        "input" => 0x28,
        "band_down" => 0x29,
        "band_up" => 0x2a,
        "antenna" => 0x2b,
        "cat" => 0x2c,
        "left" => 0x2d,
        "right" => 0x2e,
        "set" => 0x2f,
        "switch_off" => 0x18,
        "power" => 0x1a, // MODE: HALF / FULL
        "display" => 0x1b,
        "operate" => 0x1c,
        _ => return None,
    })
}

pub fn key_packet(code: u8) -> [u8; 7] {
    [0x55, 0x55, 0x55, 0x02, KEY_ON, code, KEY_ON.wrapping_add(code)]
}

const BANDS: [(&str, &str); 10] = [
    ("00", "160m"),
    ("01", "80m"),
    ("03", "40m"),
    ("04", "30m"),
    ("05", "20m"),
    ("06", "17m"),
    ("07", "15m"),
    ("08", "12m"),
    ("09", "10m"),
    ("10", "6m"),
];

/// Warning screens (DISPLAY_CTX 0x0F-0x1C) as the newer models' warning letters where one
/// fits, so the dashboards' banners and SWR alert treat them alike.
fn warning(ctx: u8) -> Option<(&'static str, &'static str)> {
    Some(match ctx {
        0x0f..=0x14 => ("V", "SUPPLY VOLTAGE OUT OF RANGE"),
        0x15 | 0x16 => ("I", "SUPPLY CURRENT TOO HIGH"),
        0x17 => ("O", "OVERHEATING"),
        0x18 => ("D", "INPUT POWER TOO HIGH"),
        0x19 | 0x1a => ("B", "NO VALID BAND"),
        0x1b => ("S", "REVERSE POWER TOO HIGH"),
        0x1c => ("M", "ALARM AMPLIFIER"),
        _ => return None,
    })
}

/// SWR from forward and reverse power (0 when there's no forward power to measure).
fn swr_from_power(fwd: f64, rev: f64) -> f64 {
    if fwd <= 0.0 {
        return 0.0;
    }
    let rho = (rev / fwd).sqrt().min(0.99);
    (((1.0 + rho) / (1.0 - rho)) * 100.0).round() / 100.0
}

/// Decode the 30 data bytes of a STATUS packet (CNT excluded, checksum already checked).
/// `d[0]` is 0x80; offsets below are the spec's byte numbers minus 4.
pub fn parse_status(d: &[u8]) -> Option<Status> {
    if d.len() != 30 || d[0] != 0x80 {
        return None;
    }
    let word = |i: usize| u16::from_le_bytes([d[i], d[i + 1]]) as f64;
    let flags = d[1];
    let ctx = d[2];
    let (pa_prot, alarm_bit, full) = (flags & 0x80 != 0, flags & 0x08 != 0, flags & 0x10 != 0);
    let (tx, operate, tune) = (flags & 0x04 != 0, flags & 0x02 != 0, flags & 0x01 != 0);
    let band_input = d[14];
    let (band_code, band) = BANDS.get((band_input >> 4) as usize).map_or(("--", "?"), |b| *b);
    let ant = d[18] & 0x0f; // 0-3 = ANT 1-4, 4 = none
    let swr_or_gain = word(19);
    let temp = d[21] as f64;
    let power = word(22) / 10.0;
    let reverse = word(24) / 10.0;
    // STANDBY: SWR x 100 (0 = no signal, 9999 = infinite). OPERATE: gain, so derive SWR.
    let swr = if operate {
        if tx { swr_from_power(power, reverse) } else { 0.0 }
    } else if swr_or_gain >= 9999.0 {
        99.99
    } else {
        swr_or_gain / 100.0
    };
    let (warning, warning_text) = warning(ctx).unwrap_or(("N", ""));
    let (alarm, alarm_text) = if pa_prot {
        ("A", "AMPLIFIER PROTECTION")
    } else if alarm_bit {
        ("X", "ALARM")
    } else {
        ("N", "")
    };
    let level = if full { "H" } else { "L" };
    Some(Status {
        model: MODEL.into(),
        profile: profile(MODEL),
        operate,
        tx,
        bank: "x".into(),
        input: ((band_input & 0x0f) + 1) as f64,
        band_code: band_code.into(),
        band: band.into(),
        tx_antenna: if ant < 4 { (ant + 1) as f64 } else { 0.0 },
        atu: String::new(),
        atu_text: String::new(),
        rx_antenna: "0r".into(),
        level: level.into(),
        level_text: if full { "FULL" } else { "HALF" }.into(),
        power,
        swr_atu: swr,
        swr_ant: swr,
        voltage: word(26) / 10.0,
        current: word(28) / 10.0,
        temp_upper: temp,
        temp_lower: 0.0,
        temp_combiner: 0.0,
        warning: warning.into(),
        warning_text: warning_text.into(),
        alarm: alarm.into(),
        alarm_text: alarm_text.into(),
        raw: d.iter().map(|b| format!("{b:02x}")).collect::<Vec<_>>().join(" "),
        tune: Some(tune),
        gain: if operate && swr_or_gain > 0.0 { Some(swr_or_gain / 10.0) } else { None },
    })
}

#[cfg(test)]
pub mod tests {
    use super::*;

    /// A 1K-FA STATUS packet built from field values, as the amp would send it.
    #[allow(clippy::too_many_arguments)]
    pub fn status_packet(flags: u8, ctx: u8, band: u8, input: u8, ant: u8, swr_gain: u16, temp: u8, pout10: u16, pr10: u16, va10: u16, ia10: u16) -> Vec<u8> {
        let mut d = vec![0x80, flags, ctx];
        d.extend([0u8; 11]); // SETUP_0..10
        d.push((band << 4) | input);
        d.push(0); // sub-band
        d.extend(14200u16.to_le_bytes()); // frequency, kHz
        d.push(ant);
        d.extend(swr_gain.to_le_bytes());
        d.push(temp);
        for w in [pout10, pr10, va10, ia10] {
            d.extend(w.to_le_bytes());
        }
        assert_eq!(d.len(), 30);
        let sum = d.iter().fold(0u8, |a, &b| a.wrapping_add(b));
        let mut f = vec![0xaa, 0xaa, 0xaa, STATUS_CNT];
        f.extend(&d);
        f.push(sum);
        f
    }

    #[test]
    fn standby_status() {
        let p = status_packet(0x40, 0x00, 4, 0, 1, 123, 31, 805, 0, 0, 0);
        let st = parse_status(&p[4..34]).unwrap();
        assert_eq!((st.model.as_str(), st.profile.name.as_str()), ("10K", "SPE EXPERT 1K-FA"));
        assert!(!st.operate && !st.tx && st.tune == Some(false));
        assert_eq!((st.band.as_str(), st.band_code.as_str(), st.input, st.tx_antenna), ("20m", "05", 1.0, 2.0));
        assert_eq!((st.swr_ant, st.power, st.temp_upper), (1.23, 80.5, 31.0));
        assert_eq!((st.level.as_str(), st.level_text.as_str()), ("L", "HALF"));
        assert_eq!(st.gain, None);
    }

    #[test]
    fn operate_tx_derives_swr_and_reads_gain() {
        // OPERATE + TX + FULL: 1000 W out, 40 W reflected -> rho 0.2 -> SWR 1.5; gain 16.7 dB.
        let p = status_packet(0x16, 0x01, 9, 1, 0, 167, 52, 10000, 400, 482, 385);
        let st = parse_status(&p[4..34]).unwrap();
        assert!(st.operate && st.tx);
        assert_eq!((st.band.as_str(), st.input, st.tx_antenna), ("6m", 2.0, 1.0));
        assert_eq!((st.power, st.swr_ant, st.voltage, st.current), (1000.0, 1.5, 48.2, 38.5));
        assert_eq!((st.level_text.as_str(), st.gain), ("FULL", Some(16.7)));
    }

    #[test]
    fn warnings_and_alarms() {
        let st = parse_status(&status_packet(0x02, 0x1b, 0, 0, 4, 150, 40, 0, 0, 0, 0)[4..34]).unwrap();
        assert_eq!((st.warning.as_str(), st.warning_text.as_str(), st.tx_antenna), ("S", "REVERSE POWER TOO HIGH", 0.0));
        let st = parse_status(&status_packet(0x80, 0x00, 0, 0, 0, 0, 40, 0, 0, 0, 0)[4..34]).unwrap();
        assert_eq!(st.alarm_text, "AMPLIFIER PROTECTION");
        let st = parse_status(&status_packet(0x00, 0x00, 0, 0, 0, 9999, 40, 0, 0, 0, 0)[4..34]).unwrap();
        assert_eq!(st.swr_ant, 99.99);
    }

    #[test]
    fn key_packets() {
        // The spec's own examples: OPERATE and OFF.
        assert_eq!(key_packet(key_code("operate").unwrap()), [0x55, 0x55, 0x55, 0x02, 0x10, 0x1c, 0x2c]);
        assert_eq!(key_packet(key_code("switch_off").unwrap()), [0x55, 0x55, 0x55, 0x02, 0x10, 0x18, 0x28]);
        assert_eq!(key_code("backlight_on"), None);
    }
}
