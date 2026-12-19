#!/usr/bin/env node
// First real-amp test of the settings engine, through a spe-server's /api/settings:
//   1. full read (both banks and CAT), saved as a backup file
//   2. one change on a scratch page (an empty antenna-grid slot on a band that isn't selected now)
//   3. read back, then change it back
//   4. full read again: must equal the first one
// Never touches CAT. Puts the amp in STANDBY first if it was in OPERATE, and back at the end.
// Usage: node amp_test.js [http://localhost:8098] [output folder]
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');

const base = process.argv[2] || 'http://localhost:8098';
const outDir = process.argv[3] || '.';
const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
const logFile = path.join(outDir, `amp-test-${stamp}.log`);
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
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// An empty slot ("NO") on the active bank whose band isn't the one selected now, and a port that
// band doesn't use yet.
function candidates(snap, band) {
  const grid = Object.keys(snap.scopes[snap.active]).find((p) => p.startsWith('SET ANTENNA'));
  const g = snap.scopes[snap.active][grid];
  const out = [];
  for (const [k, v] of Object.entries(g)) {
    const m = k.match(/^SET (1st|2nd|3rd) ANTENNA ON (\S+) BAND$/);
    if (!m || v !== 'NO' || m[2] === band) continue;
    const used = Object.entries(g).filter(([x]) => x.endsWith(` ON ${m[2]} BAND`)).map(([, y]) => y.replace(/\D/g, ''));
    for (const port of ['1', '2', '3', '4']) if (!used.includes(port)) { out.push({ grid, key: k, port }); break; }
  }
  return out;
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  let st = await status();
  if (!st.online) { log('amp not online: stopping'); process.exit(2); }
  log(`amp: ${st.status.model}, ${st.status.operate ? 'OPERATE' : 'STANDBY'}, band ${st.status.band}, ${st.status.tx ? 'TX' : 'RX'}`);
  if (st.status.tx) { log('amp is transmitting: stopping'); process.exit(2); }
  const wasOperate = !!st.status.operate;
  if (wasOperate) {
    log('switching to STANDBY for the test');
    await call('POST', '/api/cmd/operate', {});
    await sleep(2000);
    st = await status();
    if (st.status.operate) { log('amp stayed in OPERATE: stopping'); process.exit(2); }
  }
  const band = st.status.band;
  let failed = false;
  let changed = null;
  try {
    const id = await settings({ action: 'identify', refresh: true });
    if (!id.ok) throw new Error('identify failed');
    log(`firmware ${id.firmware} (${id.model}, library ${id.build})`);

    const before = await settings({ action: 'readAll' });
    if (!before.ok) throw new Error('first full read failed');
    for (const k of ['ok', 'build']) delete before[k];
    const backupFile = path.join(outDir, `amp-settings-backup-${stamp}.json`);
    fs.writeFileSync(backupFile, JSON.stringify(before, null, 2));
    log(`backup saved: ${backupFile}`);
    for (const [side, c] of Object.entries(before.cat.inputs)) log(`CAT input ${side}: ${Object.values(c).join(', ')}`);

    const cands = candidates(before, band);
    if (!cands.length) throw new Error('no empty antenna slot to try');
    let ok = null;
    for (const c of cands.slice(0, 3)) {
      log(`change: ${c.key} NO -> ${c.port} (bank ${before.active})`);
      changed = c; // set before the apply: a write that stops part way still gets put back
      const r = await settings({ action: 'apply', scope: before.active, changes: [[c.grid, c.key, c.port]] });
      if (r.ok) { ok = c; break; }
      changed = null;
      if (r.kind !== 'conflict') throw new Error('apply failed');
      log('refused before any key was pressed; trying another slot');
    }
    if (!ok) throw new Error('every candidate was refused');

    const mid = await settings({ action: 'read' });
    const got = mid.ok && mid.pages[ok.grid] && mid.pages[ok.grid][ok.key];
    log(`read back: ${ok.key} = ${got}`);
    if (got !== ok.port) throw new Error(`expected ${ok.port}`);

    const back = await settings({ action: 'apply', scope: before.active, changes: [[ok.grid, ok.key, 'NO']] });
    if (!back.ok) throw new Error('change back failed');
    changed = null;

    const after = await settings({ action: 'readAll' });
    if (!after.ok) throw new Error('second full read failed');
    for (const k of ['ok', 'build']) delete after[k];
    fs.writeFileSync(path.join(outDir, `amp-settings-after-${stamp}.json`), JSON.stringify(after, null, 2));
    if (same(before, after)) log('RESULT: the final full read equals the first one (all banks, CAT)');
    else {
      failed = true;
      log('RESULT: DIFFERENT from the first read:');
      for (const s of Object.keys(before.scopes)) for (const p of Object.keys(before.scopes[s])) {
        const a = before.scopes[s][p] || {}, b = (after.scopes[s] || {})[p] || {};
        for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) if (a[k] !== b[k]) log(`  ${s} / ${p} / ${k}: ${a[k]} -> ${b[k]}`);
      }
      if (!same(before.cat, after.cat)) log('  CAT differs');
      if (before.active !== after.active) log(`  active bank ${before.active} -> ${after.active}`);
    }
  } catch (e) {
    failed = true;
    log(`STOPPED: ${e.message}`);
    if (changed) {
      log(`putting ${changed.key} back to NO`);
      await settings({ action: 'apply', scope: undefined, changes: [[changed.grid, changed.key, 'NO']] });
    }
  }
  if (wasOperate) {
    log('back to OPERATE');
    await call('POST', '/api/cmd/operate', {});
    await sleep(2500);
    st = await status();
    log(`amp now ${st.status.operate ? 'OPERATE' : 'STANDBY (did not switch back!)'}`);
  }
  log(failed ? 'TEST FAILED' : 'TEST PASSED');
  process.exit(failed ? 1 : 0);
})();
