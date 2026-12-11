// Send STATUS requests at a fixed interval and report response latency / misses.
// Usage: node tools/latency.js COM1 300 15
const { SerialPort } = require('serialport');
const { FrameParser, packet, CMD } = require('../lib/protocol');
const [path = 'COM1', ivl = '300', secs = '15'] = process.argv.slice(2);
const port = new SerialPort({ path, baudRate: 115200 });
let sent = 0, got = 0, tSent = 0, raw = 0, acks = 0;
const lat = [];
const p = new FrameParser({
  onStatus: () => { got++; lat.push(Date.now() - tSent); },
  onAck: () => acks++,
  onBadFrame: (w) => console.log('bad', w),
});
port.on('data', (d) => { raw += d.length; p.push(d); });
port.on('open', () => {
  port.set({ dtr: false, rts: false });
  const t = setInterval(() => { tSent = Date.now(); sent++; port.write(packet(CMD.status)); }, Number(ivl));
  setTimeout(() => {
    clearInterval(t);
    setTimeout(() => {
      lat.sort((a, b) => a - b);
      console.log({ ivl, sent, got, rawBytes: raw, acks, latMin: lat[0], latMed: lat[lat.length >> 1], latMax: lat[lat.length - 1] });
      port.close();
    }, 500);
  }, Number(secs) * 1000);
});
