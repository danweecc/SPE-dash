// Raw probe: open the port, listen passively for a moment, then send STATUS (0x90) a few times
// and hex-dump everything received. Usage: node tools/probe.js [COM1] [baud]
const { SerialPort } = require('serialport');
const path = process.argv[2] || 'COM1';
const baudRate = Number(process.argv[3] || 115200);
const port = new SerialPort({ path, baudRate, autoOpen: false });

let buf = Buffer.alloc(0);
const t0 = Date.now();
port.on('data', (d) => { buf = Buffer.concat([buf, d]); });

function dump(label) {
  console.log(`--- ${label}: ${buf.length} bytes (t=${Date.now() - t0}ms)`);
  for (let i = 0; i < Math.min(buf.length, 2048); i += 32) {
    const s = buf.subarray(i, i + 32);
    const hex = [...s].map((b) => b.toString(16).padStart(2, '0')).join(' ');
    const asc = [...s].map((b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : '.')).join('');
    console.log(hex.padEnd(96), asc);
  }
  buf = Buffer.alloc(0);
}

port.open(async (err) => {
  if (err) { console.error('open failed:', err.message); process.exit(1); }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  await sleep(1500);
  dump('passive 1.5s');
  for (let i = 0; i < 3; i++) {
    port.write(Buffer.from([0x55, 0x55, 0x55, 0x01, 0x90, 0x90]));
    await sleep(400);
    dump(`after STATUS #${i + 1}`);
  }
  port.close();
});
