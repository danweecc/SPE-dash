// The Stream Deck plugin for SPE Dash: OPERATE/STANDBY, power level and power on/off, shown and
// pressed through the app running on the same computer.
import streamDeck, { SingletonAction } from '@elgato/streamdeck';
import { Link } from './link.js';
import { svg, operateFace, levelFace, onOffFace } from './faces.js';

const UUID = 'com.danweecc.spedash';
/** The app needs up to 2.5 s to find the amp ignoring OPERATE, then tries once more. */
const OPERATE_MS = 7000;
const HOLD_MS = 1000;
/** The amp answers 1-3 s after POWER ON; the app tries another way after 9 s. */
const POWER_MS = { on: 20000, off: 8000 };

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

class OnOff extends AmpKey {
  manifestId = `${UUID}.onoff`;
  #hold;
  #phase = null;

  face() { return onOffFace(link.state, this.#hold ? 'hold' : this.waiting ? this.#phase : null); }
  settled() { return !link.state?.link || link.state.online === (this.#phase === 'on'); }
  // Held for a second, so that a stray touch can't switch the amp.
  onKeyDown() {
    if (this.waiting || this.#hold) return;
    const s = link.state;
    if (!s?.link || !s.portOpen || (s.connecting && !s.online)) return this.alert();
    const on = !s.online;
    this.#hold = setTimeout(() => {
      this.#hold = undefined;
      // Changed while the key was held: not what the user meant any more.
      if (!link.state || on === link.state.online || !link.send({ cmd: on ? 'power_on' : 'switch_off' })) return this.fail();
      this.#phase = on ? 'on' : 'off';
      this.wait(POWER_MS[this.#phase]);
      this.draw();
    }, HOLD_MS);
    this.draw();
  }
  onKeyUp() { this.release(); }
  onWillDisappear(ev) {
    super.onWillDisappear(ev);
    this.release();
  }
  release() {
    clearTimeout(this.#hold);
    this.#hold = undefined;
    this.draw();
  }
}

const keys = [new Operate(), new Level(), new OnOff()];
for (const k of keys) streamDeck.actions.registerAction(k);
link.on('status', () => keys.forEach((k) => k.update()));
link.on('refused', (why) => {
  streamDeck.logger.warn(`refused: ${why}`);
  keys.filter((k) => k.waiting).forEach((k) => k.fail());
});
link.start();
streamDeck.connect();
