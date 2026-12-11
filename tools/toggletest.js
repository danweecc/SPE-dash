// Toggle OPERATE N times through the running server and check each press took effect.
// Usage: node tools/toggletest.js [count] [gapMs]
const base = 'http://localhost:8080';
const n = Number(process.argv[2] || 6), gap = Number(process.argv[3] || 3000);
const get = async () => (await (await fetch(base + '/api/status')).json());
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  let ok = 0;
  for (let i = 1; i <= n; i++) {
    const before = await get();
    await fetch(base + '/api/cmd/operate', { method: 'POST' });
    await sleep(gap);
    const after = await get();
    const changed = before.status.operate !== after.status.operate;
    const acked = after.stats.acks > before.stats.acks;
    if (changed) ok++;
    console.log(`#${i} ${before.status.operate ? 'OPER' : 'STBY'} -> ${after.status.operate ? 'OPER' : 'STBY'}`,
      changed ? 'CHANGED' : 'NO CHANGE', acked ? 'ack' : 'NO ACK');
  }
  console.log(`${ok}/${n} presses took effect`);
})();
