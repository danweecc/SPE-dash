#!/usr/bin/env node
// Full write-back test on a real amp, through a spe-server's /api/settings:
//   1. full read (both banks and CAT), saved as a backup file
//   2. change three settings: an empty antenna-grid slot on each bank (a band that isn't selected
//      now) and one RX setting on the active bank
//   3. full read: the three changes must show, nothing else
//   4. restore the backup (restoreAll), then a full read: must equal the backup
// Never changes CAT (the backup's CAT equals the amp's, so the restore leaves it alone). Puts the
// amp in STANDBY first if it was in OPERATE, and back at the end.
// Usage: node restore_test.js [http://localhost:8098] [output folder]
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');

const base = process.argv[2] || 'http://localhost:8098';
const outDir = process.argv[3] || '.';
const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
const logFile = path.join(outDir, `restore-test-${stamp}.log`);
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


function emptySlot(snap, scope, band) {
  const grid = Object.keys(snap.scopes[scope]).find((p) => p.startsWith('SET ANTENNA'));
  const g = snap.scopes[scope][grid];
  if (!g) return null;
  for (const [k, v] of Object.entries(g)) {
    const m = k.match(/^SET (1st|2nd|3rd) ANTENNA ON (\S+) BAND$/);
    if (!m || v !== 'NO' || m[2] === band) continue;
    const used = Object.entries(g).filter(([x]) => x.endsWith(` ON ${m[2]} BAND`)).map(([, y]) => y.replace(/\D/g, ''));
    const port = ['2', '3', '4', '1'].find((p) => !used.includes(p));
    if (port) return { page: grid, key: k, value: port };
  }
  return null;
}

// The engine names every bank's pages by bank A's titles; show the real bank in the log.
const named = (scope, page) => page.replace('BANK "A"', `BANK "${scope}"`).replace('INPUT 1', `INPUT ${scope}`);

function diffs(a, b) {
  const out = [];
  for (const s of new Set([...Object.keys(a.scopes), ...Object.keys(b.scopes)])) {
    const A = a.scopes[s] || {}, B = b.scopes[s] || {};
    for (const p of new Set([...Object.keys(A), ...Object.keys(B)])) {
      const x = A[p] || {}, y = B[p] || {};
      for (const k of new Set([...Object.keys(x), ...Object.keys(y)])) if (x[k] !== y[k]) out.push(`${s} / ${named(s, p)} / ${k}: ${x[k]} -> ${y[k]}`);
    }
  }
  if (!same(a.cat, b.cat)) out.push('CAT differs');
  if (a.active !== b.active) out.push(`active ${a.active} -> ${b.active}`);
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
  let failed = false, backup = null, changedAny = false;
  try {
    const id = await settings({ action: 'identify', refresh: true });
    if (!id.ok) throw new Error('identify failed');
    log(`firmware ${id.firmware} (${id.model}, library ${id.build})`);

    const r0 = await settings({ action: 'readAll', choices: true });
    if (!r0.ok) throw new Error('first full read failed');
    const choices = r0.choices || {};
    for (const k of ['ok', 'build', 'choices', 'catProfile']) delete r0[k];
    backup = r0;
    const backupFile = path.join(outDir, `restore-test-backup-${stamp}.json`);
    fs.writeFileSync(backupFile, JSON.stringify(backup, null, 2));
    log(`backup saved: ${backupFile}`);
    for (const [side, c] of Object.entries(backup.cat.inputs)) log(`CAT input ${side}: ${Object.values(c).join(', ')}`);

    // The three changes.
    const plan = {};
    const scopes = Object.keys(backup.scopes);
    for (const s of scopes) {
      const c = emptySlot(backup, s, band);
      if (c) (plan[s] = plan[s] || []).push(c);
    }
    const act = backup.active;
    const rxPage = Object.keys(backup.scopes[act]).find((p) => p.startsWith('RX-'));
    const rxVals = rxPage && backup.scopes[act][rxPage];
    if (rxVals) {
      const keys = Object.keys(rxVals);
      const k = keys[keys.length - 1]; // the last antenna (least likely in use)
      const opts = (choices[rxPage] || {})[k] || [];
      const v = opts.find((o) => o !== rxVals[k]);
      if (v) (plan[act] = plan[act] || []).push({ page: rxPage, key: k, value: v });
    }
    let applied = [];
    // The other bank first and the active one last, so the amp ends on its own bank again.
    for (const s of [...scopes.filter((x) => x !== act), act]) {
      let list = plan[s] || [];
      if (!list.length) continue;
      for (const c of list) log(`change (${s}): ${named(s, c.page)} / ${c.key}: ${backup.scopes[s][c.page][c.key]} -> ${c.value}`);
      changedAny = true; // set before the apply: a write that stops part way still gets the restore
      let r = await settings({ action: 'apply', scope: s, changes: list.map((c) => [c.page, c.key, c.value]) });
      if (!r.ok && r.kind === 'conflict' && list.length > 1) {
        log('refused before any key; trying the grid slot alone');
        list = list.filter((c) => c.page.startsWith('SET ANTENNA'));
        r = await settings({ action: 'apply', scope: s, changes: list.map((c) => [c.page, c.key, c.value]) });
      }
      if (!r.ok) throw new Error(`apply on ${s} failed`);
      applied.push(...list.map((c) => ({ ...c, scope: s })));
    }
    if (!applied.length) throw new Error('nothing to change');

    const r1 = await settings({ action: 'readAll' });
    if (!r1.ok) throw new Error('full read after the changes failed');
    for (const k of ['ok', 'build']) delete r1[k];
    fs.writeFileSync(path.join(outDir, `restore-test-changed-${stamp}.json`), JSON.stringify(r1, null, 2));
    const d1 = diffs(backup, r1);
    log(`read after the changes: ${d1.length} difference(s) from the backup`);
    d1.forEach((x) => log('  ' + x));
    if (d1.length !== applied.length) log(`  (expected ${applied.length})`);

    const rr = await settings({ action: 'restoreAll', backup });
    if (!rr.ok) throw new Error('restore failed');
    changedAny = false;
    const r2 = await settings({ action: 'readAll' });
    if (!r2.ok) throw new Error('read back after the restore failed');
    for (const k of ['ok', 'build']) delete r2[k];
    fs.writeFileSync(path.join(outDir, `restore-test-after-${stamp}.json`), JSON.stringify(r2, null, 2));
    const d2 = diffs(backup, r2);
    if (!d2.length && d1.length === applied.length) log('RESULT: the read back after the restore equals the backup (all banks, CAT)');
    else { failed = true; log(`RESULT: ${d2.length} difference(s) after the restore:`); d2.forEach((x) => log('  ' + x)); }
  } catch (e) {
    failed = true;
    log(`STOPPED: ${e.message}`);
    if (changedAny && backup) {
      log('restoring the backup');
      const rr = await settings({ action: 'restoreAll', backup });
      log(rr.ok ? 'backup restored' : 'RESTORE FAILED: settings may differ from the backup');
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
