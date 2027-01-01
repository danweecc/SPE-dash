//! The door for the Stream Deck and Ulanzi plugins (plugins/): a WebSocket on 127.0.0.1 that shows
//! the amp's state and takes a few keys, passed on over whatever connection the app has (a server or
//! the amp's own port). Other computers can't reach it, and web pages are turned away.
//!
//! Out: {"type":"status", "link", "online", "portOpen", "connecting", "tx", "operate", "level",
//!       "levelText", "antenna", "input", "model"} on every change, and {"type":"error","error"} when a key fails.
//! In:  {"cmd":"operate"|"power"|"antenna"|"input"}; "operate" may carry "want": true
//!      (OPERATE) or false (STANDBY), refused when the amp is there already: the key is a toggle.

use crate::net::{vstr, Net, Shared};
use serde_json::{json, Value};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tungstenite::handshake::server::{ErrorResponse, Request, Response};
use tungstenite::Message;

/// Not the server's 8080, so both can run on one computer. The plugin has the same number.
pub const PORT: u16 = 18080;
const MAX_CLIENTS: usize = 8;

/// This copy of the app has the port.
static OWNED: AtomicBool = AtomicBool::new(false);

/// Whether this is the copy of the app that the Stream Deck talks to: the first one opened.
pub fn owned() -> bool {
    OWNED.load(Ordering::Relaxed)
}

/// Where a key goes: the same way as one pressed in the window.
type Press = Arc<dyn Fn(&str) + Send + Sync>;

pub fn start(net: &Net) {
    let presser = net.presser();
    let (shared, press): (_, Press) = (net.shared.clone(), Arc::new(move |c: &str| presser.press(c)));
    std::thread::spawn(move || {
        let mut told = false;
        // Taken while another SPE Dash runs on this computer; this one takes over when it closes.
        let l = loop {
            match TcpListener::bind(("127.0.0.1", PORT)) {
                Ok(l) => break l,
                Err(e) if !told => {
                    spe_core::log!("no Stream Deck connection yet: 127.0.0.1 port {PORT}: {e}");
                    told = true;
                }
                Err(_) => {}
            }
            std::thread::sleep(Duration::from_secs(2));
        };
        OWNED.store(true, Ordering::Relaxed);
        serve(l, shared, press);
    });
}

fn serve(l: TcpListener, shared: Arc<Mutex<Shared>>, press: Press) {
    let n = Arc::new(AtomicUsize::new(0));
    for s in l.incoming() {
        let Ok(s) = s else {
            std::thread::sleep(Duration::from_millis(100));
            continue;
        };
        if n.load(Ordering::Relaxed) >= MAX_CLIENTS {
            continue;
        }
        n.fetch_add(1, Ordering::Relaxed);
        let (shared, press, n) = (shared.clone(), press.clone(), n.clone());
        std::thread::spawn(move || {
            client(s, &shared, &press);
            n.fetch_sub(1, Ordering::Relaxed);
        });
    }
}

/// Browsers always send Origin: without this check any web page could press the amp's keys.
#[allow(clippy::result_large_err)] // tungstenite's own type
fn check(req: &Request, res: Response) -> Result<Response, ErrorResponse> {
    if !req.headers().contains_key("origin") {
        return Ok(res);
    }
    let mut r = ErrorResponse::new(None);
    *r.status_mut() = tungstenite::http::StatusCode::FORBIDDEN;
    Err(r)
}

/// What the plugins may press. TUNE, switching off and the menu keys need eyes on the window.
const KEYS: [&str; 4] = ["operate", "power", "antenna", "input"];

/// The transmit antenna, with the receive one if the amp has one in use, as in the window.
fn antenna(st: &Value) -> String {
    let (tx, rx) = (vstr(&st["txAntenna"]), vstr(&st["rxAntenna"]));
    if rx.is_empty() || rx == "0r" { tx } else { format!("{tx}/{rx}") }
}

/// What the plugin needs of the app's state.
fn view(sh: &Shared) -> Value {
    let m = sh.msg.as_ref().filter(|_| sh.ws_up);
    let get = |k: &str| m.map_or(Value::Null, |m| m[k].clone());
    let online = get("online") == true;
    let st = if online { get("status") } else { Value::Null };
    json!({
        "type": "status",
        "link": m.is_some(),
        "online": online && st.is_object(),
        "portOpen": get("portOpen") == true,
        "connecting": get("connecting") == true,
        "tx": st["tx"] == true,
        "operate": st["operate"] == true,
        "level": vstr(&st["level"]),
        "levelText": vstr(&st["levelText"]),
        "antenna": antenna(&st),
        "input": vstr(&st["input"]),
        "model": vstr(&st["model"]),
    })
}

/// Why a key can't be pressed now; the rules of the app's own buttons.
fn refusal(v: &Value, req: &Value) -> Option<String> {
    let cmd = req["cmd"].as_str().unwrap_or("");
    if !KEYS.contains(&cmd) {
        return Some(format!("unknown command {cmd}"));
    }
    let why = if v["link"] != true {
        "SPE Dash isn't connected to its server"
    } else if v["portOpen"] != true {
        "the amp's port isn't open"
    } else if v["online"] != true {
        "the amp isn't on"
    } else if cmd == "operate" && req["want"].is_boolean() && req["want"] == v["operate"] {
        "the amp is there already"
    } else {
        return None;
    };
    Some(why.into())
}

fn client(s: TcpStream, shared: &Mutex<Shared>, press: &Press) {
    let _ = s.set_nodelay(true);
    let _ = s.set_read_timeout(Some(Duration::from_secs(2)));
    let _ = s.set_write_timeout(Some(Duration::from_secs(2)));
    let Ok(mut ws) = tungstenite::accept_hdr(s, check) else { return };
    let _ = ws.get_mut().set_read_timeout(Some(Duration::from_millis(30)));
    let mut sent = Value::Null;
    let mut fails = shared.lock().unwrap().key_fail.0;
    loop {
        let (now, fail) = {
            let sh = shared.lock().unwrap();
            (view(&sh), sh.key_fail.clone())
        };
        let mut out = Vec::new();
        if now != sent {
            out.push(now.clone());
            sent = now;
        }
        if fail.0 != fails {
            fails = fail.0;
            out.push(json!({ "type": "error", "error": fail.1 }));
        }
        match ws.read() {
            Ok(Message::Text(t)) => {
                let req: Value = serde_json::from_str(&t).unwrap_or_default();
                // Checked against the state right now, not the one last sent.
                let v = view(&shared.lock().unwrap());
                match refusal(&v, &req) {
                    Some(e) => out.push(json!({ "type": "error", "error": e })),
                    None => press(req["cmd"].as_str().unwrap_or("")),
                }
            }
            Ok(_) => {}
            Err(tungstenite::Error::Io(e)) if matches!(e.kind(), std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut) => {}
            Err(_) => return,
        }
        for m in out {
            if ws.send(Message::Text(m.to_string())).is_err() {
                return;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tungstenite::client::IntoClientRequest;

    fn amp(operate: bool) -> Option<Value> {
        Some(json!({ "type": "status", "online": true, "portOpen": true,
            "status": { "operate": operate, "level": "L", "levelText": "LOW", "model": "13K", "tx": false,
                "txAntenna": 2, "rxAntenna": "0r", "input": 1 } }))
    }

    #[test]
    fn keys_from_programs_not_from_web_pages() {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = l.local_addr().unwrap().port();
        let shared = Arc::new(Mutex::new(Shared::default()));
        let keys = Arc::new(Mutex::new(Vec::<String>::new()));
        let k = keys.clone();
        let sh = shared.clone();
        std::thread::spawn(move || serve(l, sh, Arc::new(move |c: &str| k.lock().unwrap().push(c.into()))));
        let conn = |origin: Option<&str>| {
            let mut req = format!("ws://127.0.0.1:{port}/").into_client_request().unwrap();
            if let Some(o) = origin {
                req.headers_mut().insert("origin", o.parse().unwrap());
            }
            tungstenite::client(req, TcpStream::connect(("127.0.0.1", port)).unwrap()).map(|c| c.0)
        };
        assert!(conn(Some("https://example.com")).is_err());
        assert!(conn(Some("null")).is_err());
        let mut ws = conn(None).unwrap();
        let mut ask = |send: Option<&str>| -> Value {
            if let Some(s) = send {
                ws.send(Message::Text(s.into())).unwrap();
            }
            serde_json::from_str(ws.read().unwrap().to_text().unwrap()).unwrap()
        };
        // No connection to the amp's side: nothing is passed on.
        assert_eq!(ask(None)["link"], false);
        assert_eq!(ask(Some("{\"cmd\":\"operate\"}"))["type"], "error");
        {
            let mut s = shared.lock().unwrap();
            s.ws_up = true;
            s.msg = amp(false);
        }
        let v = ask(None);
        assert_eq!((&v["online"], &v["operate"], &v["level"]), (&json!(true), &json!(false), &json!("L")));
        assert_eq!(ask(Some("{\"cmd\":\"operate\",\"want\":false}"))["type"], "error");
        assert_eq!(ask(Some("{\"cmd\":\"switch_off\"}"))["type"], "error");
        assert_eq!(ask(Some("{\"cmd\":\"set\"}"))["type"], "error");
        assert!(keys.lock().unwrap().is_empty());
        shared.lock().unwrap().key_fail = (1, "OPERATE refused".into());
        assert_eq!(ask(Some("{\"cmd\":\"operate\",\"want\":true}"))["error"], "OPERATE refused");
        shared.lock().unwrap().msg = amp(true);
        assert_eq!(ask(None)["operate"], true);
        assert_eq!((&v["antenna"], &v["input"]), (&json!("2"), &json!("1")));
        for k in ["antenna", "input"] {
            ws.send(Message::Text(json!({ "cmd": k }).to_string())).unwrap();
        }
        for _ in 0..100 {
            if keys.lock().unwrap().len() < 3 {
                std::thread::sleep(Duration::from_millis(20));
            }
        }
        assert_eq!(*keys.lock().unwrap(), ["operate", "antenna", "input"]);
        assert_eq!(antenna(&json!({ "txAntenna": 1, "rxAntenna": "3r" })), "1/3r");
    }
}
