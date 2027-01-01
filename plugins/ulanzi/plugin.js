// The Ulanzi Studio plugin for SPE Dash: the Stream Deck plugin's keys, antenna and input. Made for the
// D100H, whose keys have no display: there the pictures show only in Ulanzi Studio's window, so a
// press that did nothing also gives a message. Decks with displays (D200 family) show the pictures.
//
// Ulanzi's protocol (github.com/UlanziTechnology/UlanziDeckPlugin-SDK): JSON over a WebSocket that
// Studio listens on, started with the arguments "address port language". A key placed on a deck is
// known by uuid (which action), key (where) and actionid (which placement).
import WebSocket from 'ws';
import { Link } from '../shared/link.js';
import { Operate, Level, Antenna, Input, follow } from '../shared/keys.js';

const UUID = 'com.ulanzi.ulanzistudio.spedash';
const [address = '127.0.0.1', port = '3906'] = process.argv.slice(2);

const link = new Link();
const studio = new WebSocket(`ws://${address}:${port}`);
const send = (msg) => { if (studio.readyState === WebSocket.OPEN) studio.send(JSON.stringify(msg)); };

class StudioKey {
  #placed = new Map(); // where it is -> { slot, img: what it shows }

  constructor(name, Key) {
    this.uuid = `${UUID}.${name}`;
    this.key = new Key(link, { draw: (svg) => this.#draw(svg), alert: (why) => this.#alert(why) });
  }
  /** Studio put the key on a deck, or shows its page again: draw it even if nothing changed. */
  place({ uuid, key, actionid }) {
    this.#placed.set(`${key} ${actionid}`, { slot: { uuid, key, actionid } });
    this.key.draw();
  }
  remove({ key, actionid }) { this.#placed.delete(`${key} ${actionid}`); }

  #draw(svg) {
    const data = `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`;
    for (const p of this.#placed.values()) {
      if (p.img === data) continue;
      p.img = data;
      send({ cmd: 'state', ...p.slot, param: { statelist: [{ ...p.slot, type: 1, data, textData: '', showtext: false }] } });
    }
  }
  #alert(why) {
    for (const p of this.#placed.values()) send({ cmd: 'showAlert', ...p.slot });
    send({ cmd: 'toast', uuid: UUID, msg: `SPE Dash: ${why}` });
  }
}

const keys = [new StudioKey('operate', Operate), new StudioKey('level', Level),
  new StudioKey('antenna', Antenna), new StudioKey('input', Input)];
const find = (m) => keys.find((k) => k.uuid === m?.uuid);

studio.on('open', () => send({ code: 0, cmd: 'connected', uuid: UUID }));
studio.on('message', (d) => {
  let m;
  try { m = JSON.parse(d); } catch { return; }
  // Answers to our own messages carry a code; Studio's requests expect one back.
  if (!m || (m.code !== undefined && m.cmdType !== 'REQUEST')) return;
  send({ code: 0, ...m });
  if (m.cmd === 'add') find(m)?.place(m);
  else if (m.cmd === 'setactive' && String(m.active) === 'true') find(m)?.place(m);
  else if (m.cmd === 'clear' && Array.isArray(m.param)) m.param.forEach((p) => find(p)?.remove(p));
  else if (m.cmd === 'run') find(m)?.key.press(); // sent as the key goes down
});
studio.on('error', (e) => console.error(`Ulanzi Studio: ${e.message}`)); // "close" follows
// Studio starts the plugin again with itself. One left over from before would press every key twice.
studio.on('close', () => process.exit());

follow(link, keys.map((k) => k.key));
link.start();
