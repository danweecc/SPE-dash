// Stamps the build time (UTC) into the program as BUILD_DATE, shown with the version.
// Also rebuilds when the web page (../public, built into the program) changes.
fn main() {
    println!("cargo:rerun-if-changed=../public");
    println!("cargo:rerun-if-changed=src");
    println!("cargo:rerun-if-changed=../core/src"); // the amp side lives in spe-core
    println!("cargo:rerun-if-changed=Cargo.toml");
    println!("cargo:rustc-env=BUILD_DATE={}", stamp());
}

fn stamp() -> String {
    let s = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs() as i64;
    let (days, rem) = (s.div_euclid(86400), s.rem_euclid(86400));
    // civil-from-days (Howard Hinnant)
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02} UTC", rem / 3600, rem / 60 % 60)
}
