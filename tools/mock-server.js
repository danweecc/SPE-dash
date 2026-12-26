// Demo server for screenshots and UI testing without an amplifier.
// Serves the dashboard from public/ and plays a scripted amp state over the same WebSocket
// and HTTP API as spe-server, so the web page and the native app (SPE Dash) both work with it.
//
//   node tools/mock-server.js [scenario] [--model 10K|13K|15K|15T|20K] [--port 8099] [--usbid]
//
// Scenarios: standby, operate, tx, highswr, infswr, lowswr, tuneinf, warning, alarm, connecting, offline, closed, tune
// (tune plays ARMED -> TUNING -> TUNE DONE, restarting for each new connection).
// The arrow keys step a FlexRadio drive limit, shown for 3 s as on the amp.
// Switch while running: GET /mock/<scenario>, or GET /mock/model/<id> for another amp model
// (the 2K-FA reports bank "x" and three heatsink temperatures; the others one; 10K is the
// 1K-FA as spe-server reports it: no bank or ATU field, HALF / FULL power).
// Releasing and connecting the port (port menu, /api/port/release and /connect) works too.
// --usbid connects through an amp in USB ID mode (FTDI:A6008XYZ, Windows D2XX) instead of COM3;
// GET /mock/usbid/on|off switches it while running.
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const { WebSocketServer } = require('ws');
const { profile } = require('../lib/protocol');

const args = process.argv.slice(2);
const portArg = args.indexOf('--port');
const PORT = portArg >= 0 ? Number(args[portArg + 1]) : 8099;
const modelArg = args.indexOf('--model');
let model = modelArg >= 0 ? args[modelArg + 1] : '13K';
let scenario = args.find((a, i) => !a.startsWith('--') && !['--port', '--model'].includes(args[i - 1])) || 'standby';
let usbId = args.includes('--usbid');
let released = false;
const SERIAL = 'A6008XYZ';
const portPath = () => (usbId ? `FTDI:${SERIAL}` : 'COM3');
const PUBLIC = path.join(__dirname, '..', 'public');

const base = {
  alarm: 'N', alarmText: '', atu: 'a', atuText: 'ATU ON', band: '20m', bandCode: '05', bank: 'A',
  current: 0, input: 1, level: 'H', levelText: 'HIGH', model: '13K', operate: false, power: 0,
  rxAntenna: '0r', swrAnt: 0, swrAtu: 0, tempCombiner: 31, tempLower: 30, tempUpper: 33, tx: false,
  txAntenna: 1, voltage: 48.2, warning: 'N', warningText: '',
};
// Per model: the ID, its profile, and what that model reports differently. Output power in the
// scenarios is scaled from the 1.3K-FA figures to the model's rating.
function S(o) {
  const prof = profile(model), k = prof.levelWatts.H / 1300, two = model === '20K';
  const st = { ...base, ...o, model, profile: prof };
  st.power = Math.round(st.power * k);
  if (st.current) st.current = +(st.current * k).toFixed(1);
  if (two || model === '10K') st.bank = 'x'; // no memory banks
  if (model === '10K') {
    Object.assign(st, { atu: '', atuText: '', level: st.level === 'L' ? 'L' : 'H', levelText: st.level === 'L' ? 'HALF' : 'FULL' });
    if (st.operate && st.tx) st.gain = 16.4;
  }
  else { st.tempLower = 0; st.tempCombiner = 0; } // one heatsink sensor
  return st;
}
let STATES, TUNE;
function build() {
STATES = {
  standby: { status: S({}) },
  operate: { status: S({ operate: true }) },
  tx: { status: S({ operate: true, tx: true, power: 1085, swrAnt: 1.32, swrAtu: 1.06, voltage: 46.9, current: 31.8, tempUpper: 47, tempLower: 44 }) },
  // The amp's "inf" (31 or more).
  infswr: { status: S({ tx: true, power: 20, swrAnt: 99.99, swrAtu: 99.99, voltage: 48.0, current: 2.1, warning: 'S', warningText: 'SWR ANTENNA' }) },
  // The amp's own SWR warning below the dashboard's default threshold.
  lowswr: { status: S({ tx: true, power: 20, swrAnt: 1.95, swrAtu: 1.85, voltage: 48.0, current: 2.1, warning: 'S', warningText: 'SWR ANTENNA' }) },
  // The same during a tune: no SWR warning.
  tuneinf: { status: S({ level: 'L', levelText: 'LOW', tx: true, power: 20, swrAnt: 99.99, swrAtu: 99.99, voltage: 48.0, current: 2.1, warning: 'S', warningText: 'SWR ANTENNA' }), tuneLed: true },
  highswr: { status: S({ operate: true, tx: true, band: '40m', bandCode: '03', power: 820, swrAnt: 2.6, swrAtu: 2.31, voltage: 47.1, current: 27.5, tempUpper: 45 }) },
  warning: { status: S({ operate: true, warning: 'T', warningText: 'AMPLIFIER TEMPERATURE', tempUpper: 63, tempLower: 58 }) },
  alarm: { status: S({ alarm: 'S', alarmText: 'SWR EXCEEDING LIMITS', swrAnt: 3.4, swrAtu: 3.1 }) },
  connecting: { status: null, online: false, connecting: true },
  offline: { status: S({}), online: false },
  closed: { status: null, online: false, portOpen: false, portError: 'Access denied' },
};
TUNE = [
  [0, { status: S({ level: 'L', levelText: 'LOW' }), tuneLed: true }],
  [1200, { status: S({ level: 'L', levelText: 'LOW', tx: true, power: 22, swrAtu: 1.85, swrAnt: 2.1, voltage: 48.0, current: 2.1 }), tuneLed: true }],
  [2400, { status: S({ level: 'L', levelText: 'LOW', tx: true, power: 24, swrAtu: 1.12, swrAnt: 1.95, voltage: 48.0, current: 2.2 }), tuneLed: false }],
];
}
build();

function frame(st) {
  if (released) st = { status: null, online: false, portOpen: false };
  return {
    type: 'status', lastSeen: Date.now(), online: st.online !== false, portOpen: st.portOpen !== false, portReleased: released, connecting: !!st.connecting,
    portError: st.portError || '', serialPort: portPath(), server: { version: '0.5.13', built: 'demo' },
    stats: { frames: 1000, missed: 2, badFrames: 0, acks: 10, lastAckMs: 30, rxBytes: 75000 },
    status: st.status, tuneLed: 'tuneLed' in st ? st.tuneLed : null,
  };
}
let current = frame(STATES[scenario] || STATES.standby);
let drive = 30, driveTimer = null;
function arrow(cmd) {
  if (cmd !== 'left' && cmd !== 'right') return;
  drive = Math.max(0, Math.min(100, drive + (cmd === 'right' ? 1 : -1)));
  const show = (v) => { current = { ...current, driveLimit: v }; wss.clients.forEach((ws) => send(ws, current)); };
  show(drive);
  clearTimeout(driveTimer);
  driveTimer = setTimeout(() => show(null), 3000);
}

const wss = new WebSocketServer({ noServer: true });
const send = (ws, f) => ws.readyState === 1 && ws.send(JSON.stringify(f));
function play(ws) {
  if (scenario !== 'tune') return send(ws, (current = frame(STATES[scenario] || STATES.standby)));
  for (const [ms, st] of TUNE) setTimeout(() => send(ws, (current = frame(st))), ms);
}
wss.on('connection', (ws) => {
  play(ws);
  ws.on('message', (d) => {
    try { const m = JSON.parse(d); send(ws, { type: 'cmd', cmd: m.cmd, ok: true }); arrow(m.cmd); } catch { /* ignore */ }
  });
});
setInterval(() => wss.clients.forEach((ws) => send(ws, { ...current, lastSeen: Date.now() })), 3000);

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  const json = (o) => { res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify(o)); };
  if (url.pathname.startsWith('/mock/model/')) {
    model = url.pathname.slice(12).toUpperCase();
    build();
    current = frame(STATES[scenario] || STATES.standby);
    wss.clients.forEach(play);
    return json({ model, scenario });
  }
  if (url.pathname.startsWith('/mock/usbid/')) {
    usbId = url.pathname.endsWith('/on');
    current = frame(STATES[scenario] || STATES.standby);
    wss.clients.forEach(play);
    return json({ usbId });
  }
  if (url.pathname.startsWith('/mock/')) {
    scenario = url.pathname.slice(6);
    wss.clients.forEach(play);
    return json({ scenario });
  }
  if (url.pathname === '/api/status') return json(current);
  if (url.pathname === '/api/ports') {
    const ports = [{ path: 'COM1', label: 'COM1 (Communications Port)', present: true }];
    if (usbId) ports.push({ path: `FTDI:${SERIAL}`, label: `${SERIAL} (SPE EXPERT, USB ID)`, present: true });
    else ports.push({ path: 'COM3', label: 'COM3 (USB Serial Port)', present: true });
    return json({ current: portPath(), ports });
  }
  if (url.pathname === '/api/port/release' || url.pathname === '/api/port/connect' || url.pathname === '/api/port') {
    released = url.pathname === '/api/port/release';
    wss.clients.forEach(play);
    return json({ ok: true });
  }
  if (url.pathname.startsWith('/api/prefs/') || url.pathname.startsWith('/api/window/')) return req.method === 'GET' ? json({}) : json({ ok: true });
  if (url.pathname.startsWith('/api/cmd/')) arrow(url.pathname.slice(9));
  if (url.pathname.startsWith('/api/cmd/')) return json({ ok: true });
  const file = path.join(PUBLIC, url.pathname === '/' ? 'index.html' : path.normalize(url.pathname));
  if (!file.startsWith(PUBLIC) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
server.on('upgrade', (req, sock, head) => {
  if (new URL(req.url, 'http://x').pathname !== '/ws') return sock.destroy();
  wss.handleUpgrade(req, sock, head, (ws) => wss.emit('connection', ws, req));
});
server.listen(PORT, '127.0.0.1', () => console.log(`demo dashboard: http://localhost:${PORT}/  (scenario ${scenario}, model ${model})`));
