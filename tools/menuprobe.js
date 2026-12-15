// Learn what the amp's SET and CAT screens look like and which key leaves them (1.3K/1.5K/2K-FA).
// Run next to the server (VSPE shares the port), with the amp ON, in STANDBY and not transmitting.
// Usage: node tools/menuprobe.js [COM1] [out=menuprobe.log]
//
// Presses only SET, CAT, DISPLAY and OPERATE; never the arrows, so no setting can change (SET on
// an item page confirms the value it already has). After each key it reads one LCD frame
// (RCU ON, 0x80) and one STATUS (0x90), and logs the screen text, the TUNE LED byte, OPERATE /
// STANDBY and the LCD bytes in hex, so the menu screens can be told apart from the normal ones.
const fs = require('fs');
const { SerialPort } = require('serialport');
const path = process.argv[2] || 'COM1';
const outPath = process.argv[3] || 'menuprobe.log';
const port = new SerialPort({ path, baudRate: 115200, autoOpen: false });
const out = fs.createWriteStream(outPath);
const t0 = Date.now();
const log = (...a) => { const l = `${((Date.now() - t0) / 1000).toFixed(2).padStart(7)} ${a.join(' ')}`; console.log(l); out.write(l + '\n'); };
const pkt = (c) => Buffer.from([0x55, 0x55, 0x55, 0x01, c, c]);
const KEY = { display: 0x0c, operate: 0x0d, cat: 0x0e, set: 0x11 };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let buf = Buffer.alloc(0), lcd = null, status = null;
port.on('data', (d) => {
  buf = Buffer.concat([buf, d]);
  for (;;) {
    const i = buf.indexOf(Buffer.from([0xaa, 0xaa, 0xaa]));
    if (i < 0) { buf = buf.subarray(Math.max(0, buf.length - 2)); return; }
    buf = buf.subarray(i);
    if (buf.length < 4) return;
    const cnt = buf[3];
    if (cnt === 0x6a) { if (buf.length < 371) return; lcd = buf.subarray(4, 371); buf = buf.subarray(371); }
    else if (cnt === 0x43) { if (buf.length < 73) return; status = buf.subarray(4, 71).toString('latin1'); buf = buf.subarray(73); }
    else if (cnt === 0x01) { if (buf.length < 6) return; buf = buf.subarray(6); }
    else buf = buf.subarray(3);
  }
});

function text(p) {
  const runs = []; let cur = '';
  for (const b of p) {
    const c = String.fromCharCode((b + 0x20) & 0xff);
    if (/[A-Za-z0-9 .:%\-+/]/.test(c)) cur += c; else { if (cur.trim().length >= 3) runs.push(cur.trim()); cur = ''; }
  }
  if (cur.trim().length >= 3) runs.push(cur.trim());
  return runs.join(' / ');
}

async function snap(label) {
  lcd = null; status = null;
  for (let t = 0; t < 3 && !lcd; t++) { port.write(pkt(0x80)); await sleep(400); }
  for (let t = 0; t < 3 && !status; t++) { port.write(pkt(0x90)); await sleep(300); }
  const f = status ? status.split(',').map((s) => s.trim()) : [];
  const at = f.findIndex((s) => /^\d\d[A-Z]$/.test(s));
  const st = at < 0 ? 'no STATUS' : `${f[at] } ${f[at + 1] === 'O' ? 'OPERATE' : 'STANDBY'} ${f[at + 2]} warn=${f[at + 17]}`;
  log(`[${label}]`, st, '|', lcd ? `led=${(lcd[4] & 0x40) === 0 ? 'ON' : 'off'} menu=${(lcd[4] & 0x20) === 0 ? 'YES' : 'no'} | ${text(lcd)}` : 'no LCD frame');
  if (lcd) out.write(`        hex ${lcd.toString('hex')}\n`);
  return { operate: at >= 0 && f[at + 1] === 'O', ok: at >= 0, text: lcd ? text(lcd) : '', menu: !!lcd && (lcd[4] & 0x20) === 0 };
}

async function press(k, label) { port.write(pkt(KEY[k])); await sleep(1200); return snap(`${label}: after ${k.toUpperCase()}`); }

port.open(async (err) => {
  if (err) { console.error('open failed:', err.message); process.exit(1); }
  log(`${path}: menu probe, writing ${outPath}`);
  let base = await snap('baseline');
  if (base.menu) { log('a menu is open (LCD byte 4 bit 0x20 clear): pressing DISPLAY first'); base = await press('display', 'leave menu'); }
  if (base.menu) { log('still in a menu: stopping'); return finish(); }
  if (!base.ok) { log('no STATUS: is the amp on? stopping'); return finish(); }
  if (base.operate) { log('amp is in OPERATE: put it in STANDBY first. stopping'); return finish(); }
  const same = (t) => t.replace(/[0-9]/g, '#') === base.text.replace(/[0-9]/g, '#');
  // Leave whatever screen we're on: DISPLAY first, then SET; logs which key worked.
  async function home(label) {
    for (const k of ['display', 'display', 'set', 'set', 'set']) {
      const r = await press(k, label);
      if (r.operate) await press('operate', `${label} back to STANDBY`);
      if (same(r.text)) { log(`  -> back to the normal screen after ${k.toUpperCase()}`); return true; }
    }
    log('  -> NOT back to the normal screen: stopping (exit by hand)');
    return false;
  }
  // CAT: an info page (twice: firmware). Is OPERATE ignored there, and what leaves it?
  await press('cat', 'A1');
  let r = await press('operate', 'A2');
  if (r.operate) await press('operate', 'A2 back to STANDBY');
  if (!(await home('A3'))) return finish();
  await press('cat', 'B1');
  await press('cat', 'B2');
  if (!(await home('B3'))) return finish();
  // SET: the SETUP OPTIONS list. Is OPERATE ignored, and what leaves it?
  await press('set', 'C1');
  r = await press('operate', 'C2');
  if (r.operate) await press('operate', 'C2 back to STANDBY');
  if (!(await home('C3'))) return finish();
  const end = await snap('end');
  log(end.operate ? 'WARNING: amp ended in OPERATE' : 'done; compare the screen text with the baseline');
  finish();
});

function finish() { setTimeout(() => { out.end(); port.close(() => process.exit(0)); }, 300); }
