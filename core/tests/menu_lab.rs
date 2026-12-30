//! Runs the Rust menu engine against SPE Menu Lab through tools/menu-settings/lab_bridge.py, with
//! the same 66 recorded trials as the Python engine (tools/menu-settings/test_lab.py).
//! Skipped unless SPE_LAB points at Menu Lab 1.0.1+ with its firmware. MENU_LAB_BUILDS limits
//! the builds, e.g. "0,4,9".

use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};

use spe_core::menu::{engine::Snap, Changes, Device, Engine, Library, MenuError, Result};

struct Lab {
    child: Child,
    tx: ChildStdin,
    rx: BufReader<ChildStdout>,
    frame: Vec<u8>,
}

fn tools() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../tools/menu-settings")
}

impl Lab {
    fn open(build: usize, eeprom: &Path) -> Lab {
        Self::fixture(build, eeprom, None)
    }
    fn fixture(build: usize, eeprom: &Path, series: Option<u8>) -> Lab {
        let mut child = Command::new(std::env::var("PYTHON").unwrap_or("python3".into()))
            .arg("lab_bridge.py")
            .arg(build.to_string())
            .arg(eeprom)
            .args(series.map(|s|s.to_string()))
            .current_dir(tools())
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("start lab bridge");
        let tx = child.stdin.take().unwrap();
        let rx = BufReader::new(child.stdout.take().unwrap());
        let mut lab = Lab { child, tx, rx, frame: vec![] };
        lab.frame = lab.call("s").unwrap();
        lab
    }
    fn line(&mut self, cmd: &str) -> String {
        writeln!(self.tx, "{cmd}").unwrap();
        self.tx.flush().unwrap();
        let mut s = String::new();
        self.rx.read_line(&mut s).unwrap();
        s.trim().to_string()
    }
    fn call(&mut self, cmd: &str) -> Result<Vec<u8>> {
        let s = self.line(cmd);
        if let Some(e) = s.strip_prefix("E ") {
            return Err(MenuError::Abort(format!("lab: {e}")));
        }
        Ok((0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap()).collect())
    }
    fn writes(&mut self) -> usize {
        self.line("w").parse().unwrap()
    }
}

impl Drop for Lab {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Device for Lab {
    fn press(&mut self, key: u8) -> Result<Vec<u8>> {
        self.frame = self.call(&format!("p {key:02x}"))?;
        Ok(self.frame.clone())
    }
    fn screen(&mut self) -> Result<Vec<u8>> {
        Ok(self.frame.clone())
    }
    fn after_store(&mut self) -> Result<Vec<u8>> {
        self.frame = self.call("a")?;
        Ok(self.frame.clone())
    }
}

fn builds() -> Option<Vec<usize>> {
    std::env::var("SPE_LAB").ok()?;
    Some(match std::env::var("MENU_LAB_BUILDS") {
        Ok(s) => s.split(',').map(|x| x.trim().parse().unwrap()).collect(),
        Err(_) => Library::all().into_iter().map(|l| l.build).collect(),
    })
}

fn engine(build: usize, path: &Path) -> Engine<Lab> {
    Engine::new(Lab::open(build, path), Library::by_build(build).unwrap())
}

fn run_build(build: usize) -> (usize, usize) {
    let cases: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(tools().join("original_trials.json")).unwrap()).unwrap();
    let (mut ok, mut refused) = (0, 0);
    for case in &cases.as_array().unwrap()[build * 6..build * 6 + 6] {
        let seed = case["seed"].as_u64().unwrap();
        let dir = std::env::temp_dir().join(format!("menu-lab-{}-{seed}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("ee.json");
        let _ = std::fs::remove_file(&path);
        let mut eng = engine(build, &path);
        let snap: Snap = eng.read().unwrap();
        let mut ch = Changes::new();
        for t in case["targets"].as_array().unwrap() {
            let t: Vec<String> = t.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
            ch.insert((t[0].clone(), t[1].clone()), t[2].clone());
        }
        let result = match eng.apply(&ch) {
            Err(MenuError::Conflict(_)) => {
                assert_eq!(eng.dev.writes(), 0, "seed {seed}: conflict after writes");
                refused += 1;
                "Conflict"
            }
            Err(e) => panic!("seed {seed}: {e}"),
            Ok(()) => {
                for now in [eng.read().unwrap().pages, engine(build, &path).read().unwrap().pages] {
                    for ((p, k), v) in &ch {
                        let got = now.get(p).cloned().flatten().and_then(|m| m.get(k).cloned());
                        assert_eq!(got.as_deref(), Some(v.as_str()), "seed {seed}: {p}/{k}");
                    }
                }
                ok += 1;
                "ok"
            }
        };
        assert_eq!(result, case["expected"].as_str().unwrap(), "seed {seed}");
        let r = engine(build, &path).restore(&snap, 4).unwrap();
        assert!(r.unverifiable.is_empty(), "seed {seed}: unverifiable {:?}", r.unverifiable);
        let fin = engine(build, &path).read().unwrap().pages;
        assert_eq!(snap.pages, fin, "seed {seed}: not restored");
        let _ = std::fs::remove_dir_all(&dir);
    }
    eprintln!("build {build}: {ok} applied, {refused} refused, 6 restored");
    (ok, refused)
}

#[test]
fn recorded_trials_match_python_engine() {
    let Some(list) = builds() else {
        eprintln!("SPE_LAB not set: skipping Menu Lab tests");
        return;
    };
    let handles: Vec<_> = list.into_iter().filter(|&b| b<11).map(|b| std::thread::spawn(move || run_build(b))).collect();
    let (mut ok, mut refused) = (0, 0);
    for h in handles {
        let (a, r) = h.join().unwrap();
        ok += a;
        refused += r;
    }
    eprintln!("{} trials: {ok} applied, {refused} refused, all restored", ok + refused);
}

fn ch(items: &[(&str, &str, &str)]) -> Changes {
    items.iter().map(|(p, k, v)| ((p.to_string(), k.to_string()), v.to_string())).collect()
}

/// Port of tools/menu-settings/test_scopes.py: swaps, bypass, both banks / both 2K inputs,
/// refusal of an incomplete backup, hidden ANT5/6 loss and recovery, the 2K COMBINER lock.
fn scopes_build(build: usize) {
    use spe_core::menu::planner::{phase, COMBINER, CONFIG, MODES};
    use spe_core::menu::screen::rows;
    let dir = std::env::temp_dir().join(format!("menu-scopes-{}-{build}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("image.json");
    let _ = std::fs::remove_file(&path);
    let restart = || engine(build, &path);
    let lib = Library::by_build(build).unwrap();
    let mut e = restart();
    let [a, b] = e.scopes();
    let wide = !e.two && lib.pages.contains_key(CONFIG);
    let page = |n: u8| lib.pages.keys().find(|p| phase(p) == n).unwrap().clone();
    let (grid, tun, rx) = (page(4), page(2), page(3));
    let pages = e.read().unwrap().pages;
    let keys: Vec<String> = pages[&grid].as_ref().unwrap().keys().cloned().collect();
    assert_eq!(keys.len(), if build==24 {30} else if e.two { 33 } else if matches!(build,9|11) { 24 } else { 22 });
    let mut slots: Vec<String> = keys.into_iter().filter(|k| k.ends_with(" ON 160m BAND")).collect();
    slots.sort();
    let t1 = pages[&tun].as_ref().unwrap().keys().next().unwrap().clone();
    let rxv = pages[&rx].as_ref().unwrap();
    let r2 = rxv.keys().find(|k| k.contains(" 2 ")).unwrap().clone();
    let assign = |e: &mut Engine<Lab>, ports: &[&str]| {
        assert_eq!(ports.len(), slots.len());
        let c: Changes = slots.iter().zip(ports).map(|(k, v)| ((grid.clone(), k.clone()), v.to_string())).collect();
        e.apply(&c).unwrap();
    };
    let row = |e: &mut Engine<Lab>, side: &str| -> String {
        e.select_scope(side).unwrap();
        e.open_page(&grid).unwrap();
        let r = rows(&e.scr().unwrap())[1].clone();
        let label = r.split("30 m:").next().unwrap().to_string();
        e.go_home().unwrap();
        label
    };
    // An occupied cycle, then a bypass-only difference.
    let normal: Vec<&str> = if e.two { vec!["1", "2", "3"] } else { vec!["1", "2"] };
    let mut rotated = normal[1..].to_vec();
    rotated.push(normal[0]);
    assign(&mut e, &normal);
    let goal = e.read().unwrap();
    let original = row(&mut e, a);
    assign(&mut e, &rotated);
    assert_ne!(row(&mut e, a), original);
    e.restore(&goal, 4).unwrap();
    let mut e = restart();
    assert_eq!(row(&mut e, a), original);
    e.apply(&ch(&[(&tun, &t1, "No"), (&grid, &slots[0], "1b")])).unwrap();
    let goal = e.read().unwrap();
    assert!(row(&mut e, a).contains("1b"));
    e.apply(&ch(&[(&grid, &slots[0], "1")])).unwrap();
    assert!(!row(&mut e, a).contains("1b"));
    e.restore(&goal, 4).unwrap();
    let mut e = restart();
    assert!(row(&mut e, a).contains("1b"));
    // Distinct targets through the public SET API.
    if wide {
        e.apply(&ch(&[(CONFIG, MODES[0], "on")])).unwrap();
        assign(&mut e, &["5", "6"]);
    }
    e.select_scope(b).unwrap();
    let mut policy = ch(&[(&tun, &t1, "No")]);
    let r2v = rxv[&r2].as_str();
    policy.insert((rx.clone(), r2.clone()), if r2v == "No" { "Yes" } else { "RX Only" }.into());
    if r2v != "No" {
        policy.insert((rx.clone(), "SET ANT 1 AS RX".into()), "RTX".into());
    }
    e.apply(&policy).unwrap();
    let mixed: &[&str] = if e.two { &["2", "1b", "3"] } else { &["2", "1b"] };
    assign(&mut e, mixed);
    let expected = [row(&mut e, a), row(&mut e, b)];
    assert!(expected[0] != expected[1] && expected[1].contains("1b"));
    if e.two && lib.pages.contains_key(CONFIG) {
        e.select_scope(a).unwrap();
        e.apply(&ch(&[(CONFIG, COMBINER, "on")])).unwrap();
        assert!(matches!(e.read_all(false), Err(MenuError::Unavailable(_))), "locked input accepted");
    }
    let target = e.read_all(true).unwrap();
    assert_eq!(e.current_scope().unwrap(), target.active);
    // A corrupted second scope is refused before any bank or lock change.
    let mut invalid = target.clone();
    invalid.scopes[b][&grid].as_mut().unwrap().shift_remove(&slots[0]);
    let prior = std::fs::read(&path).unwrap();
    assert!(e.restore_all(&invalid, true, 4).unwrap_err().is_conflict(), "incomplete scope accepted");
    assert_eq!(prior, std::fs::read(&path).unwrap());
    if e.two && lib.pages.contains_key(CONFIG) {
        assert!(e.combiner().unwrap());
        e.apply(&ch(&[(CONFIG, COMBINER, "off")])).unwrap();
    }
    e.select_scope(a).unwrap();
    if wide {
        // An external menu change that normal preflight would refuse.
        e.open_page(CONFIG).unwrap();
        let ring = e.walk().unwrap();
        let mut off = spe_core::menu::Values::new();
        off.insert(MODES[0].into(), "off".into());
        e.set_page(CONFIG, &ring, &off).unwrap();
        e.save_here(&ring).unwrap();
    } else {
        assign(&mut e, &rotated);
    }
    e.select_scope(b).unwrap();
    assign(&mut e, &normal);
    e.apply(&ch(&[(&tun, &t1, "Yes")])).unwrap();
    if wide {
        assert!(!row(&mut e, a).contains('5'), "policy save in B should erase hidden 5/6 in A");
    }
    if e.two && lib.pages.contains_key(CONFIG) {
        e.select_scope(a).unwrap();
        e.apply(&ch(&[(CONFIG, COMBINER, "on")])).unwrap();
    }
    let mut e = restart();
    let result = e.restore_all(&target, true, 4).unwrap();
    assert_eq!(result.verified_before_lock, if e.two && lib.pages.contains_key(CONFIG) { vec!["2".to_string()] } else { vec![] });
    assert_eq!(e.current_scope().unwrap(), target.active);
    let mut e = restart();
    if matches!(build, 24 | 26 | 27) { e.select_scope(&target.active).unwrap(); }
    assert_eq!(e.read_all(true).unwrap(), target);
    if e.two && lib.pages.contains_key(CONFIG) {
        assert!(e.combiner().unwrap());
        e.apply(&ch(&[(CONFIG, COMBINER, "off")])).unwrap();
    }
    assert_eq!([row(&mut e, a), row(&mut e, b)], expected);
    if e.two && lib.pages.contains_key(CONFIG) {
        let open_target = e.read_all(false).unwrap();
        assert_eq!(open_target.active, "2");
        assign(&mut e, &["3", "2", "1"]);
        let mut e = restart();
        e.restore_all(&open_target, false, 4).unwrap();
        assert_eq!(e.current_scope().unwrap(), "2");
        assert_eq!(e.read_all(false).unwrap(), open_target);
    }
    let _ = std::fs::remove_dir_all(&dir);
    eprintln!("build {build}: scopes PASS {a} {b} {expected:?}");
}

#[test]
fn scopes_match_python_engine() {
    let Some(list) = builds() else { return };
    let handles: Vec<_> = list.into_iter().map(|b| std::thread::spawn(move || scopes_build(b))).collect();
    for h in handles {
        h.join().unwrap();
    }
}

/// Port of tools/menu-settings/test_cat.py: every interface and model on both inputs, CI-V,
/// mode/cable options, refusals with zero writes, the 2K lock, and a combined CAT + SET restore.
fn cat_build(build: usize) -> usize {
    use serde_json::{json, Value};
    use spe_core::menu::cat::{CatInput, CatSnap};
    use spe_core::menu::planner::{COMBINER, CONFIG};
    let dir = std::env::temp_dir().join(format!("menu-cat-{}-{build}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("cat.json");
    let _ = std::fs::remove_file(&path);
    let start = || engine(build, &path);
    let lib = Library::by_build(build).unwrap();
    let p = lib.cat.clone();
    let mut e = start();
    let original = e.read_cat().unwrap();
    assert_eq!(e.dev.writes(), 0);
    let radio = |name: &str, baud: u32, model: &str, opt: usize, civ: &str| -> CatInput {
        let mut x = CatInput::new();
        x.insert("interface".into(), json!(name));
        if name == "NONE" || name == "BAND DATA" {
            return x;
        }
        x.insert("model".into(), json!(model));
        if model == "BAND-DATA" {
            return x;
        }
        x.insert("baud".into(), json!(baud));
        if name == "ICOM" && p.civ_max > 0 {
            x.insert("civ".into(), json!(civ));
        }
        if let Some(o) = &p.option {
            if ["YAESU", "TEN-TEC", "ELECRAFT", "KENWOOD"].contains(&name) {
                x.insert(o.clone(), json!(p.choices[opt]));
            }
        }
        x
    };
    let r = |name: &str| radio(name, 9600, "ALL", 0, "DISABLED");
    let target = |one: CatInput, two: CatInput| -> CatSnap {
        let mut t = original.clone();
        t.inputs.insert("1".into(), one);
        t.inputs.insert("2".into(), two);
        t
    };
    let verify = |want: &CatSnap| {
        let mut d = start();
        let got = d.read_cat().unwrap();
        assert_eq!(&got, want, "build {build}");
        assert_eq!(d.dev.writes(), 0);
    };
    let change = |want: &CatSnap| {
        start().restore_cat(want, false).unwrap_or_else(|err| panic!("build {build}: {err} for {want:?}"));
        verify(want);
    };
    let reject = |want: &CatSnap| {
        let mut d = start();
        let raw = std::fs::read(&path).unwrap();
        assert!(d.restore_cat(want, false).unwrap_err().is_conflict(), "accepted {want:?}");
        assert_eq!(d.dev.writes(), 0);
        assert_eq!(raw, std::fs::read(&path).unwrap());
    };
    let mut other = original.clone();
    other.active_input = "2".into();
    e.restore_cat(&other, false).unwrap();
    assert_eq!(e.read_cat().unwrap(), other);
    e.restore_cat(&original, false).unwrap();
    let mut choices = Vec::new();
    for name in &p.interfaces {
        let models = p.models.get(name).cloned().unwrap_or(vec!["ALL".into()]);
        for model in models {
            let j = choices.len();
            choices.push(radio(name, p.rates[j % p.rates.len()], &model, j % 2, "DISABLED"));
        }
    }
    let n = choices.len();
    for j in 0..n {
        change(&target(choices[j].clone(), choices[(j + n - 1) % n].clone()));
    }
    let bauds: std::collections::HashSet<u64> = choices.iter().filter_map(|x| x.get("baud").and_then(Value::as_u64)).collect();
    assert_eq!(bauds, p.rates.iter().map(|x| *x as u64).collect());
    let icom = target(radio("ICOM", 19200, "ALL", 0, "94h"), radio("ICOM", 115200, "ALL", 0, "DISABLED"));
    change(&icom);
    if p.civ_max > 0 {
        reject(&original);
        reject(&target(r("NONE"), radio("ICOM", 9600, "ALL", 0, &format!("{:02X}h", p.civ_max + 1))));
        change(&target(r("ICOM"), radio("ICOM", 2400, "ALL", 0, &format!("{:02X}h", p.civ_max))));
        change(&target(radio("ICOM", 4800, "ALL", 0, "01h"), radio("ICOM", 38400, "ALL", 0, "A2h")));
    } else {
        let mut bad = r("ICOM");
        bad.insert("civ".into(), json!("94h"));
        reject(&target(r("NONE"), bad));
    }
    reject(&target(r("KENWOOD"), radio("YAESU", 9600, "UNKNOWN", 0, "DISABLED")));
    reject(&target(r("KENWOOD"), radio("ICOM", 12345, "ALL", 0, "DISABLED")));
    let pair = target(radio("YAESU", 57600, "FT1000 MP3", 1, ""), radio("TEN-TEC", 4800, "JUPITER", 0, ""));
    change(&pair);
    let saved = start().read_cat().unwrap();
    change(&target(radio("YAESU", 1200, "FT817/847", 0, ""), radio("TEN-TEC", 2400, "ORION I/II", 1, "")));
    change(&saved);
    let mut e = start();
    assert!(e.restore_cat(&saved, false).unwrap().changed.is_empty());
    assert_eq!(e.dev.writes(), 0);
    change(&icom);
    let one = target(pair.inputs["1"].clone(), icom.inputs["2"].clone());
    assert_eq!(start().restore_cat(&one, false).unwrap().changed, vec!["1".to_string()]);
    verify(&one);
    change(&saved);
    if e.two && lib.pages.contains_key(CONFIG) {
        start().apply(&ch(&[(CONFIG, COMBINER, "on")])).unwrap();
        reject(&icom);
        start().restore_cat(&icom, true).unwrap();
        assert!(start().combiner().unwrap());
        verify(&icom);
    }
    let baseline = start().read_all(true).unwrap();
    start().restore_cat(if e.two { &pair } else { &icom }, true).unwrap();
    start().apply(&ch(&[("MAIN", "KEYBOARD BEEP On/Off", "On")])).unwrap();
    start().restore_all(&baseline, true, 4).unwrap();
    assert_eq!(start().read_all(true).unwrap(), baseline);
    let _ = std::fs::remove_dir_all(&dir);
    eprintln!("build {build}: {n} CAT choices per input PASS");
    n
}

#[test]
fn cat_matches_python_engine() {
    let Some(list) = builds() else { return };
    let handles: Vec<_> = list.into_iter().map(|b| std::thread::spawn(move || cat_build(b))).collect();
    for h in handles {
        h.join().unwrap();
    }
}

/// The real detection path (jobs::run: SYSTEM INFO -> library), then a full read with that
/// library. The other tests pick the library by build number, so they skip this step; a prefix
/// match here once sent the Taurus and both 08_06_26_A_V3 builds to the 2K-FA library.
fn identify_build(build: usize) {
    use spe_core::menu::jobs;
    let dir = std::env::temp_dir().join(format!("menu-ident-{}-{build}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("ee.json");
    let _ = std::fs::remove_file(&path);
    let want = Library::by_build(build).unwrap();
    let mut ident = None;
    let mut lab = Lab::open(build, &path);
    let v = jobs::run(&mut lab, &serde_json::json!({"action": "identify"}), &mut ident, |_, _, _| {});
    assert_eq!(v["ok"], true, "build {build} identify: {v}");
    assert_eq!(v["build"], build, "build {build} ({} {}) identified as {}", want.model, want.firmware, v["model"]);
    let v = jobs::run(&mut lab, &serde_json::json!({"action": "readAll"}), &mut ident, |_, _, _| {});
    assert_eq!(v["ok"], true, "build {build} readAll: {v}");
    assert_eq!(v["model"], want.model.as_str());
    assert_eq!(v["firmware"], want.firmware.as_str());
    let scopes = v["scopes"].as_object().unwrap();
    assert_eq!(scopes.len(), 2, "build {build}: scopes {:?}", scopes.keys().collect::<Vec<_>>());
    for (sc, pages) in scopes {
        for p in want.pages.keys() {
            assert!(pages.get(p).is_some(), "build {build} scope {sc}: page {p} missing");
        }
    }
    eprintln!("build {build}: identified {} {}, read {} pages x2", want.model, want.firmware, want.pages.len());
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn identify_picks_the_right_library() {
    let Some(list) = builds() else {
        eprintln!("SPE_LAB not set: skipping Menu Lab tests");
        return;
    };
    let handles: Vec<_> = list.into_iter().map(|b| std::thread::spawn(move || identify_build(b))).collect();
    let failed: Vec<String> = handles.into_iter().filter_map(|h| h.join().err()).map(|e| {
        e.downcast_ref::<String>().cloned().or(e.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default()
    }).collect();
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

/// Production JSON API, including a stale cached identity, missing legacy fields
/// and a different grid on the same release. Refusals must precede all writes.
#[test]
fn hardware_restore() {
    use serde_json::json;
    use spe_core::menu::jobs;
    let Some(list) = builds() else {return};
    for build in list {
        let dir = std::env::temp_dir().join(format!("hardware-{}-{build}",std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let series = matches!(build,0|1|7|12..=19).then_some(1);
        let mut lab=Lab::fixture(build,&dir.join("first.json"),series);
        let mut ident=None;
        let snap=jobs::run(&mut lab,&json!({"action":"readAll"}),&mut ident,|_,_,_|{});
        assert_eq!(snap["ok"],true,"{build} backup {snap}");
        let bands=snap["hardware"]["bands"].as_array().unwrap();
        assert_eq!(bands.len(),if series.is_some() || matches!(build,9|11){12}else if build==24 {10}else{11});
        let mut invalid=snap.clone();
        invalid["hardware"]["series"]=json!(99);
        for bad in [invalid, {let mut old=snap.clone();old.as_object_mut().unwrap().remove("hardware");old}] {
            let before=lab.writes();
            let reply=jobs::run(&mut lab,&json!({"action":"restoreAll","backup":bad}),&mut ident,|_,_,_|{});
            assert_eq!(reply["kind"],"conflict","{build} {reply}");
            assert_eq!(lab.writes(),before);
        }
        let reply=jobs::run(&mut lab,&json!({"action":"restoreAll","backup":snap}),&mut ident,|_,_,_|{});
        assert_eq!(reply["ok"],true,"{build} restore {reply}");
        if series.is_some() {
            let page = "SET ANTENNA ON BANK \"A\"";
            let key = "SET 1st ANTENNA ON 4m BAND";
            let mut changed = snap.clone();
            assert_eq!(changed["scopes"]["A"][page][key],"NO");
            changed["scopes"]["A"][page][key]=json!("1");
            for goal in [&changed,&snap] {
                let result=jobs::run(&mut lab,&json!({"action":"restoreAll","backup":goal}),&mut ident,|_,_,_|{});
                assert_eq!(result["ok"],true,"{build} 4m restore {result}");
                let reread=jobs::run(&mut lab,&json!({"action":"readAll","only":"active"}),&mut ident,|_,_,_|{});
                assert_eq!(reread["scopes"]["A"][page][key],goal["scopes"]["A"][page][key]);
            }
            let mut second=Lab::fixture(build,&dir.join("second.json"),Some(2));
            let reply=jobs::run(&mut second,&json!({"action":"restoreAll","backup":snap}),&mut ident,|_,_,_|{});
            assert_eq!(reply["kind"],"conflict","{build} hardware swap {reply}");
            assert_eq!(second.writes(),0);
        }
        drop(lab);
        std::fs::remove_dir_all(dir).unwrap();
        eprintln!("hardware {build} pass");
    }
}
