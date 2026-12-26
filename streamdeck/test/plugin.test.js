// The built plugin against a stand-in for the Stream Deck software and one for the app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { WebSocketServer } from 'ws';
import { host, sleep } from './host.js';

async function app(state) {
  const wss = new WebSocketServer({ port: 0, host: '127.0.0.1' });
  await once(wss, 'listening');
  const a = {
    port: wss.address().port, got: [], state,
    set(o) { Object.assign(state, o); a.say(state); },
    say(m) { wss.clients.forEach((c) => c.send(JSON.stringify(m))); },
    close() { wss.clients.forEach((c) => c.terminate()); wss.close(); },
  };
  wss.on('connection', (ws) => {
    ws.send(JSON.stringify(state));
    ws.on('message', (d) => a.got.push(JSON.parse(d)));
  });
  return a;
}
const AMP = { type: 'status', link: true, online: true, portOpen: true, connecting: false, tx: false, operate: false, level: 'L', levelText: 'LOW', model: '13K' };

test('keys follow the amp and press it', async (t) => {
  const a = await app({ ...AMP });
  const h = await host(a.port);
  t.after(() => { h.close(); a.close(); });
  await h.until('operate', 'AMP STANDBY');
  await h.until('level', 'POWER LOW');
  await h.until('onoff', 'AMP ON');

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

  // Off: only when held.
  await h.press('onoff', 300);
  await sleep(1000);
  assert.equal(a.got.length, 0);
  h.down('onoff');
  await h.until('onoff', 'SWITCH OFF HOLD');
  await h.until('onoff', 'AMP STOPPING');
  h.up('onoff');
  assert.deepEqual(a.got.splice(0), [{ cmd: 'switch_off' }]);
  a.set({ online: false });
  await h.until('onoff', 'AMP OFF');
  await h.until('operate', 'AMP OFF');
  await h.press('operate');
  await sleep(100);
  assert.equal(h.alerts('operate'), 2);
  assert.equal(a.got.length, 0);
  h.down('onoff');
  await h.until('onoff', 'POWER ON HOLD');
  await h.until('onoff', 'AMP STARTING');
  h.up('onoff');
  a.set({ connecting: true });
  await sleep(100);
  assert.equal(h.text('onoff'), 'AMP STARTING');
  a.set({ online: true, connecting: false });
  await h.until('onoff', 'AMP ON');
  assert.deepEqual(a.got.splice(0), [{ cmd: 'power_on' }]);

  // The amp goes off by itself while the key is held: a stale "off" must not become "on".
  h.down('onoff');
  await sleep(300);
  a.set({ online: false });
  await sleep(1000);
  h.up('onoff');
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
