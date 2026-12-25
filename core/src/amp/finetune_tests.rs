//! Fine-tuning against the simulated amp (crate::simamp), in real time.
use super::*;
use crate::simamp;

struct Rig {
    name: String,
    ctl: Sender<Ctl>,
    out: Arc<Out>,
    dir: PathBuf,
}

impl Rig {
    fn new(scene: &str, name: &str) -> Self {
        let port = format!("SIM:{name}");
        simamp::get(&port).lock().unwrap().set_scene(scene);
        let dir = std::env::temp_dir().join(format!("spe-ft-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let out = Arc::new(Out { latest: Mutex::new(String::new()), feed: broadcast::channel(256).0 });
        let cfg = Config { serial_port: port.clone(), amp_protocol: "fa".into(), ..Config::default() };
        let ctl = spawn(cfg, dir.join("config.json"), out.clone(), Host { about: json!({}), service: false }).0;
        let r = Rig { name: port, ctl, out, dir };
        r.until("online", |v| v["online"] == true && !v["status"].is_null());
        r
    }
    fn sim<T>(&self, f: impl FnOnce(&mut simamp::Sim) -> T) -> T {
        f(&mut simamp::get(&self.name).lock().unwrap())
    }
    fn state(&self) -> Value {
        serde_json::from_str(&self.out.latest.lock().unwrap()).unwrap_or_default()
    }
    fn until(&self, what: &str, f: impl Fn(&Value) -> bool) -> Value {
        let end = Instant::now() + Duration::from_secs(60);
        loop {
            let v = self.state();
            if f(&v) {
                return v["fineTune"].clone();
            }
            assert!(Instant::now() < end, "{}: waiting for {what}: {}", self.name, v["fineTune"]);
            std::thread::sleep(Duration::from_millis(20));
        }
    }
    fn phase(&self, p: &str) -> Value {
        self.until(p, |v| {
            let f = &v["fineTune"];
            assert!(f["phase"] == p || f["running"] != false, "ended early: {f}");
            f["phase"] == p
        })
    }
    fn end(&self) -> Value {
        // What the user does when told to: stop transmitting.
        self.until("the end", |v| {
            if v["fineTune"]["stopTx"] == true {
                self.sim(|s| s.key(false));
            }
            v["fineTune"]["running"] == false
        })
    }
    fn ask(&self, make: impl FnOnce(oneshot::Sender<Value>) -> Ctl) -> Value {
        let (tx, rx) = oneshot::channel();
        self.ctl.send(make(tx)).unwrap();
        rx.blocking_recv().unwrap()
    }
    fn act(&self, a: &str) -> Value {
        self.ask(|r| Ctl::FineTune(json!({ "action": a }), r))
    }
    /// Start and transmit when asked.
    fn go(&self) {
        assert_eq!(self.act("start")["ok"], true);
        self.phase("waiting");
        self.sim(|s| s.key(true));
    }
    /// The stored match is as before, the amp is off the page and no tune was started.
    fn untouched(&self, lc: (i32, i32, bool)) {
        self.sim(|s| {
            assert!(s.stored.values().any(|v| *v == lc), "{:?}", s.stored);
            assert_eq!(s.stored.len(), if s.stored.contains_key(&94) && lc.0 != 10 && lc.0 != 7 { 2 } else { 1 });
            assert!(!s.stray_tune && !s.on_manual());
            assert!(!s.keys.contains(&TUNE));
        });
    }
}

impl Drop for Rig {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.dir);
    }
}

#[test]
fn finds_saves_and_puts_back() {
    let r = Rig::new("good", "save");
    r.go();
    r.phase("searching");
    // Everything else is refused at once, not queued.
    let t = Instant::now();
    assert_eq!(r.ask(|x| Ctl::Cmd("operate".into(), x))["ok"], false);
    assert_eq!(r.act("start")["ok"], false);
    assert_eq!(r.act("save")["ok"], false);
    assert!(t.elapsed() < Duration::from_millis(700));
    // One carrier for everything: it is saved before the radio stops.
    let f = r.end();
    assert_eq!(f["phase"], "saved", "{f}");
    assert!(f["best"]["swr"].as_f64().unwrap() < 1.15 && f["storedSwr"].as_f64().unwrap() > 1.2, "{f}");
    let new = r.sim(|s| s.stored[&94]);
    assert!(new.0 < 10 && !r.sim(|s| s.stray_tune || s.on_manual()));
    let h = r.act("history")["history"].clone();
    assert_eq!((h[0]["saved"].clone(), h[0]["old"]["c"].clone()), (json!(true), json!(65.0)));

    // And back to the old match.
    let at = h[0]["at"].clone();
    assert_eq!(r.ask(|x| Ctl::FineTune(json!({ "action": "putback", "at": at }), x))["ok"], true);
    r.phase("waiting");
    r.sim(|s| s.key(true));
    assert_eq!(r.end()["phase"], "saved");
    assert_eq!(r.sim(|s| s.stored[&94]), (10, 26, true));
}

#[test]
fn poor_match() {
    let r = Rig::new("poor", "poor");
    r.go();
    let f = r.end();
    assert!(f["phase"] == "saved" && f["storedSwr"].as_f64().unwrap() > 2.0 && f["best"]["swr"].as_f64().unwrap() < 1.4, "{f}");
    assert_ne!(r.sim(|s| s.stored[&78]), (25, 88, true));
}

/// The radio cuts its power on the poor stored match and gives more on the new one, so the two
/// can't be compared: nothing is saved.
#[test]
fn power_cutback() {
    let r = Rig::new("cutback", "cutback");
    r.go();
    let f = r.end();
    eprintln!("{f}");
    assert!(f["phase"] != "saved" || truth(&r, 78) < 0.0, "{f}");
}

/// SWR of what is stored now less that of the stored match at the start.
fn truth(r: &Rig, row: usize) -> f64 {
    r.sim(|s| s.true_swr(s.stored[&row]) - s.true_swr(s.first()))
}

/// Never a worse match: whatever happens to the power or the SWR, and whenever.
#[test]
fn never_saves_worse() {
    let mut runs = Vec::new();
    for (scene, row) in [("good", 94), ("tuned", 94), ("ten", 118)] {
        for (watts, bias, swr) in [(0.3, 1.0, 1.0), (1.0, 1.0, 1.3), (1.0, 1.0, 0.8), (0.5, 1.2, 1.0), (1.8, 1.0, 0.9), (1.0, 1.25, 1.0), (1.0, 1.1, 1.0)] {
            for at in 1..=12 {
                runs.push((scene, row, watts, bias, swr, at as f64 * 0.9));
            }
        }
    }
    let saved = std::thread::scope(|t| {
        let all: Vec<_> = runs.iter().enumerate().map(|(i, &(scene, row, watts, bias, swr, at))| t.spawn(move || {
            let r = Rig::new(scene, &format!("w{i}"));
            r.sim(|s| (s.drift, s.bias) = (Some((at, watts, swr)), bias));
            r.go();
            let f = r.end();
            let d = truth(&r, row);
            assert!(d <= 0.0 && (f["phase"] == "saved") == (d != 0.0), "{scene} {watts} {bias} {swr} at {at}: worse by {d:.3}: {f}");
            f["phase"] == "saved"
        })).collect();
        all.into_iter().map(|h| h.join().unwrap()).filter(|x| *x).count()
    });
    eprintln!("{saved} of {} saved, none worse", runs.len());
    assert!(saved > 0);
}

#[test]
fn saving_rule() {
    let r = |mean: f64, watts: f64| Reading { mean, min: mean - 0.01, max: mean + 0.01, watts };
    let ok = |a: &[Reading], b: Reading, found: f64| worth_saving(a, &b, found).is_ok();
    assert!(ok(&[r(1.33, 5.0), r(1.33, 5.0)], r(1.04, 5.0), 1.04));
    assert!(ok(&[r(1.59, 3.0), r(1.59, 2.0)], r(1.31, 3.0), 1.31));
    for (what, a, b, found) in [
        ("equal", [r(1.3, 5.0), r(1.3, 5.0)], r(1.3, 5.0), 1.3),
        ("worse", [r(1.2, 5.0), r(1.2, 5.0)], r(1.4, 5.0), 1.1),
        ("one reading step", [r(1.25, 3.0), r(1.25, 3.0)], r(1.22, 3.0), 1.22),
        ("worse than one of the two", [r(1.4, 5.0), r(1.2, 5.0)], r(1.25, 5.0), 1.25),
        ("no power", [r(1.95, 0.0), r(1.95, 0.0)], r(1.76, 0.0), 1.76),
        ("power fell", [r(1.5, 14.0), r(1.5, 14.0)], r(1.1, 6.0), 1.1),
        ("power rose", [r(1.5, 5.0), r(1.5, 5.0)], r(1.1, 14.0), 1.1),
        ("the new one moved", [r(1.3, 5.0), r(1.3, 5.0)], r(1.1, 5.0), 1.28),
        ("the stored one moved", [r(1.3, 5.0), r(1.5, 5.0)], r(1.2, 5.0), 1.2),
        ("no reading", [r(1.3, 5.0), r(1.3, 5.0)], Reading { mean: 0.0, min: 0.0, max: 0.0, watts: 5.0 }, 1.0),
    ] {
        assert!(!ok(&a, b, found), "{what}");
    }
    assert!(!ok(&[], r(1.0, 5.0), 1.0));
}

fn stops(scene: &str, lc: (i32, i32, bool), why: &str) {
    let r = Rig::new(scene, scene);
    r.go();
    let f = r.end();
    assert!(f["phase"] == "failed" && f["error"].as_str().unwrap().contains(why), "{f}");
    r.untouched(lc);
}

#[test]
fn stops_when_the_carrier_drops() {
    stops("drop", (10, 26, true), "carrier stopped");
}
#[test]
fn stops_on_cat_error() {
    stops("caterror", (10, 26, true), "CAT ERROR");
}
#[test]
fn stops_on_high_swr() {
    stops("bad", (43, 60, true), "too high");
}
#[test]
fn refuses_with_the_atu_off() {
    let r = Rig::new("bypass", "bypass");
    let v = r.act("start");
    assert!(v["ok"] == false && v["error"].as_str().unwrap().contains("bypassed"), "{v}");
    assert!(r.sim(|s| s.keys.is_empty()));
}
#[test]
fn nothing_better() {
    let r = Rig::new("tuned", "tuned");
    r.go();
    assert_eq!(r.end()["phase"], "nobetter");
    r.untouched((7, 16, true));
}

#[test]
fn stop_button_and_refusals() {
    let r = Rig::new("good", "stop");
    r.sim(|s| s.key(true));
    r.until("tx", |v| v["status"]["tx"] == true);
    assert_eq!(r.act("start")["ok"], false);
    r.sim(|s| s.key(false));
    r.until("rx", |v| v["status"]["tx"] == false);
    r.go();
    r.phase("searching");
    assert_eq!(r.act("stop")["ok"], true);
    let f = r.end();
    assert_eq!((f["phase"].clone(), f["error"].clone()), (json!("failed"), json!("STOP was pressed")));
    r.untouched((10, 26, true));
}

#[test]
fn memory_changes_and_lost_keys() {
    let r = Rig::new("good", "row");
    r.go();
    r.phase("searching");
    std::thread::sleep(Duration::from_millis(1500));
    r.sim(|s| s.retune = Some((14_101, 95)));
    let f = r.end();
    assert!(f["error"].as_str().unwrap().contains("memory"), "{f}");
    r.sim(|s| assert!(s.stored[&94] == (10, 26, true) && !s.stray_tune && !s.on_manual() && !s.keys.contains(&TUNE)));

    // A memory held for another frequency: refused before any L or C key.
    let r = Rig::new("good", "held");
    r.sim(|s| s.retune = Some((14_101, 94)));
    r.act("start");
    assert!(r.end()["error"].as_str().unwrap().contains("another frequency"));
    r.untouched((10, 26, true));

    let r = Rig::new("good", "lost");
    r.go();
    r.phase("searching");
    r.sim(|s| s.ignore_keys = true);
    let end = Instant::now() + Duration::from_secs(10);
    while !r.sim(|s| s.keys.iter().any(|k| [5, 6, 7, 8, 26, 27].contains(k))) && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(20));
    }
    std::thread::sleep(Duration::from_millis(900));
    r.sim(|s| s.ignore_keys = false);
    assert!(r.end()["error"].as_str().unwrap().contains("ignored a key"));
    r.untouched((10, 26, true));
}

#[test]
fn link_lost() {
    let r = Rig::new("good", "link");
    r.go();
    r.phase("searching");
    std::thread::sleep(Duration::from_millis(2500));
    r.sim(|s| s.dead = true);
    std::thread::sleep(Duration::from_secs(4));
    r.sim(|s| s.dead = false);
    let f = r.end();
    assert!(f["phase"] == "failed" && f["error"].as_str().unwrap().contains("stopped answering"), "{f}");
    r.untouched((10, 26, true));
}

#[test]
fn a_save_that_does_not_happen() {
    let r = Rig::new("good", "nosave");
    r.sim(|s| s.no_save = true);
    r.go();
    let f = r.end();
    assert!(f["phase"] == "failed" && f["error"].as_str().unwrap().contains("did not save"), "{f}");
    assert_eq!(r.act("history")["history"][0]["saved"], false);
}

/// The page as a real 1.3K-FA showed it on 2026-12-25 (the micro sign is one of its own glyphs).
#[test]
fn reads_the_real_page() {
    let mut f = vec![0u8; 9];
    for r in ["        MANUAL TUNE ON BANK \"A\"", " CAT:  14.074 MHz           SUB-BAND: 94", " [ L]                 [L ]   0.50 ~H",
        " [ C]                 [C ]   65.0 pF(Hi)", " [TUNE]:TUNING      SWR ANT: --.--", "", "", ""] {
        f.extend(format!("{r:<40}").bytes().map(|b| if b == b'~' { 128 } else { b - 32 }));
    }
    f.extend([0; 40]);
    let p = page(&f).unwrap();
    assert_eq!(p, Page { khz: Some(14_074), row: Some(94), lc: Some(Lc { l: 10, c: 26, hi: true }), save: false });
    assert_eq!(check_row(&p), Ok((14_074, 94)));
}

#[test]
fn capacitance_and_rows() {
    for c in 0..1024 {
        assert_eq!(c_index(Lc { l: 0, c, hi: false }.pf()), Some(c));
    }
    assert_eq!(c_index(161.0), None);
    assert!(ROWS.windows(2).all(|w| w[0].1 < w[1].0));
    assert_eq!(ROWS[94], (14_050, 14_099));
}

/// Search quality on many random antennas, with the time each step takes on the air.
#[test]
fn search_quality() {
    struct Net {
        load: (f64, f64),
        khz: u32,
        at: (i32, i32),
        home: (i32, i32),
        air: f64,
    }
    impl Meter for Net {
        fn measure(&mut self, l: i32, c: i32) -> R<f64> {
            // A real 1.3K-FA took about 0.75 s a setting plus 0.6 s a key when the screen was read
            // twice for each; now it is read once.
            self.air += 0.95 + 0.4 * keys_between(self.at, (l, c)) as f64;
            self.at = (l, c);
            let v = simamp::network((l, c, true), self.load, (0.05, 40.0, 40.0), self.khz);
            Ok((v / 0.04).round() * 0.04)
        }
        fn more(&self, to: (i32, i32), best: (i32, i32)) -> bool {
            self.air + trip(self.at, to, self.home, best, 0.4, 0.95) < SEARCH_AIR
        }
    }
    let mut seed = 7u32;
    let mut rnd = |a: f64, b: f64| {
        seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        a + (b - a) * seed as f64 / u32::MAX as f64
    };
    for khz in [1_850, 3_600, 7_074, 14_074, 18_100, 21_200, 28_400, 50_300] {
        let (mut got, mut air, mut worst_start) = (Vec::new(), Vec::new(), 0f64);
        while got.len() < 200 {
            let g = rnd(0.05, 0.5);
            let a = rnd(0.0, std::f64::consts::TAU);
            let (x, y) = (g * a.cos(), g * a.sin());
            let d = (1.0 - x).powi(2) + y * y;
            let load = (50.0 * (1.0 - x * x - y * y) / d, 100.0 * y / d);
            let start = (rnd(0.0, 60.0) as i32, rnd(0.0, 500.0) as i32);
            let mut n = Net { load, khz, at: start, home: start, air: 0.0 };
            let first = n.measure(start.0, start.1).unwrap();
            if !(1.2..5.0).contains(&first) {
                continue;
            }
            n.air = 0.0;
            let f = search(&mut n, &mut Vec::new(), start.0, start.1, khz).unwrap();
            n.measure(start.0, start.1).unwrap();
            n.measure(f.l, f.c).unwrap();
            assert!(f.swr <= first);
            worst_start = worst_start.max(first);
            got.push((f.swr, first));
            air.push(n.air);
        }
        got.sort_by(|a, b| a.0.total_cmp(&b.0));
        air.sort_by(|a, b| a.total_cmp(b));
        let mut mild: Vec<f64> = got.iter().filter(|g| g.1 <= 2.0).map(|g| g.0).collect();
        mild.sort_by(f64::total_cmp);
        eprintln!("{khz}: from 2.0 or less: median {:.2}, 90% {:.2}", mild[mild.len() / 2], mild[mild.len() * 9 / 10]);
        eprintln!("{khz}: found median {:.2}, 90% {:.2}, max {:.2} (start max {worst_start:.2}); air median {:.0} s, max {:.0} s", got[100].0, got[180].0, got[199].0, air[100], air[199]);
        assert!(air[199] < 23.5);
    }
}

#[test]
fn keys_and_steps() {
    let count = |mut a: i32, b: i32| {
        let mut n = 0;
        while a != b {
            a += next_key(a, b, 1023, &C_KEYS).1;
            assert!((0..=1023).contains(&a));
            n += 1;
        }
        n
    };
    assert_eq!((count(10, 18), count(100, 140), count(20, 15), count(0, 8), count(1020, 1015), count(3, 0)), (3, 2, 5, 3, 5, 3));
    assert_eq!(format!("{}", Lc { l: 0, c: 0, hi: true }), "0.00 uH, 0.0 pF Hi");
}

#[test]
fn refuses_too_little_signal() {
    stops("weak", (25, 88, true), "too little signal");
}

#[test]
fn ten_metres_with_a_slow_screen() {
    let r = Rig::new("ten", "ten");
    r.sim(|s| s.lcd_ms = 180);
    r.go();
    let f = r.end();
    assert!(f["phase"] == "saved" && truth(&r, 118) < 0.0, "{f}");
}

#[test]
fn goes_on_after_the_time_ran_out() {
    let r = Rig::new("poor", "more");
    // Slow enough that one carrier is not enough.
    r.sim(|s| s.lcd_ms = 420);
    r.go();
    let f = r.end();
    assert!(f["complete"] == false && f["phase"] == "saved", "{f}");
    let at = |s: &Value| (s["l"].to_string(), s["c"].to_string());
    let tried: Vec<_> = f["steps"].as_array().unwrap().iter().map(at).collect();
    let was = truth(&r, 78);
    assert_eq!(r.ask(|x| Ctl::FineTune(json!({ "action": "start", "continue": true }), x))["ok"], true);
    r.phase("waiting");
    r.sim(|s| s.key(true));
    let f = r.end();
    let (stored, best) = (at(&f["stored"]), at(&f["best"]));
    let again: Vec<_> = f["steps"].as_array().unwrap().iter().map(at).filter(|s| *s != stored && *s != best && tried.contains(s)).collect();
    assert!(again.is_empty() && f["steps"].as_array().unwrap().len() > 3, "{again:?} {f}");
    assert!(truth(&r, 78) <= was);
}

/// Two windows: the second can look and stop, but not start. Without a sign of life from the one
/// that started it, the run ends unsaved.
#[test]
fn two_windows_and_a_lost_one() {
    let r = Rig::new("good", "windows");
    let ask = |a: &str, w: &str| r.ask(|x| Ctl::FineTune(json!({ "action": a, "window": w }), x));
    assert_eq!(ask("start", "one")["ok"], true);
    r.phase("waiting");
    // Longer than the limit, kept alive.
    for _ in 0..14 {
        assert_eq!(ask("watch", "one")["ok"], true);
        assert_eq!(ask("start", "two")["ok"], false);
        assert!(ask("history", "two")["history"].is_array());
        std::thread::sleep(Duration::from_millis(500));
    }
    assert_eq!(r.state()["fineTune"]["phase"], "waiting");
    r.sim(|s| s.lcd_ms = 300);
    r.sim(|s| s.key(true));
    // Now only the other window is heard.
    let f = r.until("the end", |v| {
        ask("watch", "two");
        if v["fineTune"]["stopTx"] == true {
            r.sim(|s| s.key(false));
        }
        v["fineTune"]["running"] == false
    });
    assert!(f["phase"] == "failed" && f["error"].as_str().unwrap().contains("lost its connection"), "{f}");
    r.untouched((10, 26, true));

    assert_eq!(ask("start", "two")["ok"], true);
    assert_eq!(ask("stop", "one")["ok"], true);
    assert!(r.end()["error"].as_str().unwrap().contains("STOP"));
}
