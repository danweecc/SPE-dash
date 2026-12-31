// The connection to the SPE Dash app on this computer (client/src/door.rs), kept up for as long
// as the plugin runs. The app passes keys on over its own connection to the amp.
import { EventEmitter } from 'node:events';
import WebSocket from 'ws';

const URL = `ws://127.0.0.1:${process.env.SPE_DASH_PORT || 18080}/`;
const RETRY_MS = 2000;

/** Events: "status" (after every change of `state`), "error" text as "refused". */
export class Link extends EventEmitter {
  /** The app's last status message, or null while the app isn't running. */
  state = null;
  #ws = null;

  start() {
    const ws = new WebSocket(URL, { handshakeTimeout: 3000 });
    this.#ws = ws;
    ws.on('message', (d) => {
      let m;
      try { m = JSON.parse(d); } catch { return; }
      if (m.type === 'status') {
        this.state = m;
        this.emit('status');
      } else if (m.type === 'error') this.emit('refused', m.error);
    });
    ws.on('error', () => {}); // "close" follows
    ws.on('close', () => {
      if (this.state) {
        this.state = null;
        this.emit('status');
      }
      setTimeout(() => this.start(), RETRY_MS);
    });
  }

  /** False when there is no app to send it to. */
  send(msg) {
    if (!this.state || this.#ws?.readyState !== WebSocket.OPEN) return false;
    this.#ws.send(JSON.stringify(msg));
    return true;
  }
}
