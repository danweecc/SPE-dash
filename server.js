'use strict';
// SPE Expert amplifier web dashboard server.
// Polls the amp with the STATUS (0x90) command and pushes decoded values to
// browsers over WebSocket only when something changes. LCD (RCU) frames are requested only
// around a tune, to read the front-panel TUNE LED (see watchLcd).

const fs = require('fs');
const path = require('path');
const http = require('http');
const { SerialPort } = require('serialport');
const { WebSocketServer } = require('ws');
const { CMD, packet, FrameParser } = require('./lib/protocol');

// ---------- config ----------
const defaults = {
  serialPort: 'COM3', // COM1 when sharing through VSPE
  baudRate: 115200,
  // '::' listens on IPv6 and IPv4. With IPv4 only ('0.0.0.0'), names like <host>.local that
  // resolve to IPv6 first stall: Windows Firewall drops the IPv6 attempt instead of refusing it.
  httpHost: '::',
  httpPort: 8080,
  pollMs: { tx: 150, operate: 300, standby: 1000, offline: 2000 },
  responseTimeoutMs: 150, // replies normally arrive in ~32 ms
  maxRetries: 3, // quick STATUS re-requests after a missed reply
  cmdTries: 1, // keys are toggles; the amp sometimes executes a key but drops its ACK, so never resend
  cmdAckTimeoutMs: 150, // ACKs arrive in 15-32 ms when not dropped
  afterCmdMs: 60, // delay before reading back status after an ACKed key
  offlineAfterMs: 4000,
  // Send RCU_OFF (stop the LCD-image stream) on connect. Leave false while KTerm
  // shares the port, otherwise KTerm's display freezes.
  disableRcuOnConnect: false,
  lcdTickMs: 300, // RCU_ON request interval while watching the TUNE LED
  debug: false,
};
const cfgPath = path.join(__dirname, 'config.json');
let fileCfg = {};
if (fs.existsSync(cfgPath)) fileCfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const cfg = { ...defaults, ...fileCfg, pollMs: { ...defaults.pollMs, ...(fileCfg.pollMs || {}) } };
if (process.env.SPE_PORT) cfg.serialPort = process.env.SPE_PORT;
if (process.env.HTTP_PORT) cfg.httpPort = Number(process.env.HTTP_PORT);

const log = (...a) => console.log(new Date().toISOString().slice(11, 23), ...a);
const dbg = (...a) => cfg.debug && log('[dbg]', ...a);

// ---------- state ----------
let status = null; // last decoded STATUS
let lastSeen = 0; // ms timestamp of last valid STATUS
let portOpen = false;
let portError = ''; // last open error, e.g. 'Access denied' when VSPE holds COM3
let online = false;
const stats = { frames: 0, badFrames: 0, acks: 0, missed: 0, rxBytes: 0 };

// ---------- serial ----------
// One request is outstanding at a time: either a STATUS poll (answered by a
// STATUS frame) or a key command (answered by an ACK echoing the key code).
// While KTerm keeps the LCD stream (RCU) running the amp drops a share of
// incoming requests, so both kinds are retried when no answer arrives.
let port = null;
let pending = null; // { kind: 'status' | 'cmd', code, name, tries, timer }
let pollTimer = null;
const cmdQueue = []; // { code, name }
let offWatchUntil = 0; // after SWITCH OFF: watch for the amp refusing it

const parser = new FrameParser({
  onStatus(st) {
    stats.frames++;
    lastSeen = Date.now();
    if (pending && pending.kind === 'status') finish();
    const changed = !status || st.raw !== status.raw || !online;
    status = st;
    if (offWatchUntil > Date.now() && st.warning === 'R') {
      offWatchUntil = 0;
      log('switch_off refused: power held by remote device');
      broadcast({ type: 'cmd', cmd: 'switch_off', ok: false,
        error: 'OFF refused: power is held on by the remote controller (other amp port)' });
    }
    if (!online) { online = true; log('amplifier online:', st.model); }
    if (st.tx && !st.operate) watchLcd(3000); // transmitting in STANDBY: a tune may be running
    if (changed) broadcastStatus();
    if (!pending) schedulePoll(cmdQueue.length ? 0 : undefined);
  },
  onAck(code) {
    stats.acks++;
    dbg('ack', code.toString(16), pending && pending.sentAt ? `${Date.now() - pending.sentAt} ms` : '');
    if (pending && pending.kind === 'cmd' && pending.code === code) {
      const ms = Date.now() - pending.sentAt;
      stats.lastAckMs = ms;
      log(`cmd ${pending.name} ack in ${ms} ms (try ${pending.tries})`);
      finish();
      schedulePoll(cfg.afterCmdMs); // read back the effect of the key
    }
  },
  onBadFrame(why, bytes) { stats.badFrames++; dbg('bad frame', why, bytes.toString('hex')); },
  onLcd({ tuneLed: led, text }) {
    stats.lcdFrames = (stats.lcdFrames || 0) + 1;
    if (led) watchLcd(5000); // keep watching while armed or tuning
    if (lcdWatchUntil > Date.now() && led !== tuneLed) {
      tuneLed = led;
      log(`TUNE LED ${led ? 'on' : 'off'} (${status && status.tx ? 'TX' : 'RX'}): ${text.slice(0, 80)}`);
      broadcastStatus();
    }
  },
});

// ---------- TUNE LED (from LCD frames) ----------
// The STATUS reply has no tune flag; the front-panel TUNE LED (in the LCD frame) is on while the
// ATU is armed (waiting for a carrier) or tuning, and goes off when the tune ends — while the
// carrier is still on. The amp sends one LCD frame per RCU_ON request, so they're requested
// only while a tune is possible: after a TUNE key, while the LED is on, and while the amp
// transmits in STANDBY (a tune started from the front panel). tuneLed is null otherwise.
let tuneLed = null;
let lcdWatchUntil = 0;
let lcdTimer = null;
function watchLcd(ms) {
  lcdWatchUntil = Math.max(lcdWatchUntil, Date.now() + ms);
  if (!lcdTimer) lcdTimer = setTimeout(lcdTick, 0);
}
function lcdTick() {
  lcdTimer = null;
  if (!portOpen || !online || Date.now() > lcdWatchUntil) {
    if (tuneLed !== null) { tuneLed = null; broadcastStatus(); }
    return;
  }
  // Between requests only, so it never collides with a STATUS reply or key ACK.
  if (!pending) write(packet(CMD.rcu_on));
  lcdTimer = setTimeout(lcdTick, pending ? 50 : cfg.lcdTickMs);
}

function finish() {
  if (pending && pending.timer) clearTimeout(pending.timer);
  pending = null;
}

// `gen` invalidates events from a port we've switched away from.
let gen = 0;
let reopenTimer = null;
function scheduleReopen(ms = 3000) {
  clearTimeout(reopenTimer);
  reopenTimer = setTimeout(openPort, ms);
}

function openPort() {
  const my = ++gen;
  const p = new SerialPort({ path: cfg.serialPort, baudRate: cfg.baudRate, autoOpen: false });
  port = p;
  p.on('data', (d) => { if (my !== gen) return; stats.rxBytes += d.length; parser.push(d); });
  p.on('error', (e) => { if (my === gen) log('serial error:', e.message); });
  p.on('close', () => {
    if (my !== gen) return;
    log('serial closed');
    portOpen = false; setOffline(); broadcastMeta();
    scheduleReopen();
  });
  p.open((err) => {
    if (my !== gen) { if (!err) p.close(); return; }
    if (err) {
      log(`cannot open ${cfg.serialPort}: ${err.message} (retrying)`);
      portOpen = false; portError = err.message; broadcastMeta();
      scheduleReopen();
      return;
    }
    portOpen = true; portError = '';
    log(`opened ${cfg.serialPort} @ ${cfg.baudRate}`);
    const start = () => {
      if (cfg.disableRcuOnConnect) write(packet(CMD.rcu_off));
      broadcastMeta();
      schedulePoll(50);
    };
    // Windows raises DTR on open; lower DTR/RTS so we never hold the amp on
    // (a held line makes it refuse SWITCH OFF with warning R).
    p.set({ dtr: false, rts: false }, start);
  });
}

// Switch to another serial port and remember it in config.json.
function switchPort(newPath) {
  if (typeof newPath !== 'string' || !/^(COM\d{1,3}|\/dev\/[\w.-]+)$/i.test(newPath)) {
    return { ok: false, error: 'invalid port name' };
  }
  if (newPath === cfg.serialPort && portOpen) return { ok: true };
  log(`switching serial port ${cfg.serialPort} -> ${newPath}`);
  const old = port;
  gen++; // ignore further events from the old port
  clearTimeout(reopenTimer);
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  finish();
  cmdQueue.length = 0;
  parser.buf = Buffer.alloc(0);
  portOpen = false; online = false; status = null; lastSeen = 0; portError = '';
  cfg.serialPort = newPath;
  try {
    const onDisk = fs.existsSync(cfgPath) ? JSON.parse(fs.readFileSync(cfgPath, 'utf8')) : {};
    onDisk.serialPort = newPath;
    fs.writeFileSync(cfgPath, JSON.stringify(onDisk, null, 2) + '\n');
  } catch (e) { log('could not save config.json:', e.message); }
  broadcastMeta();
  const go = () => scheduleReopen(300); // give the OS a moment to release the old handle
  if (old && old.isOpen) old.close(go); else go();
  return { ok: true };
}

async function listPorts() {
  const ports = (await SerialPort.list()).map((p) => ({
    path: p.path,
    label: p.friendlyName || [p.path, p.manufacturer].filter(Boolean).join(' · '),
  }));
  if (!ports.some((p) => p.path === cfg.serialPort)) ports.push({ path: cfg.serialPort, label: `${cfg.serialPort} (not present)` });
  return ports.sort((a, b) => a.path.localeCompare(b.path, undefined, { numeric: true }));
}

function write(buf) {
  if (!port || !portOpen) return false;
  port.write(buf);
  return true;
}

function currentInterval() {
  if (!online) return cfg.pollMs.offline;
  if (status && status.tx) return cfg.pollMs.tx;
  if (status && status.operate) return cfg.pollMs.operate;
  return cfg.pollMs.standby;
}

function schedulePoll(ms) {
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = setTimeout(next, ms ?? currentInterval());
}

// Send the next request: queued key commands take priority over STATUS polls.
function next() {
  pollTimer = null;
  if (!portOpen || pending) return;
  if (lastSeen && Date.now() - lastSeen > cfg.offlineAfterMs) setOffline();
  const c = cmdQueue.shift();
  if (c) send({ kind: 'cmd', code: c.code, name: c.name, tries: 0 });
  else send({ kind: 'status', code: CMD.status, tries: 0 });
}

function send(req) {
  pending = req;
  req.tries++;
  req.sentAt = Date.now();
  write(packet(req.code));
  req.timer = setTimeout(() => {
    pending = null;
    if (req.kind === 'cmd') {
      if (req.tries < cfg.cmdTries) return send(req);
      // Not necessarily lost: the amp may have run the key and dropped only the ACK.
      stats.noAck = (stats.noAck || 0) + 1;
      log(`cmd ${req.name} no ACK after ${req.tries} tries`);
      return schedulePoll(0);
    }
    stats.missed++;
    // Missed reply (the amp drops some requests while streaming LCD frames): retry quickly.
    if (req.tries < cfg.maxRetries + 1) return send(req);
    schedulePoll();
  }, req.kind === 'cmd' ? cfg.cmdAckTimeoutMs : cfg.responseTimeoutMs);
}

function setOffline() {
  if (online) { online = false; log('amplifier not responding'); broadcastMeta(); }
}

// Key commands the browser may send (status/RCU are handled internally).
const ALLOWED = new Set(['input', 'band_down', 'band_up', 'antenna', 'l_minus', 'l_plus',
  'c_minus', 'c_plus', 'tune', 'switch_off', 'power', 'display', 'operate', 'cat',
  'left', 'right', 'set', 'backlight_on', 'backlight_off']);

function runCommand(name) {
  if (name === 'power_on') return powerOn();
  if (!ALLOWED.has(name)) return { ok: false, error: `unknown command ${name}` };
  if (!portOpen) return { ok: false, error: 'serial port not open' };
  log('cmd', name);
  cmdQueue.push({ code: CMD[name], name });
  if (name === 'tune') watchLcd(4000);
  // OFF is refused while something holds power on (warning R), e.g. KTerm or a remote controller.
  if (name === 'switch_off') offWatchUntil = Date.now() + 2500;
  if (!pending) schedulePoll(0); // otherwise sent as soon as the current reply arrives
  return { ok: true };
}

// Power ON: no serial command exists; pulse the USB port's control lines (the same
// sequence KTerm/OH2GEK use), then release both so nothing holds the amp on.
// Verified on COM3 directly: the amp answers ~1 s after the sequence.
let powerBusy = false;
function powerOn() {
  if (!portOpen) return { ok: false, error: 'serial port not open' };
  if (online) return { ok: false, error: 'amplifier is already on' };
  if (powerBusy) return { ok: true };
  powerBusy = true;
  log('cmd power_on (DTR/RTS pulse)');
  const set = (o) => new Promise((r) => port.set(o, (e) => { if (e) log('line set failed:', e.message); r(); }));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  (async () => {
    await set({ dtr: true, rts: false });
    await set({ dtr: false, rts: true });
    await wait(1000);
    await set({ dtr: true, rts: false });
    await wait(2000);
    await set({ dtr: false, rts: false });
    powerBusy = false;
    schedulePoll(0);
  })();
  return { ok: true };
}

// ---------- http + websocket ----------
const pubDir = path.join(__dirname, 'public');
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.json': 'application/json' };

const winPath = path.join(__dirname, 'windows.json');
let winStore = {};
try { winStore = JSON.parse(fs.readFileSync(winPath, 'utf8')); } catch { /* none saved yet */ }
const prefPath = path.join(__dirname, 'prefs.json');
const PREF_KEYS = ['spe.theme', 'spe.compact', 'spe.sound', 'spe.swrThr'];
let prefStore = {};
try { prefStore = JSON.parse(fs.readFileSync(prefPath, 'utf8')); } catch { /* none saved yet */ }

function snapshot() {
  return { type: 'status', online, portOpen, portError, serialPort: cfg.serialPort, lastSeen, status, stats, tuneLed };
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  if (url.pathname === '/api/status') {
    res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    return res.end(JSON.stringify(snapshot()));
  }
  if (url.pathname === '/api/ports' && req.method === 'GET') {
    listPorts().then((ports) => {
      res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
      res.end(JSON.stringify({ current: cfg.serialPort, ports }));
    }, (e) => { res.writeHead(500); res.end(JSON.stringify({ error: e.message })); });
    return;
  }
  if (url.pathname === '/api/port' && req.method === 'POST') {
    let body = '';
    req.on('data', (c) => { body += c; if (body.length > 1000) req.destroy(); });
    req.on('end', () => {
      let r;
      try { r = switchPort(JSON.parse(body).path); } catch { r = { ok: false, error: 'bad request' }; }
      res.writeHead(r.ok ? 200 : 400, { 'content-type': 'application/json' });
      res.end(JSON.stringify(r));
    });
    return;
  }
  // Window size/position per launcher (app.bat passes ?win=<PC name>). Chrome doesn't
  // remember an app window's size and a page can't resize its own window, so the page
  // reports it here and app.bat reads it back (plain text "w,h;x,y") before launching.
  const w = url.pathname.match(/^\/api\/window\/([\w.-]{1,40})$/);
  if (w && req.method === 'GET') {
    const b = winStore[w[1].toUpperCase()];
    res.writeHead(200, { 'content-type': 'text/plain', 'cache-control': 'no-store' });
    return res.end(b ? `${b.w},${b.h};${b.x},${b.y}` : '');
  }
  if (w && req.method === 'POST') {
    let body = '';
    req.on('data', (c) => { body += c; if (body.length > 200) req.destroy(); });
    req.on('end', () => {
      try {
        const v = JSON.parse(body), n = (k, lo, hi) => Math.max(lo, Math.min(hi, Math.round(+v[k])));
        if (!['w', 'h', 'x', 'y'].every((k) => Number.isFinite(+v[k]))) throw 0;
        winStore[w[1].toUpperCase()] = { w: n('w', 200, 10000), h: n('h', 150, 10000), x: n('x', -10000, 10000), y: n('y', -10000, 10000) };
        fs.writeFile(winPath, JSON.stringify(winStore, null, 2) + '\n', () => {});
        res.writeHead(204); res.end();
      } catch { res.writeHead(400); res.end(); }
    });
    return;
  }
  // Page settings per launcher (theme, compact, sound, SWR threshold). Kept here because the
  // launchers close Chrome from outside, which can lose its not-yet-written local storage.
  const pr = url.pathname.match(/^\/api\/prefs\/([\w.-]{1,40})$/);
  if (pr && req.method === 'GET') {
    res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    return res.end(JSON.stringify(prefStore[pr[1].toUpperCase()] || {}));
  }
  if (pr && req.method === 'POST') {
    let body = '';
    req.on('data', (c) => { body += c; if (body.length > 1000) req.destroy(); });
    req.on('end', () => {
      try {
        const v = JSON.parse(body), out = {};
        for (const k of PREF_KEYS) if (typeof v[k] === 'string' && v[k].length <= 10) out[k] = v[k];
        prefStore[pr[1].toUpperCase()] = out;
        fs.writeFile(prefPath, JSON.stringify(prefStore, null, 2) + '\n', () => {});
        res.writeHead(204); res.end();
      } catch { res.writeHead(400); res.end(); }
    });
    return;
  }
  const m = url.pathname.match(/^\/api\/cmd\/([a-z_]+)$/);
  if (m && req.method === 'POST') {
    const r = runCommand(m[1]);
    res.writeHead(r.ok ? 200 : 400, { 'content-type': 'application/json' });
    return res.end(JSON.stringify(r));
  }
  let p = url.pathname === '/' ? '/index.html' : url.pathname;
  const file = path.normalize(path.join(pubDir, p));
  if (!file.startsWith(pubDir)) { res.writeHead(403); return res.end(); }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); return res.end('not found'); }
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(data);
  });
});

const wss = new WebSocketServer({ server, path: '/ws' });
wss.on('connection', (ws) => {
  ws.send(JSON.stringify(snapshot()));
  ws.on('message', (msg) => {
    let m;
    try { m = JSON.parse(msg); } catch { return; }
    if (m && m.cmd) ws.send(JSON.stringify({ type: 'cmd', cmd: m.cmd, ...runCommand(String(m.cmd)) }));
  });
});

function broadcast(obj) {
  const s = JSON.stringify(obj);
  for (const c of wss.clients) if (c.readyState === 1) c.send(s);
}
const broadcastStatus = () => broadcast(snapshot());
const broadcastMeta = () => broadcast(snapshot());

server.listen(cfg.httpPort, cfg.httpHost, () => {
  log(`dashboard on http://${['0.0.0.0', '::'].includes(cfg.httpHost) ? 'localhost' : cfg.httpHost}:${cfg.httpPort}`);
  openPort();
});

// Offline watchdog independent of polling.
setInterval(() => { if (online && Date.now() - lastSeen > cfg.offlineAfterMs) setOffline(); }, 1000);

process.on('SIGINT', () => { log('bye'); if (port && portOpen) port.close(); process.exit(0); });
