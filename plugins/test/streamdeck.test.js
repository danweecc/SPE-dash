// The built plugin against a stand-in for the Stream Deck software and one for the app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { WebSocketServer } from 'ws';
import { app, AMP } from './app.js';
import { host, sleep } from './streamdeck-host.js';

test('keys follow the amp and press it', async (t) => {
  const a = await app({ ...AMP });
  const h = await host(a.port);
  t.after(() => { h.close(); a.close(); });
  await h.until('operate', 'AMP STANDBY');
  await h.until('level', 'POWER LOW');

  // A double press is one key: the second would switch back.
  await h.press('operate');
  await h.press('operate');
  await h.until('operate', 'AMP …');
  a.set({ operate: true });
  await h.until('operate', 'AMP OPERATE');
  assert.deepEqual(a.got.splice(0), [{ cmd: 'operate', want: true }]);
  await h.press('operate');
  await h.until('operate', 'AMP …');
  a.say({ type: 'error', error: 'refused' });
  await h.until('operate', 'AMP OPERATE');
  assert.equal(h.alerts('operate'), 1);
  assert.equal(h.alerts('level'), 0);
  assert.deepEqual(a.got.splice(0), [{ cmd: 'operate', want: false }]);

  // Power level: every press counts.
  await h.press('level');
  await h.press('level');
  await sleep(100);
  assert.equal(a.got.splice(0).length, 2);
  a.set({ level: 'M', levelText: 'MID' });
  await h.until('level', 'POWER MID');
  a.set({ level: 'H', levelText: 'HIGH' });
  await h.until('level', 'POWER HIGH');
  a.set({ level: 'H', levelText: 'FULL', model: '10K' });
  await h.until('level', 'POWER FULL');

  // Amp off: nothing is sent.
  a.set({ online: false });
  await h.until('operate', 'AMP OFF');
  await h.press('operate');
  await h.press('level');
  await sleep(100);
  assert.equal(h.alerts('operate'), 2);
  assert.equal(h.alerts('level'), 1);
  assert.equal(a.got.length, 0);
  a.set({ link: false });
  await h.until('operate', 'AMP NO LINK');
  a.close();
  await h.until('level', 'POWER NO APP');
});

test('finds the app when it starts later', async (t) => {
  const first = await app({ ...AMP });
  const port = first.port;
  first.close();
  const h = await host(port);
  t.after(() => h.close());
  await h.until('operate', 'AMP NO APP');
  const wss = new WebSocketServer({ port, host: '127.0.0.1' });
  t.after(() => { wss.clients.forEach((c) => c.terminate()); wss.close(); });
  wss.on('connection', (ws) => ws.send(JSON.stringify(AMP)));
  await h.until('operate', 'AMP STANDBY');
});
