//! A simulated 1.3K-FA with a radio and an antenna, as a serial port named "SIM" (or "SIM:<name>").
//! Lets the dashboard be tried without an amp (spe-server --demo) and the fine-tuning be tested.
//!
//! Screens, keys and the SAVE rule follow firmware 09_11_21_B_V3; the antenna, the network and the
//! readings are a model, so its SWR values say nothing about a real station.

use crate::protocol::{LCD_FRAME_LEN, RCU_ON, STATUS};
use serde_json::{json, Value};
use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, StopBits};
use std::collections::{HashMap, VecDeque};
use std::io::{Read, Write};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

type Lc = (i32, i32, bool);

/// name, what it shows, kHz, sub-band, stored match, antenna impedance, stray L (uH), stray C on
/// the load and input side (pF), antenna SWR.
type Scene = (&'static str, &'static str, u32, usize, Lc, (f64, f64), (f64, f64, f64), f64);
const GOOD: ((f64, f64), (f64, f64, f64), f64) = ((64.4, -2.6), (0.024, 40.5, 24.4), 1.29);
const POOR: ((f64, f64), (f64, f64, f64), f64) = ((46.7, 43.5), (0.05, 40.0, 40.0), 2.4);
const SCENES: [Scene; 10] = [
    ("good", "20 m, small improvement", 14_074, 94, (10, 26, true), GOOD.0, GOOD.1, GOOD.2),
    ("poor", "40 m, poor match", 7_074, 78, (25, 88, true), POOR.0, POOR.1, POOR.2),
    ("ten", "10 m, small improvement", 28_074, 118, (8, 10, false), (128.0, -34.1), (0.058, 58.4, 0.4), 2.5),
    ("weak", "40 m, too little signal", 7_074, 78, (25, 88, true), POOR.0, POOR.1, POOR.2),
    ("cutback", "40 m, radio cuts its power", 7_074, 78, (25, 88, true), POOR.0, POOR.1, POOR.2),
    ("tuned", "20 m, already matched", 14_074, 94, (7, 16, true), GOOD.0, GOOD.1, GOOD.2),
    ("bypass", "20 m, ATU off (bypassed)", 14_074, 94, (10, 26, true), GOOD.0, GOOD.1, GOOD.2),
    ("bad", "40 m, SWR too high", 7_074, 78, (43, 60, true), (36.2, 52.0), (0.05, 40.0, 40.0), 3.3),
    ("drop", "20 m, carrier drops after 3 s", 14_074, 94, (10, 26, true), GOOD.0, GOOD.1, GOOD.2),
    ("caterror", "20 m, CAT ERROR after 3 s", 14_074, 94, (10, 26, true), GOOD.0, GOOD.1, GOOD.2),
];
const MENU: [&str; 12] =
    ["CONFIG", "ANTENNA", "CAT", "MANUAL TUNE", "DISPLAY", "BEEP", "START", "TEMP/FANS", "ALARMS LOG", "TUN ANT", "RX  ANT", "EXIT"];

#[derive(Clone, Copy, PartialEq)]
enum Screen {
    Home,
    Main(usize),
    Manual(Instant),
    Storing(Instant),
    Cat,
    Info,
}

pub struct Sim {
    scene: Scene,
    screen: Screen,
    operate: bool,
    keyed: Option<Instant>,
    cat_error: Option<Instant>,
    /// Stored matches by sub-band, and the one dialled now.
    pub stored: HashMap<usize, Lc>,
    now: Lc,
    /// Earlier settings with the time they ended: the meter lags by up to 0.3 s.
    past: VecDeque<(Instant, Lc)>,
    watts: f64,
    /// A TUNE that would have started a tune instead of saving.
    pub stray_tune: bool,
    /// Test switches: no answers at all; SAVE does nothing; keys are ignored; the frequency.
    pub dead: bool,
    pub no_save: bool,
    pub ignore_keys: bool,
    /// How long a screen takes to arrive.
    pub lcd_ms: u64,
    /// From this many seconds on the air: power and SWR times these factors.
    pub drift: Option<(f64, f64, f64)>,
    /// SWR times this until then.
    pub bias: f64,
    pub retune: Option<(u32, usize)>,
    pub keys: Vec<u8>,
    rx: Vec<u8>,
    tx: VecDeque<(Instant, Vec<u8>)>,
    noise: u32,
}

pub fn is_sim(path: &str) -> bool {
    path == "SIM" || path.starts_with("SIM:")
}

/// The simulated amp of that name, created on first use.
pub fn get(path: &str) -> Arc<Mutex<Sim>> {
    static ALL: OnceLock<Mutex<HashMap<String, Arc<Mutex<Sim>>>>> = OnceLock::new();
    ALL.get_or_init(Default::default).lock().unwrap().entry(path.into()).or_insert_with(|| Arc::new(Mutex::new(Sim::new()))).clone()
}

pub fn open(path: &str) -> serialport::Result<Box<dyn SerialPort>> {
    Ok(Box::new(Port(get(path))))
}

/// The demo's controls: {"scene": name}, {"key": true/false}; answers with the state.
pub fn control(path: &str, req: &Value) -> Value {
    let sim = get(path);
    let mut s = sim.lock().unwrap();
    if let Some(name) = req["scene"].as_str() {
        s.set_scene(name);
    }
    if let Some(on) = req["key"].as_bool() {
        s.key(on);
    }
    json!({ "ok": true, "scene": s.scene.0, "key": s.keyed.is_some(),
        "scenes": SCENES.iter().map(|x| json!({ "name": x.0, "label": x.1 })).collect::<Vec<_>>() })
}

fn pf(c: i32) -> f64 {
    [2.5, 5.0, 10.0, 20.0, 40.0, 80.0, 164.0, 328.0, 660.0, 1320.0].iter().enumerate().filter(|(i, _)| c >> i & 1 == 1).fold(0.0, |a, x| a + x.1)
}

type Z = (f64, f64);
fn inv((a, b): Z) -> Z {
    let d = a * a + b * b;
    (a / d, -b / d)
}

/// SWR at the amp of a series L with shunt C on the antenna side (Hi) or the amp side.
pub(crate) fn network(lc: Lc, load: Z, strays: (f64, f64, f64), khz: u32) -> f64 {
    let w = std::f64::consts::TAU * khz as f64 * 1e3;
    let x = w * (lc.0 as f64 * 0.05 + strays.0) * 1e-6;
    let (mut out, mut inp) = (strays.1, strays.2);
    *(if lc.2 { &mut out } else { &mut inp }) += pf(lc.1);
    let y = inv(load);
    let z = inv((y.0, y.1 + w * out * 1e-12));
    let y = inv((z.0 + x / 150.0, z.1 + x));
    let z = inv((y.0, y.1 + w * inp * 1e-12));
    let g = (((z.0 - 50.0).powi(2) + z.1.powi(2)) / ((z.0 + 50.0).powi(2) + z.1.powi(2))).sqrt();
    (1.0 + g) / (1.0 - g)
}

impl Sim {
    fn new() -> Self {
        let mut s = Sim {
            scene: SCENES[0],
            screen: Screen::Home,
            operate: false,
            keyed: None,
            cat_error: None,
            stored: HashMap::new(),
            now: (0, 0, true),
            past: VecDeque::new(),
            watts: 14.0,
            stray_tune: false,
            dead: false,
            no_save: false,
            ignore_keys: false,
            lcd_ms: 40,
            drift: None,
            bias: 1.0,
            retune: None,
            keys: Vec::new(),
            rx: Vec::new(),
            tx: VecDeque::new(),
            noise: 1,
        };
        s.set_scene("good");
        s
    }

    pub fn set_scene(&mut self, name: &str) {
        if let Some(x) = SCENES.iter().find(|x| x.0 == name) {
            self.scene = *x;
            self.stored.insert(x.3, x.4);
            self.keyed = None;
            self.retune = None;
            self.recall();
        }
    }

    pub fn key(&mut self, on: bool) {
        self.keyed = on.then(|| self.keyed.unwrap_or_else(Instant::now));
    }

    pub fn on_manual(&self) -> bool {
        matches!(self.screen, Screen::Manual(_))
    }

    /// The model's own SWR of a match, and the match stored at the start.
    pub fn true_swr(&self, lc: Lc) -> f64 {
        network(lc, self.scene.5, self.scene.6, self.scene.2)
    }
    pub fn first(&self) -> Lc {
        self.scene.4
    }

    fn place(&self) -> (u32, usize) {
        self.retune.unwrap_or((self.scene.2, self.scene.3))
    }

    fn recall(&mut self) {
        let lc = self.stored.get(&self.place().1).copied().unwrap_or((0, 0, true));
        self.dial(lc);
    }

    fn dial(&mut self, lc: Lc) {
        self.past.push_back((Instant::now(), self.now));
        self.now = lc;
    }

    /// Things that happen by themselves in some scenes.
    fn events(&mut self) {
        let on = self.keyed.is_some_and(|t| t.elapsed() > Duration::from_secs(3));
        if on && self.scene.0 == "drop" {
            self.keyed = None;
        }
        if on && self.scene.0 == "caterror" && self.cat_error.is_none() {
            self.cat_error = Some(Instant::now());
            self.screen = Screen::Home;
            self.recall();
        }
        if self.keyed.is_none() && self.cat_error.is_some_and(|t| t.elapsed() > Duration::from_secs(5)) {
            self.cat_error = None;
        }
        if let Screen::Storing(t) = self.screen {
            if t.elapsed() > Duration::from_millis(1200) {
                self.screen = Screen::Manual(Instant::now());
            }
        }
    }

    fn press(&mut self, k: u8) {
        self.keys.push(k);
        if self.ignore_keys {
            return;
        }
        self.screen = match (self.screen, k) {
            (Screen::Home, 0x0d) => {
                self.operate = !self.operate;
                Screen::Home
            }
            (Screen::Home, 0x11) if !self.operate => Screen::Main(0),
            (Screen::Home, 0x0e) => Screen::Cat,
            (Screen::Home, 0x09) => {
                self.stray_tune = true;
                Screen::Home
            }
            (Screen::Cat, 0x0e) => Screen::Info,
            (Screen::Info, 0x0e) => Screen::Home,
            (Screen::Main(i), 0x10) => Screen::Main((i + 1) % 12),
            (Screen::Main(i), 0x0f) => Screen::Main((i + 11) % 12),
            (Screen::Main(3), 0x11) => Screen::Manual(Instant::now()),
            (Screen::Main(11), 0x11) => Screen::Home,
            (Screen::Manual(_), 0x0c) => {
                self.recall();
                Screen::Home
            }
            (Screen::Manual(_), 0x09) if self.keyed.is_none() => {
                self.stray_tune = true;
                self.screen
            }
            (Screen::Manual(_), 0x09) if !self.no_save && self.scene.7 < 3.52 => {
                self.stored.insert(self.place().1, self.now);
                Screen::Storing(Instant::now())
            }
            (s @ Screen::Manual(_), _) if self.scene.0 == "bypass" => s,
            (Screen::Manual(t), _) => {
                let (l, c, _) = self.now;
                let (dl, dc) = match k {
                    0x05 => (-1, 0),
                    0x06 => (1, 0),
                    0x07 => (0, -1),
                    0x08 => (0, 1),
                    0x18 => (0, -50),
                    0x19 => (0, 50),
                    0x1a => (0, -10),
                    0x1b => (0, 10),
                    0x1c => (-10, 0),
                    0x1d => (10, 0),
                    0x1e => (-5, 0),
                    0x1f => (5, 0),
                    _ => (0, 0),
                };
                self.dial(((l + dl).clamp(0, 127), (c + dc).clamp(0, 1023), self.now.2));
                Screen::Manual(t)
            }
            (s, 0x0c) if s != Screen::Home => Screen::Home,
            (s, _) => s,
        };
    }

    fn rand(&mut self) -> f64 {
        self.noise = self.noise.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        self.noise as f64 / u32::MAX as f64 - 0.5
    }

    /// The meter reads two 8-bit detectors: SWR comes in steps, coarser at low power.
    fn meter(&mut self) -> (f64, f64) {
        while self.past.len() > 1 && self.past[0].0.elapsed() > Duration::from_secs(2) {
            self.past.pop_front();
        }
        let lag = Duration::from_millis(250);
        let lc = self.past.iter().find(|p| p.0.elapsed() < lag).map(|p| p.1).unwrap_or(self.now);
        let swr = network(lc, self.scene.5, self.scene.6, self.place().0);
        let watts = if self.scene.0 == "cutback" { self.watts * (1.6 / swr).min(1.0).powf(1.5) } else { self.watts };
        let late = self.keyed.map_or(0.0, |t| t.elapsed().as_secs_f64());
        let (watts, swr) = match self.drift.filter(|d| late > d.0) {
            Some(d) => (watts * d.1, (swr * d.2).max(1.0)),
            None => (watts, swr * self.bias),
        };
        let amp = (watts / 0.01853).sqrt();
        let amp = if self.scene.0 == "weak" { 16.0 } else { amp };
        let watts = if self.scene.0 == "weak" { 0.0 } else { watts };
        let (g, noise) = ((swr - 1.0) / (swr + 1.0), self.rand() * 0.6);
        let (f, q) = ((amp * 1.65).floor(), (amp * 1.65 * g + noise).max(0.0).floor());
        (watts, if f < 26.0 { 0.0 } else { ((f + q) * 100.0 / (f - q)).floor() / 100.0 })
    }

    fn status(&mut self) -> Vec<u8> {
        let on = self.keyed.is_some();
        let off = self.scene.0 == "bypass";
        let (w, atu) = if on { self.meter() } else { (0.0, 0.0) };
        let atu = if off { 0.0 } else { atu };
        let ant = if on { self.scene.7 } else { 0.0 };
        let band = match self.place().0 { 7_000..=7_400 => "03", 14_000..=14_400 => "05", 28_000..=29_700 => "09", _ => "00" };
        let mut t = format!(",13K,{},{},A,1,{band},1{},0r,L,{:04},{atu:5.2},{ant:5.2}, 0.0, 0.0, 25,000,000,N,N,",
            if self.operate { 'O' } else { 'S' }, if on { 'T' } else { 'R' }, if off { 'b' } else { 'a' }, w.round() as u32).into_bytes();
        t.resize(67, b' ');
        let sum: u32 = t.iter().map(|b| *b as u32).sum();
        let mut f = vec![0xaa, 0xaa, 0xaa, 0x43];
        f.extend(t);
        f.extend([sum as u8, (sum >> 8) as u8, b',', 13, 10]);
        f
    }

    fn lcd(&self) -> Vec<u8> {
        let mut r = vec![String::new(); 8];
        let mut mark = [0u8; 40];
        r[6] = "IN  BAND ANT BNK  CAT   OUT   SWR   TEMP".into();
        let (khz, row) = self.place();
        match self.screen {
            Screen::Home => {
                r[1] = format!("{:23}EXPERT 1.3K-FA", if self.cat_error.is_some() { "   CAT ERROR" } else { "" });
                r[2] = format!("{:23}Solid State", "");
                r[4] = format!("{:16}{}", "", if self.operate { "Operate" } else { "Standby" });
            }
            Screen::Main(at) => {
                r[0] = "       SETUP OPTIONS vs. INPUT 1".into();
                for (i, m) in MENU.iter().enumerate() {
                    let (y, x) = (1 + i % 4, 1 + 14 * (i / 4));
                    r[y] = format!("{:<x$}{m}", r[y]);
                    if i == at {
                        mark[x..x + m.len()].iter_mut().for_each(|b| *b |= 1 << y);
                    }
                }
                r[6].clear();
                r[7] = " [  ][  ]:SELECT          [SET]:CONFIRM".into();
            }
            Screen::Manual(t) => {
                r[0] = "        MANUAL TUNE ON BANK \"A\"".into();
                if t.elapsed() > Duration::from_millis(150) {
                    let tx = self.keyed.is_some();
                    r[1] = format!(" {} {:6.3} MHz          SUB-BAND: {row}", if tx { "FREQ:" } else { "CAT: " }, khz as f64 / 1000.0);
                    r[2] = format!(" [ L]                 [L ]  {:5.2} ~H", self.now.0 as f64 * 0.05);
                    r[3] = format!(" [ C]                 [C ] {:6.1} pF({})", pf(self.now.1), if self.now.2 { "Hi" } else { "Lo" });
                    r[4] = format!(" [TUNE]:{}      SWR ANT: {}", if tx { "SAVE  " } else { "TUNING" },
                        if tx { format!("{:5.2}", self.scene.7) } else { "--.--".into() });
                }
            }
            Screen::Storing(_) => {
                r[0] = "        MANUAL TUNE ON BANK \"A\"".into();
                r[2] = "             STORING DATA!".into();
            }
            Screen::Cat => r[0] = "           CAT SETTING REPORT".into(),
            Screen::Info => {
                r[0] = "              SYSTEM INFO".into();
                r[1] = "             EXPERT 1.3K-FA".into();
                r[2] = "             09_11_21_B_V3".into();
                r[3] = "             Second Series".into();
                r[4] = "           IP ADDR: 0.0.0.0".into();
            }
        }
        // Flag 0x20 clear = a menu is open.
        let mut f = vec![0xaa, 0xaa, 0xaa, 0x6a, 1, 149, 254, 1, if matches!(self.screen, Screen::Main(_) | Screen::Manual(_) | Screen::Storing(_)) { 0xd8 } else { 0xf8 }];
        for row in &r {
            // '~' stands for the amp's own micro sign.
            f.extend(format!("{row:<40}").bytes().take(40).map(|b| if b == b'~' { 128 } else { b - 32 }));
        }
        f.extend(mark);
        let sum: u32 = f[7..].iter().map(|b| *b as u32).sum();
        f.extend([sum as u8, (sum >> 8) as u8]);
        debug_assert_eq!(f.len(), LCD_FRAME_LEN);
        f
    }

    fn take(&mut self) {
        while self.rx.len() >= 6 {
            if self.rx[..4] != [0x55, 0x55, 0x55, 1] {
                self.rx.remove(0);
                continue;
            }
            let k = self.rx[4];
            self.rx.drain(..6);
            if self.dead {
                continue;
            }
            self.events();
            let (ms, reply) = match k {
                STATUS => (15, self.status()),
                RCU_ON => (self.lcd_ms, self.lcd()),
                k => {
                    self.press(k);
                    (10, vec![0xaa, 0xaa, 0xaa, 1, k, k])
                }
            };
            self.tx.push_back((Instant::now() + Duration::from_millis(ms), reply));
        }
    }
}

struct Port(Arc<Mutex<Sim>>);

impl Read for Port {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        let until = Instant::now() + Duration::from_millis(10);
        loop {
            {
                let mut s = self.0.lock().unwrap();
                if let Some((at, b)) = s.tx.front_mut() {
                    if *at <= Instant::now() {
                        let n = b.len().min(buf.len());
                        buf[..n].copy_from_slice(&b[..n]);
                        b.drain(..n);
                        if b.is_empty() {
                            s.tx.pop_front();
                        }
                        return Ok(n);
                    }
                }
            }
            if Instant::now() > until {
                return Err(std::io::ErrorKind::TimedOut.into());
            }
            std::thread::sleep(Duration::from_millis(2));
        }
    }
}

impl Write for Port {
    fn write(&mut self, b: &[u8]) -> std::io::Result<usize> {
        let mut s = self.0.lock().unwrap();
        s.rx.extend(b);
        s.take();
        Ok(b.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

#[rustfmt::skip]
impl SerialPort for Port {
    fn name(&self) -> Option<String> { Some("SIM".into()) }
    fn baud_rate(&self) -> serialport::Result<u32> { Ok(115_200) }
    fn data_bits(&self) -> serialport::Result<DataBits> { Ok(DataBits::Eight) }
    fn flow_control(&self) -> serialport::Result<FlowControl> { Ok(FlowControl::None) }
    fn parity(&self) -> serialport::Result<Parity> { Ok(Parity::None) }
    fn stop_bits(&self) -> serialport::Result<StopBits> { Ok(StopBits::One) }
    fn timeout(&self) -> Duration { Duration::from_millis(10) }
    fn set_baud_rate(&mut self, _: u32) -> serialport::Result<()> { Ok(()) }
    fn set_data_bits(&mut self, _: DataBits) -> serialport::Result<()> { Ok(()) }
    fn set_flow_control(&mut self, _: FlowControl) -> serialport::Result<()> { Ok(()) }
    fn set_parity(&mut self, _: Parity) -> serialport::Result<()> { Ok(()) }
    fn set_stop_bits(&mut self, _: StopBits) -> serialport::Result<()> { Ok(()) }
    fn set_timeout(&mut self, _: Duration) -> serialport::Result<()> { Ok(()) }
    fn write_request_to_send(&mut self, _: bool) -> serialport::Result<()> { Ok(()) }
    fn write_data_terminal_ready(&mut self, _: bool) -> serialport::Result<()> { Ok(()) }
    fn read_clear_to_send(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_data_set_ready(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_ring_indicator(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_carrier_detect(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn bytes_to_read(&self) -> serialport::Result<u32> { Ok(0) }
    fn bytes_to_write(&self) -> serialport::Result<u32> { Ok(0) }
    fn clear(&self, _: ClearBuffer) -> serialport::Result<()> { Ok(()) }
    fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> { Ok(Box::new(Port(self.0.clone()))) }
    fn set_break(&self) -> serialport::Result<()> { Ok(()) }
    fn clear_break(&self) -> serialport::Result<()> { Ok(()) }
}
