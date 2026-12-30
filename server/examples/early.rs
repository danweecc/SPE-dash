//! Offline SPE-dash menu adapter. Only stdin and stdout connect to Startup Lab.
use spe_core::menu::{jobs, keys, Device, Result};
use serde_json::Value;
use std::io::{self, Write};

fn line() -> String {
    let mut s = String::new();
    assert!(io::stdin().read_line(&mut s).unwrap() > 0);
    s.trim().to_owned()
}

struct Lcd;

fn frame(key: u8) -> Result<Vec<u8>> {
    println!("@{key}");
    io::stdout().flush().unwrap();
    let s = line();
    assert_eq!(s.len(), 742);
    Ok((0..s.len())
        .step_by(2)
        .map(|k| u8::from_str_radix(&s[k..k + 2], 16).unwrap())
        .collect())
}

impl Device for Lcd {
    fn press(&mut self, key: u8) -> Result<Vec<u8>> {
        assert!(keys::ALLOWED.contains(&key));
        frame(key)
    }

    fn screen(&mut self) -> Result<Vec<u8>> {
        frame(0)
    }

    fn after_store(&mut self) -> Result<Vec<u8>> {
        frame(255)
    }
}

fn main() {
    loop {
        let s = line();
        if s == "quit" {
            break;
        }
        let req: Value = serde_json::from_str(&s).unwrap();
        let answer = jobs::run(Lcd, &req, &mut None, |_, _, _| {});
        println!("={answer}");
        io::stdout().flush().unwrap();
    }
}
