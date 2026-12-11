// Log every status change pushed by the running dashboard server.
// Usage: node tools/watch.js [seconds] [ws://localhost:8080/ws]
const WebSocket = require('ws');
const secs = Number(process.argv[2] || 180);
const ws = new WebSocket(process.argv[3] || 'ws://localhost:8080/ws');
const t0 = Date.now();
ws.on('message', (d) => {
  const m = JSON.parse(d);
  if (m.type !== 'status' || !m.status) return;
  const s = m.status;
  console.log(((Date.now() - t0) / 1000).toFixed(2).padStart(7),
    m.online ? '' : 'OFFLINE', s.raw);
});
setTimeout(() => { console.log('done'); process.exit(0); }, secs * 1000);
