// Capture the amp's LCD (RCU) frames next to the running server (VSPE shares COM1) and log
// the TUNE LED, RX/TX and the screen text whenever any of them changes.
// Usage: node tools/rcuwatch.js [seconds=180] [COM1] [tickMs=500]
//
// The amp sends an LCD frame after RCU ON (0x80), and only when the screen changed, so RCU ON is
// re-sent every tick (vu2cpl/spe-remote does OFF->ON; try that with TOGGLE=1). TUNE LED = frame
// byte 8 (AA AA AA 6A + 4), mask 0x40, CLEAR = LED on (from vu2cpl/spe-remote, unverified here).
// Screen text: bytes + 0x20 are ASCII. RCU OFF is sent at the end unless KEEP_RCU=1 (KTerm).
const { SerialPort } = require('serialport');
const secs = Number(process.argv[2] || 180);
const path = process.argv[3] || 'COM1';
const tickMs = Number(process.argv[4] || 500);
const port = new SerialPort({ path, baudRate: 115200, autoOpen: false });
const t0 = Date.now();
const ts = () => ((Date.now() - t0) / 1000).toFixed(2).padStart(7);
const pkt = (c) => Buffer.from([0x55, 0x55, 0x55, 0x01, c, c]);

let buf = Buffer.alloc(0), quiet = null;
let rxtx = '?', opby = '?', pwr = '?', warn = '?', led = null, text = '', frames = 0;
let lastLine = '';

function show(why) {
  const line = `${opby} ${rxtx} ${pwr}W warn=${warn} LED=${led === null ? '?' : led ? 'ON ' : 'off'} | ${text}`;
  if (line !== lastLine) { console.log(ts(), line, why ? `(${why})` : ''); lastLine = line; }
}

function lcdText(f) {
  // Printable runs of (byte + 0x20); keep runs of 3+ characters.
  const runs = [];
  let cur = '';
  for (const b of f) {
    const c = b + 0x20;
    if (c >= 0x20 && c < 0x7f && /[A-Za-z0-9 .:%\-+/°]/.test(String.fromCharCode(c))) cur += String.fromCharCode(c);
    else { if (cur.trim().length >= 3) runs.push(cur.trim()); cur = ''; }
  }
  if (cur.trim().length >= 3) runs.push(cur.trim());
  return runs.join(' / ');
}

function onRcu(frame) {
  frames++;
  const p = frame.subarray(4);
  if (p.length > 4) led = (p[4] & 0x40) === 0;
  text = lcdText(p);
  show('lcd');
}

function parse() {
  for (;;) {
    let i = -1;
    for (let k = 0; k + 2 < buf.length; k++) if (buf[k] === 0xaa && buf[k + 1] === 0xaa && buf[k + 2] === 0xaa) { i = k; break; }
    if (i < 0) return;
    if (i > 0) buf = buf.subarray(i);
    if (buf.length < 4) return;
    const cnt = buf[3];
    if (cnt === 0x43) {
      if (buf.length < 73) return;
      const f = buf.subarray(4, 71).toString('latin1').split(',').map((s) => s.trim());
      const at = f.findIndex((s) => /^\d\dK$/.test(s));
      if (at >= 0) { opby = f[at + 1]; rxtx = f[at + 2]; pwr = Number(f[at + 9]); warn = f[at + 17]; show(); }
      buf = buf.subarray(73);
    } else if (cnt === 0x01) {
      if (buf.length < 6) return;
      buf = buf.subarray(6);
    } else if (cnt === 0x6a) {
      // Variable length: ends at the next sync, or after a quiet gap (flushed by the timer).
      let n = -1;
      for (let k = 4; k + 2 < buf.length; k++) if (buf[k] === 0xaa && buf[k + 1] === 0xaa && buf[k + 2] === 0xaa) { n = k; break; }
      if (n < 0) return;
      onRcu(buf.subarray(0, n));
      buf = buf.subarray(n);
    } else buf = buf.subarray(3);
  }
}

port.on('data', (d) => {
  buf = Buffer.concat([buf, d]);
  parse();
  clearTimeout(quiet);
  quiet = setTimeout(() => {
    if (buf.length > 8 && buf[0] === 0xaa && buf[3] === 0x6a) { onRcu(buf); buf = Buffer.alloc(0); }
  }, 300);
});

port.open((err) => {
  if (err) { console.error('open failed:', err.message); process.exit(1); }
  console.log(`${path}: RCU ${process.env.TOGGLE ? 'OFF->ON' : 'ON'} every ${tickMs} ms for ${secs} s`);
  const tick = setInterval(() => {
    if (process.env.TOGGLE) { port.write(pkt(0x81)); setTimeout(() => port.write(pkt(0x80)), 50); }
    else port.write(pkt(0x80));
  }, tickMs);
  setTimeout(() => {
    clearInterval(tick);
    if (!process.env.KEEP_RCU) port.write(pkt(0x81));
    console.log(ts(), `done, ${frames} LCD frames`);
    setTimeout(() => port.close(() => process.exit(0)), 300);
  }, secs * 1000);
});
