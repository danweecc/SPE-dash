// The built Ulanzi Studio plugin against a stand-in for Studio and one for the app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { WebSocketServer } from 'ws';
import { app, AMP } from './app.js';
import { sleep } from './streamdeck-host.js';

const DIR = fileURLToPath(new URL('../ulanzi/com.ulanzi.spedash.ulanziPlugin/', import.meta.url));
const ID = 'com.ulanzi.ulanzistudio.spedash';

/** Starts the plugin as Studio does, with all keys on a D100H (reported as "Dial"). */
async function studio(appPort) {
  const wss = new WebSocketServer({ port: 0, host: '127.0.0.1' });
  await once(wss, 'listening');
  const child = spawn(process.env.PLUGIN_NODE || process.execPath, ['bin/plugin.js', '127.0.0.1', String(wss.address().port), 'en', '3.4.4'],
    { cwd: DIR, env: { ...process.env, SPE_DASH_PORT: String(appPort) }, stdio: ['ignore', 'inherit', 'inherit'] });
  const [ws] = await once(wss, 'connection');
  const slots = { operate: { uuid: `${ID}.operate`, key: '0_0', actionid: 'a1' }, level: { uuid: `${ID}.level`, key: '1_0', actionid: 'a2' },
    antenna: { uuid: `${ID}.antenna`, key: '2_0', actionid: 'a3' }, input: { uuid: `${ID}.input`, key: '0_1', actionid: 'a4' } };
  const h = { ws, child, slots, shows: {}, draws: 0, alerts: [], toasts: [], echoes: [], hello: null };
  ws.on('message', (d) => {
    const m = JSON.parse(d);
    if (m.cmd === 'connected') h.hello = m;
    else if (m.code === 0) h.echoes.push(m.cmd);
    else if (m.cmd === 'state') {
      const [s] = m.param.statelist;
      const svg = Buffer.from(s.data.replace('data:image/svg+xml;base64,', ''), 'base64').toString();
      h.shows[s.actionid] = [...svg.matchAll(/<text[^>]*>([^<]*)</g)].map((x) => x[1]).join(' ');
      h.draws++;
      ws.send(JSON.stringify({ cmd: 'state', cmdType: 'NOTIFY', code: 0, param: null }));
    } else if (m.cmd === 'showAlert') h.alerts.push(m.actionid);
    else if (m.cmd === 'toast') h.toasts.push(m.msg);
  });
  h.say = (cmd, slot, more) => ws.send(JSON.stringify({ cmd, ...slot, controller: 'Keypad', device: 'Dial', param: {}, ...more }));
  h.press = (n) => ['keydown', 'run', 'keyup'].forEach((c) => h.say(c, slots[n]));
  h.until = async (n, text, ms = 5000) => {
    for (const t0 = Date.now(); h.shows[slots[n].actionid] !== text; await sleep(15)) {
      if (Date.now() - t0 > ms) throw new Error(`${n} shows "${h.shows[slots[n].actionid]}", not "${text}"`);
    }
  };
  h.close = () => { child.kill(); wss.clients.forEach((c) => c.terminate()); wss.close(); };
  for (const s of Object.values(slots)) {
    h.say('add', s);
    h.say('setactive', s, { active: true });
    h.say('setactive', s, { active: true });
  }
  return h;
}

test('Ulanzi keys follow the amp and press it', async (t) => {
  const a = await app({ ...AMP });
  const h = await studio(a.port);
  t.after(() => { h.close(); a.close(); });
  await h.until('operate', 'AMP STANDBY');
  await h.until('level', 'POWER LOW');
  assert.equal(h.hello.uuid, ID);
  assert.ok(h.echoes.includes('add'));

  // One press is one key, though Studio sends keydown, run and keyup; a double press too.
  h.press('operate');
  h.press('operate');
  await h.until('operate', 'AMP …');
  a.set({ operate: true });
  await h.until('operate', 'AMP OPERATE');
  assert.deepEqual(a.got.splice(0), [{ cmd: 'operate', want: true }]);
  h.press('level');
  h.press('level');
  await sleep(100);
  assert.deepEqual(a.got.splice(0), [{ cmd: 'power' }, { cmd: 'power' }]);
  a.set({ level: 'M', levelText: 'MID' });
  await h.until('level', 'POWER MID');

  // Refused by the app: the reason is said, since a D100H key can't show it.
  h.press('operate');
  await h.until('operate', 'AMP …');
  a.say({ type: 'error', error: 'OPERATE refused' });
  await h.until('operate', 'AMP OPERATE');
  assert.deepEqual(h.toasts.splice(0), ['SPE Dash: OPERATE refused']);
  assert.deepEqual(h.alerts.splice(0), ['a1']);
  a.got.length = 0;

  a.set({ online: false });
  await h.until('operate', 'AMP OFF');
  h.press('operate');
  await sleep(100);
  assert.deepEqual(h.toasts.splice(0), ["SPE Dash: the amp isn't on"]);
  assert.equal(a.got.length, 0);

  // A removed key is left alone.
  h.say('clear', {}, { param: [h.slots.level] });
  await sleep(50);
  a.set({ online: true, level: 'H', levelText: 'HIGH' });
  await h.until('operate', 'AMP OPERATE');
  assert.equal(h.shows.a2, 'POWER OFF');

  a.close();
  await h.until('operate', 'AMP NO APP');
  h.press('operate');
  await sleep(100);
  assert.deepEqual(h.toasts.splice(0), ["SPE Dash: the app isn't running"]);
});

test('antenna and input step, and say so when nothing changed', async (t) => {
  const a = await app({ ...AMP });
  const h = await studio(a.port);
  t.after(() => { h.close(); a.close(); });
  await h.until('antenna', 'ANT 1');
  await h.until('input', 'INPUT 1');
  h.press('antenna');
  h.press('input');
  await sleep(100);
  assert.deepEqual(a.got.splice(0), [{ cmd: 'antenna' }, { cmd: 'input' }]);
  a.set({ antenna: '2/3r' });
  await h.until('antenna', 'ANT 2/3r');
  for (const t0 = Date.now(); !h.toasts.length && Date.now() - t0 < 5000;) await sleep(50);
  assert.deepEqual(h.toasts.splice(0), ["SPE Dash: the input didn't change"]);
  assert.deepEqual(h.alerts.splice(0), ['a4']);

  // An app from before these keys: nothing is sent.
  a.say({ ...AMP, antenna: undefined, input: undefined });
  await h.until('antenna', 'ANT UPDATE');
  h.press('antenna');
  await sleep(100);
  assert.deepEqual(h.toasts.splice(0), ['SPE Dash: this key needs SPE Dash 0.5.24 or newer']);
  assert.equal(a.got.length, 0);
});

test('the Ulanzi plugin ends with Studio', async () => {
  const h = await studio(1);
  await h.until('operate', 'AMP NO APP');
  const gone = once(h.child, 'exit');
  h.ws.terminate();
  await gone;
  h.close();
});
