// The Stream Deck plugin for SPE Dash: OPERATE/STANDBY and power level, shown and pressed
// through the app running on the same computer.
import streamDeck, { SingletonAction } from '@elgato/streamdeck';
import { Link } from './link.js';
import { svg, operateFace, levelFace } from './faces.js';

const UUID = 'com.danweecc.spedash';
/** The app needs up to 2.5 s to find the amp ignoring OPERATE, then tries once more. */
const OPERATE_MS = 7000;

const link = new Link();

class AmpKey extends SingletonAction {
  #shown = new Map();

  face() { throw new Error('face() missing'); }
  /** Whether the last press has done its work. */
  settled() { return true; }

  onWillAppear(ev) {
    this.#shown.delete(ev.action.id);
    this.draw();
  }
  onWillDisappear(ev) { this.#shown.delete(ev.action.id); }

  draw() {
    const img = `data:image/svg+xml,${encodeURIComponent(svg(this.face()))}`;
    for (const a of this.actions) {
      if (this.#shown.get(a.id) === img) continue;
      this.#shown.set(a.id, img);
      a.setImage(img).catch(() => {});
    }
  }
  alert() {
    for (const a of this.actions) a.showAlert().catch(() => {});
  }
  /** Follows a press until it has worked, failed or taken too long. */
  wait(ms) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.fail(), ms);
  }
  get waiting() { return this.timer !== undefined; }
  done() {
    clearTimeout(this.timer);
    this.timer = undefined;
  }
  fail() {
    this.done();
    this.alert();
    this.draw();
  }
  update() {
    if (this.waiting && this.settled()) this.done();
    this.draw();
  }
}

class Operate extends AmpKey {
  manifestId = `${UUID}.operate`;
  #want = false;

  face() { return operateFace(link.state, this.waiting); }
  settled() { return !link.state?.online || link.state.operate === this.#want; }
  onKeyDown() {
    // The amp's key is a toggle: a second press before the first has worked would undo it.
    if (this.waiting) return;
    const s = link.state;
    this.#want = !s?.operate;
    if (!s?.online || !link.send({ cmd: 'operate', want: this.#want })) return this.alert();
    this.wait(OPERATE_MS);
    this.draw();
  }
}

class Level extends AmpKey {
  manifestId = `${UUID}.level`;
  #from = '';

  face() { return levelFace(link.state); }
  settled() { return !link.state?.online || link.state.level !== this.#from; }
  onKeyDown() {
    const s = link.state;
    if (!s?.online || !link.send({ cmd: 'power' })) return this.alert();
    this.#from = s.level;
    this.wait(3000);
  }
}

const keys = [new Operate(), new Level()];
for (const k of keys) streamDeck.actions.registerAction(k);
link.on('status', () => keys.forEach((k) => k.update()));
link.on('refused', (why) => {
  streamDeck.logger.warn(`refused: ${why}`);
  keys.filter((k) => k.waiting).forEach((k) => k.fail());
});
link.start();
streamDeck.connect();
