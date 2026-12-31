// The Stream Deck plugin for SPE Dash: OPERATE/STANDBY and power level, shown and pressed
// through the app running on the same computer.
import streamDeck, { SingletonAction } from '@elgato/streamdeck';
import { Link } from '../shared/link.js';
import { Operate, Level, follow } from '../shared/keys.js';

const UUID = 'com.danweecc.spedash';
const link = new Link();

class DeckKey extends SingletonAction {
  #shown = new Map();

  constructor(name, Key) {
    super();
    this.manifestId = `${UUID}.${name}`;
    this.key = new Key(link, { draw: (svg) => this.#draw(svg), alert: () => this.#alert() });
  }
  onWillAppear(ev) {
    this.#shown.delete(ev.action.id);
    this.key.draw();
  }
  onWillDisappear(ev) { this.#shown.delete(ev.action.id); }
  onKeyDown() { this.key.press(); }

  #draw(svg) {
    const img = `data:image/svg+xml,${encodeURIComponent(svg)}`;
    for (const a of this.actions) {
      if (this.#shown.get(a.id) === img) continue;
      this.#shown.set(a.id, img);
      a.setImage(img).catch(() => {});
    }
  }
  #alert() {
    for (const a of this.actions) a.showAlert().catch(() => {});
  }
}

const keys = [new DeckKey('operate', Operate), new DeckKey('level', Level)];
for (const k of keys) streamDeck.actions.registerAction(k);
link.on('refused', (why) => streamDeck.logger.warn(`refused: ${why}`));
follow(link, keys.map((k) => k.key));
link.start();
streamDeck.connect();
