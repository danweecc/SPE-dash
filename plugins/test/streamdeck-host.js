// Stands in for the Stream Deck software: starts the built plugin as it does, presses keys and
// collects what the keys show.
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { WebSocketServer } from 'ws';

const DIR = fileURLToPath(new URL('../streamdeck/com.danweecc.spedash.sdPlugin/', import.meta.url));
const ID = 'com.danweecc.spedash';
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function host(appPort) {
  const wss = new WebSocketServer({ port: 0, host: '127.0.0.1' });
  await once(wss, 'listening');
  const info = {
    application: { font: 'Arial', language: 'en', platform: 'windows', platformVersion: '10.0', version: '7.1.0.0' },
    colors: {}, devicePixelRatio: 2, plugin: { uuid: ID, version: '0.1.0.0' },
    devices: [{ id: 'dev', name: 'Stream Deck', size: { columns: 5, rows: 3 }, type: 0 }],
  };
  const child = spawn(process.env.PLUGIN_NODE || process.execPath, ['bin/plugin.cjs', '-port', String(wss.address().port),
    '-pluginUUID', ID, '-registerEvent', 'registerPlugin', '-info', JSON.stringify(info)],
  { cwd: DIR, env: { ...process.env, SPE_DASH_PORT: String(appPort) }, stdio: ['ignore', 'inherit', 'inherit'] });
  const [ws] = await Promise.race([once(wss, 'connection'), once(child, 'exit').then(() => { wss.close(); throw new Error('the plugin stopped'); })]);
  const shows = {}, alerts = {};
  ws.on('message', (d) => {
    const m = JSON.parse(d);
    if (m.event === 'setImage') {
      const svg = decodeURIComponent(m.payload.image.split(',').slice(1).join(','));
      shows[m.context] = { svg, text: [...svg.matchAll(/<text[^>]*>([^<]*)</g)].map((x) => x[1]).join(' ') };
    } else if (m.event === 'showAlert') alerts[m.context] = (alerts[m.context] || 0) + 1;
  });
  const names = ['operate', 'level'];
  const ev = (event, name) => ws.send(JSON.stringify({
    event, action: `${ID}.${name}`, context: name, device: 'dev',
    payload: { settings: {}, resources: {}, coordinates: { column: names.indexOf(name), row: 0 }, controller: 'Keypad', isInMultiAction: false, state: 0 },
  }));
  await sleep(300);
  names.forEach((n) => ev('willAppear', n));
  return {
    shows,
    alerts: (n) => alerts[n] || 0,
    text: (n) => shows[n]?.text,
    down: (n) => ev('keyDown', n),
    up: (n) => ev('keyUp', n),
    async press(n, ms = 30) { ev('keyDown', n); await sleep(ms); ev('keyUp', n); },
    async until(n, text, ms = 5000) {
      const t0 = Date.now();
      while (shows[n]?.text !== text) {
        if (Date.now() - t0 > ms) throw new Error(`${n} shows "${shows[n]?.text}", not "${text}"`);
        await sleep(15);
      }
    },
    close() { child.kill(); wss.clients.forEach((c) => c.terminate()); wss.close(); },
  };
}
