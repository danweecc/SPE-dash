// Try a control-line power-on sequence on the USB port, then poll STATUS to see if the amp wakes.
// Usage: node tools/powertest.js COM3 <seq>
//   seq "vu2cpl": DTR 1 -> DTR 0, RTS 1, wait 1 s, DTR 1, RTS 0   (reported working on USB)
//   seq "rts":    RTS high 1 s, then low
//   seq "dtr":    DTR high 1 s, then low
const { SerialPort } = require('serialport');
const { FrameParser, packet, CMD } = require('../lib/protocol');
const [path = 'COM3', seq = 'vu2cpl'] = process.argv.slice(2);
const port = new SerialPort({ path, baudRate: 115200, autoOpen: false });
const t0 = Date.now();
const log = (...a) => console.log(((Date.now() - t0) / 1000).toFixed(2).padStart(6), ...a);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const set = (o) => new Promise((r) => port.set(o, (e) => { log('set', JSON.stringify(o), e ? e.message : ''); r(); }));
let first = true;
const p = new FrameParser({ onStatus: (s) => { if (first) { log('AMP ANSWERED:', s.raw); first = false; } } });
port.on('data', (d) => p.push(d));
port.open(async (e) => {
  if (e) return log('open failed', e.message);
  await set({ dtr: false, rts: false });
  await sleep(500);
  if (seq === 'vu2cpl') {
    await set({ dtr: true }); await set({ dtr: false, rts: true });
    await sleep(1000); await set({ dtr: true, rts: false });
  } else if (seq === 'rts') {
    await set({ rts: true }); await sleep(1000); await set({ rts: false });
  } else if (seq === 'dtr') {
    await set({ dtr: true }); await sleep(1000); await set({ dtr: false });
  }
  for (let i = 0; i < 24; i++) { port.write(packet(CMD.status)); await sleep(500); }
  log(first ? 'no answer within 12 s' : 'done');
  port.close();
});
