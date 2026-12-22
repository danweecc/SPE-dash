//! The drive limit pop-up: a tuning aid for amps with a FlexRadio CAT. After an arrow key the amp
//! shows the radio's drive limit (`driveLimit`, in %) for about 3 s; the pop-up opens then, and
//! stays to walk through SPE's procedure ("ALC with Flex-Radio"): set a low limit, transmit,
//! check the output, raise it. The web page has the same one (`driveAid` in public/app.js).

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Tone {
    Plain,
    Good,
    Warn,
}

/// What the pop-up needs from a status message.
#[derive(Clone, Default)]
pub struct Reading {
    pub live: bool,
    pub limit: Option<u64>,
    pub band: String,
    pub level_text: String,
    pub level_watts: f32,
    pub operate: bool,
    pub tx: bool,
    pub power: f32,
    /// Alarm D (input overdriving) or warning P (power limit exceeded).
    pub overdrive: bool,
}

#[derive(Default)]
pub struct DriveAid {
    pub open: bool,
    /// The limit last seen for this band and power level, and the highest output since.
    pub value: Option<u64>,
    pub peak: f32,
    showing: bool,
    key: String,
}

impl DriveAid {
    /// Follow a status message. True when the pop-up has just been opened.
    pub fn update(&mut self, r: &Reading) -> bool {
        if !r.live {
            *self = Self::default();
            return false;
        }
        let key = format!("{} {}", r.band, r.level_text);
        if key != self.key {
            // The amp keeps a limit for each band and power level: this one isn't known yet.
            self.key = key;
            self.value = None;
            self.peak = 0.0;
        }
        if r.limit.is_some() && r.limit != self.value {
            self.value = r.limit;
            self.peak = 0.0;
        }
        let opened = r.limit.is_some() && !self.showing && !self.open;
        self.open |= opened;
        self.showing = r.limit.is_some();
        if r.tx && self.value.is_some() {
            self.peak = self.peak.max(r.power);
        }
        opened
    }

    /// What to do next.
    pub fn hint(&self, r: &Reading) -> (String, Tone) {
        let (peak, full) = (self.peak.round(), r.level_watts);
        if r.overdrive {
            ("The amp reports too much drive: stop transmitting and lower the limit.".into(), Tone::Warn)
        } else if peak > full && full > 0.0 {
            (format!("{peak:.0} W is above the {} level ({full:.0} W): lower the limit.", r.level_text), Tone::Warn)
        } else if r.tx {
            ("Transmitting. Stop before changing the limit.".into(), Tone::Plain)
        } else if !r.operate {
            ("The limit can be set only in OPERATE.".into(), Tone::Warn)
        } else if self.showing {
            ("Start low, e.g. 10%. Then wait about 3 s for the amp's display to clear.".into(), Tone::Plain)
        } else if self.value.is_none() {
            ("Press ◀ or ▶ to show the limit for this band and level.".into(), Tone::Plain)
        } else if peak > 0.0 {
            (format!("Peak {peak:.0} W of {full:.0} W. Raise the limit in small steps if you want more."), Tone::Good)
        } else {
            ("Now transmit (CW or RTTY) and check the output.".into(), Tone::Plain)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn walks_through_the_procedure() {
        let mut a = DriveAid::default();
        let mut r = Reading { live: true, band: "40m".into(), level_text: "LOW".into(), level_watts: 500.0, operate: true, ..Default::default() };
        assert!(!a.update(&r) && !a.open);
        r.limit = Some(10);
        assert!(a.update(&r) && a.open);
        assert!(!a.update(&r), "opens once");
        assert!(a.hint(&r).0.starts_with("Start low"));
        // Closed by the user: stays closed while the amp still shows the value.
        a.open = false;
        r.limit = Some(11);
        assert!(!a.update(&r) && !a.open);
        r.limit = None;
        a.update(&r);
        r.limit = Some(12);
        assert!(a.update(&r), "opens again at the next arrow key");
        r.limit = None;
        a.update(&r);
        assert_eq!(a.value, Some(12), "kept after the amp's display clears");
        assert!(a.hint(&r).0.starts_with("Now transmit"));
        (r.tx, r.power) = (true, 300.0);
        a.update(&r);
        r.tx = false;
        r.power = 0.0;
        a.update(&r);
        assert_eq!(a.hint(&r), ("Peak 300 W of 500 W. Raise the limit in small steps if you want more.".into(), Tone::Good));
        (r.tx, r.power) = (true, 560.0);
        a.update(&r);
        assert_eq!(a.hint(&r).1, Tone::Warn);
        // Another band: its limit isn't known.
        (r.tx, r.power, r.band) = (false, 0.0, "20m".into());
        a.update(&r);
        assert_eq!((a.value, a.peak, a.open), (None, 0.0, true));
        r.live = false;
        a.update(&r);
        assert!(!a.open);
    }
}
