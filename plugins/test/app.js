// Stands in for the SPE Dash app (client/src/door.rs).
import { once } from 'node:events';
import { WebSocketServer } from 'ws';

export async function app(state) {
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
export const AMP = { type: 'status', link: true, online: true, portOpen: true, connecting: false, tx: false, operate: false, level: 'L', levelText: 'LOW', antenna: '1', input: '1', model: '13K' };
