//! The web side: the dashboard page (built into the program), /ws, and the HTTP API the
//! clients use. Same routes and messages as the old Node server.

use spe_core::amp::{self, Ctl, Host, Out};
use spe_core::ports;
use spe_core::config::{self, Config};
use crate::log;
use axum::body::Bytes;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Path as UrlPath, State};
use axum::http::{header, StatusCode, Uri};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::Router;
use include_dir::{include_dir, Dir};
use serde_json::{json, Map, Value};
use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use tokio::sync::{broadcast, oneshot};

static PUBLIC: Dir = include_dir!("$CARGO_MANIFEST_DIR/../public");

const PREF_KEYS: [&str; 5] = ["spe.theme", "spe.compact", "spe.sound", "spe.swrThr", "spe.flash"];

#[derive(Clone)]
struct App {
    ctl: Sender<Ctl>,
    out: Arc<Out>,
    /// Window sizes per launcher (windows.json) and page settings per launcher (prefs.json).
    windows: Arc<Store>,
    prefs: Arc<Store>,
    public_dir: Option<PathBuf>,
}

struct Store {
    path: PathBuf,
    map: Mutex<Map<String, Value>>,
}
impl Store {
    fn load(path: PathBuf) -> Self {
        let map = std::fs::read_to_string(&path)
            .ok()
            .and_then(|t| serde_json::from_str::<Value>(&t).ok())
            .and_then(|v| v.as_object().cloned())
            .unwrap_or_default();
        Self { path, map: Mutex::new(map) }
    }
    fn get(&self, k: &str) -> Option<Value> {
        self.map.lock().unwrap().get(k).cloned()
    }
    fn set(&self, k: String, v: Value) {
        let snapshot = {
            let mut m = self.map.lock().unwrap();
            m.insert(k, v);
            Value::Object(m.clone())
        };
        if let Err(e) = config::write_json(&self.path, &snapshot) {
            log!("{e}");
        }
    }
}

fn valid_name(s: &str) -> bool {
    (1..=40).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-')
}

fn json_resp(code: StatusCode, v: &Value) -> Response {
    (code, [(header::CONTENT_TYPE, "application/json"), (header::CACHE_CONTROL, "no-store")], v.to_string()).into_response()
}

pub async fn serve(cfg: Config, cfg_path: PathBuf, dir: PathBuf) -> Result<(), String> {
    let (feed, _) = broadcast::channel(256);
    let out = Arc::new(Out { latest: Mutex::new(String::new()), feed });
    let host = Host { about: json!({ "version": env!("CARGO_PKG_VERSION"), "built": env!("BUILD_DATE") }), service: true };
    let public_dir = (!cfg.public_dir.is_empty()).then(|| dir.join(&cfg.public_dir));
    let app = App {
        ctl: amp::spawn(cfg.clone(), cfg_path, out.clone(), host).0,
        out,
        windows: Arc::new(Store::load(dir.join("windows.json"))),
        prefs: Arc::new(Store::load(dir.join("prefs.json"))),
        public_dir,
    };
    let router = Router::new()
        .route("/api/status", get(status))
        .route("/api/ports", get(ports))
        .route("/api/port", post(switch_port))
        .route("/api/port/release", post(|s: State<App>| release_port(s, true)))
        .route("/api/port/connect", post(|s: State<App>| release_port(s, false)))
        .route("/api/temp-unit", post(temp_unit))
        .route("/api/window/{name}", get(window_get).post(window_set))
        .route("/api/prefs/{name}", get(prefs_get).post(prefs_set))
        .route("/api/cmd/{name}", post(cmd))
        .route("/api/settings", post(settings))
        .route("/api/finetune", post(finetune))
        .route("/api/sim", post(sim))
        .route("/ws", get(ws))
        .fallback(get(static_file))
        .with_state(app);

    let listener = match bind(&cfg.http_host, cfg.http_port) {
        // IPv6 turned off (common on a Raspberry Pi): listen on all IPv4 addresses instead.
        Err(e) if cfg.http_host == "::" => {
            log!("{e}; using 0.0.0.0 (IPv4) instead");
            bind("0.0.0.0", cfg.http_port)?
        }
        r => r?,
    };
    if ["0.0.0.0", "::"].contains(&cfg.http_host.as_str()) {
        let name = hostname();
        log!(
            "dashboard on http://localhost:{0} here, http://{name}:{0} (or this machine's IP address) from other computers",
            cfg.http_port
        );
    } else {
        log!("dashboard on http://{}:{} (httpHost in the settings limits it to that address)", cfg.http_host, cfg.http_port);
    }
    axum::serve(listener, router).await.map_err(|e| format!("server stopped: {e}"))
}

/// This computer's name, for the startup log line.
fn hostname() -> String {
    let name = if cfg!(windows) {
        std::env::var("COMPUTERNAME").unwrap_or_default()
    } else {
        std::fs::read_to_string("/proc/sys/kernel/hostname")
            .or_else(|_| std::fs::read_to_string("/etc/hostname"))
            .unwrap_or_default()
    };
    let name = name.trim();
    if name.is_empty() { "<this machine's IP address>".into() } else { name.to_lowercase() }
}

/// "::" listens on IPv6 and IPv4 (dual stack, like Node); anything else as given.
fn bind(host: &str, port: u16) -> Result<tokio::net::TcpListener, String> {
    let fail = |e: std::io::Error| format!("cannot listen on {host} port {port}: {e}");
    let ip: std::net::IpAddr = host.parse().map_err(|_| format!("httpHost must be an IP address, got \"{host}\""))?;
    let addr = SocketAddr::new(ip, port);
    let sock = socket2::Socket::new(socket2::Domain::for_address(addr), socket2::Type::STREAM, None).map_err(fail)?;
    if addr.is_ipv6() {
        let _ = sock.set_only_v6(false);
    }
    #[cfg(not(windows))]
    let _ = sock.set_reuse_address(true);
    sock.bind(&addr.into()).map_err(fail)?;
    sock.listen(128).map_err(fail)?;
    sock.set_nonblocking(true).map_err(fail)?;
    tokio::net::TcpListener::from_std(sock.into()).map_err(fail)
}

/// Sends a request to the serial thread and waits for its reply.
async fn ask(app: &App, make: impl FnOnce(oneshot::Sender<Value>) -> Ctl) -> Value {
    let (tx, rx) = oneshot::channel();
    if app.ctl.send(make(tx)).is_err() {
        return json!({ "ok": false, "error": "serial thread stopped" });
    }
    rx.await.unwrap_or_else(|_| json!({ "ok": false, "error": "no reply" }))
}

fn ok_code(v: &Value) -> StatusCode {
    if v["ok"] == true { StatusCode::OK } else { StatusCode::BAD_REQUEST }
}

async fn status(State(app): State<App>) -> Response {
    let s = app.out.latest.lock().unwrap().clone();
    ([(header::CONTENT_TYPE, "application/json"), (header::CACHE_CONTROL, "no-store")], s).into_response()
}

async fn ports(State(app): State<App>) -> Response {
    let current: Option<String> = serde_json::from_str::<Value>(&app.out.latest.lock().unwrap())
        .ok()
        .and_then(|v| v["serialPort"].as_str().map(String::from));
    let cur = current.clone();
    let res = tokio::task::spawn_blocking(move || ports::list(cur.as_deref())).await;
    match res {
        Ok(Ok(list)) => {
            let ports: Vec<Value> = list
                .ports
                .into_iter()
                .map(|p| json!({ "path": p.path, "label": p.label, "present": p.present }))
                .collect();
            json_resp(StatusCode::OK, &json!({ "current": current, "ports": ports, "note": list.note }))
        }
        Ok(Err(e)) => json_resp(StatusCode::INTERNAL_SERVER_ERROR, &json!({ "error": e })),
        Err(e) => json_resp(StatusCode::INTERNAL_SERVER_ERROR, &json!({ "error": e.to_string() })),
    }
}

async fn switch_port(State(app): State<App>, body: Bytes) -> Response {
    let path = (body.len() <= 1000)
        .then(|| serde_json::from_slice::<Value>(&body).ok())
        .flatten()
        .and_then(|v| v["path"].as_str().map(String::from));
    let v = match path {
        Some(p) => ask(&app, |r| Ctl::SwitchPort(p, r)).await,
        None => json!({ "ok": false, "error": "bad request" }),
    };
    json_resp(ok_code(&v), &v)
}

/// POST /api/port/release: close the serial port and leave it closed (also after a restart), so
/// another program can use it. POST /api/port/connect: open it again. Neither needs a body.
async fn release_port(State(app): State<App>, on: bool) -> Response {
    let v = ask(&app, |r| Ctl::ReleasePort(on, r)).await;
    json_resp(ok_code(&v), &v)
}

/// POST {"unit": "auto" | "C" | "F"}: the temperature unit setting (saved in the settings file).
async fn temp_unit(State(app): State<App>, body: Bytes) -> Response {
    let unit = (body.len() <= 1000)
        .then(|| serde_json::from_slice::<Value>(&body).ok())
        .flatten()
        .and_then(|v| v["unit"].as_str().map(String::from));
    let v = match unit {
        Some(u) => ask(&app, |r| Ctl::TempUnit(u, r)).await,
        None => json!({ "ok": false, "error": "bad request" }),
    };
    json_resp(ok_code(&v), &v)
}

/// POST a settings job for the amp's menu engine, e.g. {"action": "readAll"} (see
/// spe_core::menu::jobs). Can take minutes; progress goes out on /ws as "settingsProgress".
async fn settings(State(app): State<App>, body: Bytes) -> Response {
    let req = (body.len() <= 1_000_000).then(|| serde_json::from_slice::<Value>(&body).ok()).flatten();
    let v = match req {
        Some(r) if r.is_object() => ask(&app, |t| Ctl::Settings(r, t)).await,
        _ => json!({ "ok": false, "error": "bad request" }),
    };
    json_resp(ok_code(&v), &v)
}

/// POST {"action": "start" | "stop" | "watch" | "history" | "putback"} (see
/// spe_core amp/finetune.rs). Start answers at once; progress is "fineTune" in the status.
async fn finetune(State(app): State<App>, body: Bytes) -> Response {
    let req = (body.len() <= 1000).then(|| serde_json::from_slice::<Value>(&body).ok()).flatten();
    let v = match req {
        Some(r) if r.is_object() => ask(&app, |t| Ctl::FineTune(r, t)).await,
        _ => json!({ "ok": false, "error": "bad request" }),
    };
    json_resp(ok_code(&v), &v)
}

/// The simulated radio's controls (spe-server --demo); 404 with a real amp.
async fn sim(State(app): State<App>, body: Bytes) -> Response {
    let port = serde_json::from_str::<Value>(&app.out.latest.lock().unwrap()).ok().and_then(|v| v["serialPort"].as_str().map(String::from));
    match port.filter(|p| spe_core::simamp::is_sim(p)) {
        Some(p) => json_resp(StatusCode::OK, &spe_core::simamp::control(&p, &serde_json::from_slice(&body).unwrap_or_default())),
        None => StatusCode::NOT_FOUND.into_response(),
    }
}

// Window size/position per launcher (app.bat passes ?win=<PC name>): the page reports it,
// app.bat reads it back as plain text "w,h;x,y" before launching Chrome.
async fn window_get(State(app): State<App>, UrlPath(name): UrlPath<String>) -> Response {
    if !valid_name(&name) {
        return StatusCode::NOT_FOUND.into_response();
    }
    let text = app
        .windows
        .get(&name.to_uppercase())
        .map(|b| format!("{},{};{},{}", b["w"], b["h"], b["x"], b["y"]))
        .unwrap_or_default();
    ([(header::CONTENT_TYPE, "text/plain"), (header::CACHE_CONTROL, "no-store")], text).into_response()
}

async fn window_set(State(app): State<App>, UrlPath(name): UrlPath<String>, body: Bytes) -> StatusCode {
    if !valid_name(&name) || body.len() > 200 {
        return StatusCode::BAD_REQUEST;
    }
    let Ok(v) = serde_json::from_slice::<Value>(&body) else { return StatusCode::BAD_REQUEST };
    // Numbers or numeric strings, like the Node server's +v[k].
    let n = |k: &str| match &v[k] {
        Value::Number(x) => x.as_f64(),
        Value::String(s) => s.trim().parse::<f64>().ok(),
        _ => None,
    }
    .filter(|x| x.is_finite());
    let (Some(w), Some(h), Some(x), Some(y)) = (n("w"), n("h"), n("x"), n("y")) else { return StatusCode::BAD_REQUEST };
    let c = |v: f64, lo: f64, hi: f64| v.round().clamp(lo, hi) as i64;
    app.windows.set(
        name.to_uppercase(),
        json!({ "w": c(w, 200.0, 10000.0), "h": c(h, 150.0, 10000.0), "x": c(x, -10000.0, 10000.0), "y": c(y, -10000.0, 10000.0) }),
    );
    StatusCode::NO_CONTENT
}

// Page settings per launcher (theme, compact, sound, SWR threshold, flashing). Kept here because the
// launchers close Chrome from outside, which can lose its not-yet-written local storage.
async fn prefs_get(State(app): State<App>, UrlPath(name): UrlPath<String>) -> Response {
    if !valid_name(&name) {
        return StatusCode::NOT_FOUND.into_response();
    }
    json_resp(StatusCode::OK, &app.prefs.get(&name.to_uppercase()).unwrap_or_else(|| json!({})))
}

async fn prefs_set(State(app): State<App>, UrlPath(name): UrlPath<String>, body: Bytes) -> StatusCode {
    if !valid_name(&name) || body.len() > 1000 {
        return StatusCode::BAD_REQUEST;
    }
    let Ok(v) = serde_json::from_slice::<Value>(&body) else { return StatusCode::BAD_REQUEST };
    let mut out = Map::new();
    for k in PREF_KEYS {
        if let Some(s) = v[k].as_str().filter(|s| s.chars().count() <= 10) {
            out.insert(k.into(), Value::String(s.into()));
        }
    }
    app.prefs.set(name.to_uppercase(), Value::Object(out));
    StatusCode::NO_CONTENT
}

async fn cmd(State(app): State<App>, UrlPath(name): UrlPath<String>) -> Response {
    if name.is_empty() || !name.bytes().all(|b| b.is_ascii_lowercase() || b == b'_') {
        return StatusCode::NOT_FOUND.into_response();
    }
    let v = ask(&app, |r| Ctl::Cmd(name, r)).await;
    json_resp(ok_code(&v), &v)
}

async fn ws(State(app): State<App>, up: WebSocketUpgrade) -> Response {
    up.on_upgrade(move |socket| ws_session(app, socket))
}

/// Sends the current status, then every change; key presses ({cmd}) get a {type:'cmd'} reply.
async fn ws_session(app: App, mut socket: WebSocket) {
    let mut feed = app.out.feed.subscribe();
    let first = app.out.latest.lock().unwrap().clone();
    if socket.send(Message::Text(first.into())).await.is_err() {
        return;
    }
    loop {
        tokio::select! {
            m = feed.recv() => match m {
                Ok(s) => if socket.send(Message::Text(s.into())).await.is_err() { break },
                Err(broadcast::error::RecvError::Lagged(_)) => {
                    let s = app.out.latest.lock().unwrap().clone();
                    if socket.send(Message::Text(s.into())).await.is_err() { break }
                }
                Err(_) => break,
            },
            m = socket.recv() => match m {
                Some(Ok(Message::Text(t))) => {
                    let Ok(v) = serde_json::from_str::<Value>(&t) else { continue };
                    let name = match &v["cmd"] {
                        Value::Null | Value::Bool(false) => continue,
                        Value::String(s) if s.is_empty() => continue,
                        Value::String(s) => s.clone(),
                        other => other.to_string(),
                    };
                    let mut r = ask(&app, |tx| Ctl::Cmd(name.clone(), tx)).await;
                    let mut msg = json!({ "type": "cmd", "cmd": name });
                    if let (Some(m), Some(rr)) = (msg.as_object_mut(), r.as_object_mut()) {
                        m.append(rr);
                    }
                    if socket.send(Message::Text(msg.to_string().into())).await.is_err() { break }
                }
                Some(Ok(Message::Close(_))) | None | Some(Err(_)) => break,
                Some(Ok(_)) => {}
            },
        }
    }
}

fn mime(path: &str) -> &'static str {
    match Path::new(path).extension().and_then(|e| e.to_str()).unwrap_or("") {
        "html" => "text/html; charset=utf-8",
        "js" => "text/javascript",
        "css" => "text/css",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "ico" => "image/x-icon",
        "json" => "application/json",
        _ => "application/octet-stream",
    }
}

async fn static_file(State(app): State<App>, uri: Uri) -> Response {
    let p = if uri.path() == "/" { "/index.html" } else { uri.path() };
    let rel = p.trim_start_matches('/');
    if rel.split('/').any(|s| s == ".." || s.contains('\\')) {
        return StatusCode::FORBIDDEN.into_response();
    }
    let data: Option<Vec<u8>> = match &app.public_dir {
        Some(d) => std::fs::read(d.join(rel)).ok(),
        None => PUBLIC.get_file(rel).map(|f| f.contents().to_vec()),
    };
    match data {
        Some(d) => ([(header::CONTENT_TYPE, mime(rel))], d).into_response(),
        None => (StatusCode::NOT_FOUND, "not found").into_response(),
    }
}
