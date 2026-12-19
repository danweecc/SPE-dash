#!/usr/bin/env node
// CAT write and OPERATE-start test on a real amp, through a spe-server's /api/settings:
//   1. put the amp in OPERATE (if it isn't) and check that a settings job is refused there
//   2. STANDBY, full read saved as a backup
//   3. change CAT on INPUT 2 only (expected unused: NONE) to KENWOOD / ALL / 9600, read back:
//      only INPUT 2 may differ
//   4. restore the backup (CAT back to the old INPUT 2), full read must equal the backup
//   5. back to OPERATE if the amp was in OPERATE at the start
// INPUT 1's CAT is never changed. Stops (and restores) on anything unexpected.
// Usage: node cat_test.js [http://localhost:8098] [output folder]
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');

const base = process.argv[2] || 'http://localhost:8098';
const outDir = process.argv[3] || '.';
const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
const logFile = path.join(outDir, `cat-test-${stamp}.log`);
const log = (...a) => { const s = `${new Date().toISOString().slice(11, 23)} ${a.join(' ')}`; console.log(s); fs.appendFileSync(logFile, s + '\n'); };

function call(method, p, body, timeoutMs = 20 * 60 * 1000) {
  return new Promise((resolve, reject) => {
    const u = new URL(p, base);
    const data = body === undefined ? null : Buffer.from(JSON.stringify(body));
    const req = http.request(u, { method, headers: data ? { 'content-type': 'application/json', 'content-length': data.length } : {}, timeout: timeoutMs }, (res) => {
      let s = '';
      res.on('data', (c) => (s += c));
      res.on('end', () => { try { resolve(JSON.parse(s)); } catch { resolve({ ok: false, error: `HTTP ${res.statusCode}: ${s.slice(0, 200)}` }); } });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function settings(req) {
  const t = Date.now();
  const v = await call('POST', '/api/settings', req);
  log(`${req.action}: ${v.ok ? 'ok' : 'FAILED ' + v.error} in ${((Date.now() - t) / 1000).toFixed(1)} s`);
  return v;
}
const status = async () => (await call('GET', '/api/status', undefined, 10000));
// Key order doesn't matter (the amp's read and a written target list fields in different orders).
const canon = (v) => (Array.isArray(v) ? v.map(canon) : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v);
const same = (a, b) => JSON.stringify(canon(a)) === JSON.stringify(canon(b));



(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  let st = await status();
  if (!st.online) { log('amp not online: stopping'); process.exit(2); }
  log(`amp: ${st.status.model}, ${st.status.operate ? 'OPERATE' : 'STANDBY'}, band ${st.status.band}, input ${st.status.input}, ${st.status.tx ? 'TX' : 'RX'}`);
  if (st.status.tx) { log('amp is transmitting: stopping'); process.exit(2); }
  const wasOperate = !!st.status.operate;
  let failed = false, backup = null, changed = false;
  try {
    // 1. OPERATE start.
    if (!st.status.operate) {
      log('switching to OPERATE to test starting from there');
      await call('POST', '/api/cmd/operate', {});
      await sleep(2500);
      st = await status();
      if (!st.status.operate) throw new Error('amp did not go to OPERATE');
    }
    const refused = await settings({ action: 'readAll' });
    if (refused.ok) throw new Error('a settings job ran in OPERATE: it must be refused');
    log(`refused in OPERATE as expected: "${refused.error}"`);
    log('switching to STANDBY');
    await call('POST', '/api/cmd/operate', {});
    await sleep(2500);
    st = await status();
    if (st.status.operate) throw new Error('amp stayed in OPERATE');

    // 2. Backup.
    const id = await settings({ action: 'identify', refresh: true });
    if (!id.ok) throw new Error('identify failed');
    log(`firmware ${id.firmware} (${id.model}, library ${id.build})`);
    const r0 = await settings({ action: 'readAll' });
    if (!r0.ok) throw new Error('first full read failed');
    for (const k of ['ok', 'build']) delete r0[k];
    backup = r0;
    fs.writeFileSync(path.join(outDir, `cat-test-backup-${stamp}.json`), JSON.stringify(backup, null, 2));
    for (const [side, c] of Object.entries(backup.cat.inputs)) log(`CAT input ${side}: ${JSON.stringify(c)}`);
    if (backup.cat.inputs['2'].interface !== 'NONE' && !process.env.CAT_TEST_ANY) throw new Error('INPUT 2 CAT is in use (not NONE): not changing it');

    // 3. Change INPUT 2's CAT.
    const target = JSON.parse(JSON.stringify(backup.cat));
    target.inputs['2'] = { interface: 'KENWOOD', model: 'ALL', baud: 9600 };
    log(`applyCat: INPUT 2 ${JSON.stringify(backup.cat.inputs['2'])} -> ${JSON.stringify(target.inputs['2'])}`);
    changed = true; // set before the write: a write that stops part way still gets the restore
    const a = await settings({ action: 'applyCat', cat: target });
    if (!a.ok) throw new Error('applyCat failed');
    const r1 = await settings({ action: 'readAll' });
    if (!r1.ok) throw new Error('full read after the CAT change failed');
    for (const k of ['ok', 'build']) delete r1[k];
    log(`read back: INPUT 1 ${JSON.stringify(r1.cat.inputs['1'])}, INPUT 2 ${JSON.stringify(r1.cat.inputs['2'])}`);
    if (!same(r1.cat.inputs['1'], backup.cat.inputs['1'])) throw new Error('INPUT 1 CAT changed!');
    if (!same(r1.cat.inputs['2'], target.inputs['2'])) throw new Error('INPUT 2 CAT does not read back as written');
    if (!same(r1.scopes, backup.scopes)) throw new Error('other settings changed');
    log('CAT change confirmed: only INPUT 2 differs');

    // 4. Restore.
    const rr = await settings({ action: 'restoreAll', backup });
    if (!rr.ok) throw new Error('restore failed');
    changed = false;
    const r2 = await settings({ action: 'readAll' });
    if (!r2.ok) throw new Error('read back after the restore failed');
    for (const k of ['ok', 'build']) delete r2[k];
    fs.writeFileSync(path.join(outDir, `cat-test-after-${stamp}.json`), JSON.stringify(r2, null, 2));
    if (same(r2, backup)) log('RESULT: the read back after the restore equals the backup (all banks, CAT)');
    else { failed = true; log('RESULT: the read back DIFFERS from the backup'); log(JSON.stringify(r2.cat)); }
  } catch (e) {
    failed = true;
    log(`STOPPED: ${e.message}`);
    if (changed && backup) {
      log('restoring the backup');
      const rr = await settings({ action: 'restoreAll', backup });
      log(rr.ok ? 'backup restored' : 'RESTORE FAILED: settings may differ from the backup');
    }
  }
  st = await status();
  if (st.online && !!st.status.operate !== wasOperate) {
    log(`back to ${wasOperate ? 'OPERATE' : 'STANDBY'}`);
    await call('POST', '/api/cmd/operate', {});
    await sleep(2500);
    st = await status();
  }
  log(`amp now ${st.status.operate ? 'OPERATE' : 'STANDBY'} (was ${wasOperate ? 'OPERATE' : 'STANDBY'})`);
  log(failed ? 'TEST FAILED' : 'TEST PASSED');
  process.exit(failed ? 1 : 0);
})();
