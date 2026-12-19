// Read the amp's settings by driving its menus (1.3K-FA, firmware 09_11_21_B_V3). Proof of concept.
// Run next to the server (VSPE shares the port), amp ON, STANDBY, receiving, KTerm closed, nobody
// pressing dashboard keys.
// Usage: node tools/menuread.js [COM1] [stages=1,2,3,4,5] [outBase=menuread-<time>]
//
// Writes <outBase>.log (readable), <outBase>.jsonl (every frame in hex) and <outBase>.json (summary).
//
// Safety:
// - Only keys 01 0C 0D 0E 0F 10 11 and requests 80 90 can ever be written (allowlist in send()).
// - Each key is allowed only on a recognised screen (allowedKey()). SET on the main menu only when the
//   highlight is verified on CONFIG, ANTENNA, DISPLAY, TEMP/FANS, TUN ANT or RX ANT. Never SET on BEEP,
//   START, CAT, MANUAL TUNE, ALARMS LOG or EXIT. Inside a page only DISPLAY (SET on DISPLAY SETTINGS,
//   where the firmware quits on SET and stores on 0D).
// - Keys are never resent. After every key the screen is re-read and checked. Any surprise, TX,
//   warning, alarm or lost frame: return to the home screen and stop.
const fs = require('fs');
const path = require('path');
const { SerialPort } = require('serialport');
const SPELCD = require('../docs/expert-13k/spe-lcd.js');

const portPath = process.argv[2] || 'COM1';
const stages = (process.argv[3] || '1,2,3,4,5').split(',').map(Number);
const stamp = new Date().toISOString().replace(/[:.]/g, '').slice(0, 15);
const outBase = process.argv[4] || path.join('logs', `menuread-${stamp}`);
fs.mkdirSync(path.dirname(outBase), { recursive: true });
const logOut = fs.createWriteStream(outBase + '.log');
const rawOut = fs.createWriteStream(outBase + '.jsonl');
const t0 = Date.now();
const now = () => Date.now() - t0;
const log = (...a) => { const l = `${(now() / 1000).toFixed(3).padStart(8)} ${a.join(' ')}`; console.log(l); logOut.write(l + '\n'); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hex = (c) => c.toString(16).padStart(2, '0').toUpperCase();

const KEY = { input: 0x01, display: 0x0c, operate: 0x0d, cat: 0x0e, left: 0x0f, right: 0x10, set: 0x11 };
const KEYNAME = Object.fromEntries(Object.entries(KEY).map(([k, v]) => [v, k.toUpperCase()]));
const ALLOWED = new Set([0x01, 0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x80, 0x90]);
const ITEMS = ['CONFIG', 'ANTENNA', 'CAT', 'MANUAL TUNE', 'DISPLAY', 'BEEP', 'START', 'TEMP/FANS', 'ALARMS LOG', 'TUN ANT', 'RX ANT', 'EXIT'];
const ENTER_OK = new Set(['CONFIG', 'ANTENNA', 'DISPLAY', 'TEMP/FANS', 'TUN ANT', 'RX ANT']);
const PAGES = ['CONFIG', 'ANTENNA', 'DISPLAY', 'TEMP/FANS', 'TUN ANT', 'RX ANT'];

class Stop extends Error {}

// ---------- serial and parsing ----------
const port = new SerialPort({ path: portPath, baudRate: 115200, autoOpen: false });
let buf = Buffer.alloc(0);
let lcdWaiter = null, ackWaiter = null, statusWaiter = null;
let lastStatus = null, lastStatusAt = -1e9;
let keysSent = 0;

port.on('data', (d) => {
  buf = Buffer.concat([buf, d]);
  for (;;) {
    const i = buf.indexOf(Buffer.from([0xaa, 0xaa, 0xaa]));
    if (i < 0) { buf = buf.subarray(Math.max(0, buf.length - 2)); return; }
    buf = buf.subarray(i);
    while (buf.length > 3 && buf[3] === 0xaa) buf = buf.subarray(1); // more than three AA: take the last three
    if (buf.length < 4) return;
    const cnt = buf[3];
    if (cnt === 0x6a) {
      if (buf.length < 371) return;
      const frame = Buffer.from(buf.subarray(0, 371));
      buf = buf.subarray(371);
      onLcd(frame);
    } else if (cnt === 0x43) {
      if (buf.length < 73) return;
      const st = parseStatus(buf.subarray(4, 71).toString('latin1'));
      buf = buf.subarray(73);
      if (st) { lastStatus = st; lastStatusAt = now(); if (statusWaiter) statusWaiter(st); }
    } else if (cnt === 0x01) {
      if (buf.length < 6) return;
      const code = buf[4], ok = buf[4] === buf[5];
      buf = buf.subarray(6);
      if (ok && ackWaiter) ackWaiter(code);
    } else buf = buf.subarray(3);
  }
});

function onLcd(frame) {
  let s;
  try { s = SPELCD.decode(frame); } catch (e) { rawOut.write(JSON.stringify({ t: now(), bad: e.message, hex: frame.toString('hex') }) + '\n'); return; }
  s.hex = frame.toString('hex');
  s.at = now();
  if (lcdWaiter) lcdWaiter(s);
}

function parseStatus(text) {
  const f = text.split(',').map((x) => x.trim());
  const at = f.findIndex((x) => /^\d\d[A-Z]$/.test(x));
  if (at < 0 || f.length < at + 19) return null;
  return { model: f[at], operate: f[at + 1] === 'O', so: f[at + 1], tx: f[at + 2] === 'T', rt: f[at + 2], bank: f[at + 3], input: f[at + 4], band: f[at + 5], warn: f[at + 17], alarm: f[at + 18], raw: text };
}

function send(code) {
  if (!ALLOWED.has(code)) throw new Stop(`refused to send 0x${hex(code)} (not in the allowlist)`);
  port.write(Buffer.from([0x55, 0x55, 0x55, 0x01, code, code]));
}

async function readLcd(timeout = 250) {
  return new Promise((resolve) => {
    const tm = setTimeout(() => { lcdWaiter = null; resolve(null); }, timeout);
    lcdWaiter = (s) => { clearTimeout(tm); lcdWaiter = null; resolve(s); };
    send(0x80);
  });
}

async function readStatus(timeout = 400) {
  return new Promise((resolve) => {
    const tm = setTimeout(() => { statusWaiter = null; resolve(null); }, timeout);
    statusWaiter = (s) => { clearTimeout(tm); statusWaiter = null; resolve(s); };
    send(0x90);
  });
}

async function freshScreen(tries = 4) {
  for (let i = 0; i < tries; i++) { const s = await readLcd(); if (s) return s; await sleep(100); }
  return null;
}

// ---------- screen recognition ----------
const norm = (x) => x.replace(/\s+/g, ' ').trim();
const isMenuFlag = (s) => (s.flags & 0x20) === 0;
function kind(s) {
  if (!s) return 'none';
  const r = s.rows;
  if (r[0].includes('SETUP OPTIONS vs. INPUT') && r[2].includes('BEEP') && r[3].includes('START')) return 'main';
  // CAT report and SYSTEM INFO keep the status rows at the bottom, so test them before home.
  if (r.some((x) => x.includes('CAT SETTING REPORT'))) return 'catreport';
  if (r.some((x) => x.includes('SYSTEM INFO')) || r.some((x) => x.includes('Calibration Invalidated'))) return 'sysinfo';
  if (r[0].includes('ALARM') || r.some((x) => x.includes('ALARMS LOG') && !x.includes('CONFIG'))) return 'alarms';
  // Home: status header row plus the standby logo text (EXPERT ...) or the OPERATE meters (PA OUT).
  const header = r[6].includes('BAND') && r[6].includes('ANT') && r[6].includes('CAT');
  const body = r.slice(0, 6).some((x) => x.includes('EXPERT') || x.includes('PA OUT'));
  if (!isMenuFlag(s) && header && body) return 'home';
  if (header) return 'unknown';
  if (r.some((x) => x.includes('DISPLAY SETTINGS'))) return 'displaypage';
  return 'page';
}
function mainFocus(s) {
  const sel = s.selected.filter((z) => z.row >= 1 && z.row <= 4).map((z) => norm(z.label));
  const hits = ITEMS.filter((it) => sel.some((l) => l === it || l.startsWith(it + ' ')));
  return hits.length === 1 ? hits[0] : null;
}
const title = (s) => (s ? norm(s.rows[0]) || norm(s.rows.find((r) => norm(r)) || '') : 'no frame');
const textOf = (s) => s.rows.map((r) => r.replace(/\s+$/, '')).join('\n');

function allowedKey(code, s) {
  const k = kind(s);
  if (code === 0x0c) return k !== 'alarms' && k !== 'none' && k !== 'unknown';
  if (k === 'home') return [0x01, 0x0d, 0x0e, 0x11].includes(code);
  if (k === 'catreport' || k === 'sysinfo') return code === 0x0e;
  if (k === 'main') {
    if (code === 0x0f || code === 0x10) return true;
    if (code === 0x11) return ENTER_OK.has(mainFocus(s));
    return false;
  }
  if (k === 'displaypage') return code === 0x11;
  return false;
}

// ---------- key step ----------
const steps = [];
let curInput = null;
function snapshot(label, s) {
  rawOut.write(JSON.stringify({ t: now(), label, kind: kind(s), flags: s ? hex(s.flags) : null, rows: s ? s.rows : null, hex: s ? s.hex : null }) + '\n');
}

// Press one key from a verified screen `from`, then poll the screen until `want(s)` or timeout.
// Timeout per key adapts to the amp: at least 2.5 s, or 5x the slowest step seen so far.
let slowestMs = 0;
const keyTimeout = () => Math.max(2500, 5 * slowestMs);

// A screen counts as settled once two frames in a row have the same cells and highlight.
async function settled(s, limitMs = 3000) {
  const body = (x) => x.hex.slice(18, 18 + 640 * 2 + 80);
  const tEnd = now() + Math.max(limitMs, keyTimeout());
  let prev = s;
  while (now() < tEnd) {
    await sleep(60);
    const next = await readLcd();
    if (!next) continue;
    if (body(next) === body(prev)) return next;
    prev = next;
  }
  throw new Stop(`screen "${title(prev)}" did not settle`);
}

async function press(code, from, want, label, timeout = keyTimeout()) {
  await guard();
  if (!allowedKey(code, from)) throw new Stop(`key ${KEYNAME[code]} not allowed on screen "${title(from)}" (${kind(from)})`);
  const tSend = now();
  const ack = new Promise((resolve) => {
    const tm = setTimeout(() => { ackWaiter = null; resolve(null); }, 300);
    ackWaiter = (c) => { if (c === code) { clearTimeout(tm); ackWaiter = null; resolve(now()); } };
  });
  send(code);
  keysSent++;
  const tAck = await ack;
  let s = null, polls = 0, tChange = null;
  const fromHex = from.hex.slice(18, 18 + 640 * 2 + 80); // cells + attributes
  while (now() - tSend < timeout) {
    s = await readLcd();
    polls++;
    if (s && tChange === null && s.hex.slice(18, 18 + 640 * 2 + 80) !== fromHex) tChange = s.at - tSend;
    if (s && want(s)) break;
    await sleep(40);
  }
  const ok = !!(s && want(s));
  if (ok) slowestMs = Math.max(slowestMs, s.at - tSend);
  const step = { label, key: KEYNAME[code], ackMs: tAck === null ? null : tAck - tSend, changeMs: tChange, doneMs: ok ? s.at - tSend : null, polls, ok, to: s ? title(s) : 'no frame', focus: s && kind(s) === 'main' ? mainFocus(s) : undefined };
  steps.push(step);
  log(`  ${KEYNAME[code].padEnd(7)} ${label.padEnd(28)} ack=${step.ackMs ?? '-'}ms change=${step.changeMs ?? '-'}ms done=${step.doneMs ?? '-'}ms -> ${kind(s)} "${step.to}"${step.focus ? ` [${step.focus}]` : ''}`);
  if (s) snapshot(`${label}: after ${KEYNAME[code]}`, s);
  if (!ok) throw new Stop(`after ${KEYNAME[code]} (${label}) the screen did not become what was expected: ${kind(s)} "${s ? title(s) : 'no frame'}"`);
  return s;
}

async function guard() {
  if (now() > 15 * 60 * 1000) throw new Stop('overall time limit');
  const st = now() - lastStatusAt < 1500 ? lastStatus : await readStatus();
  if (!st) throw new Stop('no STATUS reply');
  if (st.tx) throw new Stop('amp is transmitting');
  if (st.operate) throw new Stop('amp is in OPERATE');
  if (st.alarm !== 'N') throw new Stop(`alarm ${st.alarm}`);
  if (st.warn !== 'N') throw new Stop(`warning ${st.warn}`);
}

// Return to the normal screen: DISPLAY from a menu page (SET on DISPLAY SETTINGS), CAT from the CAT pages.
async function home(why) {
  for (let i = 0; i < 4; i++) {
    const s = await freshScreen();
    const k = kind(s);
    if (k === 'home') return s;
    if (k === 'none') { log('  home: no LCD frame'); await sleep(500); continue; }
    if (k === 'alarms') throw new Error('on the ALARMS LOG screen: exit with SET by hand');
    if (k === 'unknown') throw new Error(`unrecognised screen "${title(s)}": check the amp by hand`);
    const code = k === 'displaypage' ? 0x11 : (k === 'catreport' || k === 'sysinfo') ? 0x0e : 0x0c;
    log(`  home (${why}): on ${k} "${title(s)}", pressing ${KEYNAME[code]}`);
    if (!allowedKey(code, s)) throw new Error(`cannot leave ${k} safely`);
    send(code); keysSent++;
    await sleep(800);
  }
  const s = await freshScreen();
  if (kind(s) !== 'home') throw new Error(`could not get back to the normal screen (on "${title(s)}")`);
  return s;
}

// ---------- the reads ----------
async function startState() {
  let st = await readStatus(800);
  for (let i = 0; !st && i < 30; i++) { await sleep(1000); st = await readStatus(800); }
  if (!st) throw new Stop('no STATUS: is the amp on?');
  log(`STATUS ${st.model} ${st.so} ${st.rt} bank=${st.bank} input=${st.input} band=${st.band} warn=${st.warn} alarm=${st.alarm}`);
  if (st.model !== '13K') throw new Stop(`model ${st.model}: this proof of concept is for the 1.3K-FA only`);
  if (st.tx) throw new Stop('amp is transmitting');
  let s = await freshScreen();
  if (!s) throw new Stop('no LCD frame');
  log(`LCD flags=${hex(s.flags)} kind=${kind(s)} "${title(s)}"`);
  snapshot('start', s);
  if (kind(s) !== 'home') { s = await home('start'); }
  let changedOperate = false;
  if (st.operate) {
    log('amp is in OPERATE (receiving): pressing OPERATE once for STANDBY');
    send(KEY.operate); keysSent++;
    for (let i = 0; i < 20; i++) { await sleep(150); st = await readStatus(); if (st && !st.operate) break; }
    if (!st || st.operate) throw new Stop('could not get to STANDBY');
    changedOperate = true;
  }
  if (st.warn !== 'N' || st.alarm !== 'N') throw new Stop(`warning ${st.warn} / alarm ${st.alarm}`);
  curInput = st.input;
  return { status: st, screen: await freshScreen(), changedOperate };
}

async function catReport(result) {
  log('-- CAT report');
  let s = await home('cat start');
  s = await press(KEY.cat, s, (x) => kind(x) === 'catreport', 'CAT setting report');
  s = await settled(s);
  result.catReport = textOf(s);
  s = await press(KEY.cat, s, (x) => kind(x) === 'sysinfo', 'system info');
  s = await settled(s);
  result.systemInfo = textOf(s);
  const m = s.rows[2].slice(13).trim();
  if (m) result.firmware = m.split(/\s+/)[0];
  s = await press(KEY.cat, s, (x) => kind(x) === 'home', 'back to home');
  return s;
}

async function openMain(s) {
  s = await press(KEY.set, s, (x) => kind(x) === 'main' && !!mainFocus(x), 'open SET menu');
  const m = s.rows[0].match(/INPUT (\d)/);
  if (m && curInput && m[1] !== curInput) throw new Stop(`menu says INPUT ${m[1]} but STATUS says ${curInput}`);
  return s;
}

async function moveTo(s, target) {
  for (let n = 0; n < 14; n++) {
    const f = mainFocus(s);
    if (f === target) return s;
    const i = ITEMS.indexOf(f), j = ITEMS.indexOf(target);
    const fwd = (j - i + 12) % 12;
    const code = fwd <= 6 ? KEY.right : KEY.left;
    const expect = ITEMS[(i + (code === KEY.right ? 1 : 11)) % 12];
    s = await press(code, s, (x) => kind(x) === 'main' && mainFocus(x) === expect, `move to ${expect}`);
  }
  throw new Stop(`could not reach ${target}`);
}

async function walkMain(result) {
  log('-- main menu walk');
  let s = await home('walk start');
  s = await openMain(s);
  result.mainMenu = textOf(s);
  const order = [mainFocus(s)];
  for (let n = 0; n < 12; n++) {
    const expect = ITEMS[(ITEMS.indexOf(mainFocus(s)) + 1) % 12];
    s = await press(KEY.right, s, (x) => kind(x) === 'main' && mainFocus(x) === expect, `right to ${expect}`);
    order.push(mainFocus(s));
  }
  result.walkOrder = order;
  s = await press(KEY.display, s, (x) => kind(x) === 'home', 'close menu');
  return s;
}

async function readPages(result) {
  result.pages = result.pages || {};
  let s = await home('pages start');
  s = await openMain(s);
  result.mainMenu = textOf(s);
  const st = SPELCD.settings(s);
  result.beep = st.beep; result.startup = st.startup;
  s = await press(KEY.display, s, (x) => kind(x) === 'home', 'close menu');
  for (const p of PAGES) {
    log(`-- page ${p}`);
    s = await openMain(s);
    s = await moveTo(s, p);
    if (!ENTER_OK.has(mainFocus(s)) || mainFocus(s) !== p) throw new Stop(`focus is ${mainFocus(s)}, not ${p}`);
    s = await press(KEY.set, s, (x) => kind(x) !== 'main' && kind(x) !== 'home' && kind(x) !== 'none', `enter ${p}`);
    const again = await settled(s);
    if (kind(again) === 'alarms' || kind(again) === 'home' || kind(again) === 'main') throw new Stop(`entered ${p} but now on ${kind(again)}`);
    result.pages[p] = { text: textOf(again), focus: again.selected.map((z) => z.label), flags: hex(again.flags), parsed: SPELCD.settings(again) };
    snapshot(`page ${p}`, again);
    log(textOf(again).split('\n').map((r) => '      | ' + r).join('\n'));
    if (kind(again) === 'displaypage') {
      s = await press(KEY.set, again, (x) => kind(x) === 'main' || kind(x) === 'home', `leave ${p} with SET`);
      if (kind(s) === 'main') s = await press(KEY.display, s, (x) => kind(x) === 'home', 'close menu');
    } else {
      s = await press(KEY.display, again, (x) => kind(x) === 'home', `leave ${p}`);
    }
  }
  return s;
}

async function switchInput() {
  let s = await home('input switch');
  const before = curInput;
  const want = before === '1' ? '2' : '1';
  log(`-- INPUT ${before} -> ${want}`);
  s = await press(KEY.input, s, (x) => kind(x) === 'home', `input ${want}`);
  let st = null;
  for (let i = 0; i < 15; i++) { await sleep(150); st = await readStatus(); if (st && st.input === want) break; }
  if (!st || st.input !== want) throw new Stop(`input did not change to ${want}`);
  curInput = want;
  await sleep(300);
  return freshScreen();
}

async function oneInput(withWalk) {
  const r = { input: curInput };
  await catReport(r);
  if (withWalk) await walkMain(r);
  await readPages(r);
  return r;
}

// ---------- main ----------
const summary = { port: portPath, stages, started: new Date().toISOString(), runs: [], steps };
port.open(async (err) => {
  if (err) { console.error('open failed:', err.message); process.exit(1); }
  log(`${portPath}: menu read, stages ${stages.join(',')}, writing ${outBase}.*`);
  let start = null, startInput = null;
  try {
    start = await startState();
    startInput = curInput;
    summary.startStatus = start.status;
    const single = {};
    if (stages.includes(1)) await catReport(single);
    if (stages.includes(2)) await walkMain(single);
    if (stages.includes(3)) await readPages(single);
    if (Object.keys(single).length) { single.input = curInput; summary.single = single; }
    if (stages.includes(4)) {
      await switchInput();
      const r = { input: curInput };
      await catReport(r);
      await readPages(r);
      summary.input2 = r;
      await switchInput();
    }
    if (stages.includes(5)) {
      for (let run = 1; run <= 3; run++) {
        log(`== full timed read ${run}/3`);
        const tStart = now(), k0 = keysSent;
        const a = await oneInput(false);
        await switchInput();
        const b = await oneInput(false);
        await switchInput();
        const ms = now() - tStart;
        summary.runs.push({ run, ms, keys: keysSent - k0, inputs: [a, b] });
        log(`== run ${run}: ${(ms / 1000).toFixed(1)} s, ${keysSent - k0} keys`);
      }
      const same = summary.runs.every((r) => JSON.stringify(r.inputs) === JSON.stringify(summary.runs[0].inputs));
      summary.runsIdentical = same;
      log(same ? 'all three runs read the same screens' : 'WARNING: the runs differ (see the .json)');
    }
    summary.result = 'ok';
  } catch (e) {
    summary.result = 'stopped';
    summary.reason = e.message;
    log(`STOP: ${e.message}`);
    try { await home('after stop'); } catch (e2) { log(`could not return home: ${e2.message}`); summary.homeError = e2.message; }
  }
  try {
    if (startInput && curInput && curInput !== startInput) await switchInput();
    if (start && start.changedOperate) {
      const s = await freshScreen();
      if (kind(s) === 'home') { log('restoring OPERATE'); send(KEY.operate); keysSent++; await sleep(1000); }
    }
  } catch (e) { log(`restore failed: ${e.message}`); summary.restoreError = e.message; }
  const end = await readStatus(800);
  const endScreen = await freshScreen();
  summary.endStatus = end;
  summary.endScreen = endScreen ? kind(endScreen) : 'none';
  const ok = steps.filter((x) => x.ok && x.doneMs !== null).map((x) => x.doneMs).sort((a, b) => a - b);
  const pct = (p) => ok.length ? ok[Math.min(ok.length - 1, Math.floor(p * ok.length))] : null;
  summary.timing = { slowestMs, finalTimeoutMs: keyTimeout(), keys: keysSent, steps: steps.length, medianMs: pct(0.5), p90Ms: pct(0.9), maxMs: ok.length ? ok[ok.length - 1] : null, missingAcks: steps.filter((x) => x.ackMs === null).length, totalS: now() / 1000 };
  log(`end: ${end ? `${end.so} ${end.rt} input=${end.input} warn=${end.warn}` : 'no STATUS'}, screen ${summary.endScreen}`);
  log(`timing: ${steps.length} steps, median ${summary.timing.medianMs} ms, p90 ${summary.timing.p90Ms} ms, max ${summary.timing.maxMs} ms, missing acks ${summary.timing.missingAcks}`);
  fs.writeFileSync(outBase + '.json', JSON.stringify(summary, null, 2));
  setTimeout(() => { logOut.end(); rawOut.end(); port.close(() => process.exit(summary.result === 'ok' ? 0 : 2)); }, 300);
});
