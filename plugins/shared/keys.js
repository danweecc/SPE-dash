// What the keys do when pressed: shared by the Stream Deck and Ulanzi Studio plugins, which only
// show the pictures and pass the presses on. Antenna and Input are only in the Ulanzi plugin.
import { svg, operateFace, levelFace, numberFace } from './faces.js';

/** The app needs up to 2.5 s to find the amp ignoring OPERATE, then tries once more. */
const OPERATE_MS = 7000;

class AmpKey {
  /** @param out draw(svg) after every change, and alert(why) when a press did nothing. */
  constructor(link, out) {
    this.link = link;
    this.out = out;
  }

  face() { throw new Error('face() missing'); }
  press() { throw new Error('press() missing'); }
  /** Whether the last press has done its work. */
  settled() { return true; }

  draw() { this.out.draw(svg(this.face())); }
  /** Sends a key to the app; says why if it can't. */
  send(msg) {
    const s = this.link.state;
    if (s?.online && this.link.send(msg)) return true;
    this.out.alert(!s ? "the app isn't running" : !s.link ? "the app isn't connected to its server"
      : !s.portOpen ? "the amp's port isn't open" : "the amp isn't on");
    return false;
  }
  /** Follows a press until it has worked, failed or taken too long. */
  wait(ms, why = 'no reaction from the amp') {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.fail(why), ms);
  }
  get waiting() { return this.timer !== undefined; }
  done() {
    clearTimeout(this.timer);
    this.timer = undefined;
  }
  fail(why) {
    this.done();
    this.out.alert(why);
    this.draw();
  }
  update() {
    if (this.waiting && this.settled()) this.done();
    this.draw();
  }
}

export class Operate extends AmpKey {
  #want = false;

  face() { return operateFace(this.link.state, this.waiting); }
  settled() { return !this.link.state?.online || this.link.state.operate === this.#want; }
  press() {
    // The amp's key is a toggle: a second press before the first has worked would undo it.
    if (this.waiting) return;
    this.#want = !this.link.state?.operate;
    if (!this.send({ cmd: 'operate', want: this.#want })) return;
    this.wait(OPERATE_MS);
    this.draw();
  }
}

export class Level extends AmpKey {
  #from = '';

  face() { return levelFace(this.link.state); }
  settled() { return !this.link.state?.online || this.link.state.level !== this.#from; }
  press() {
    if (!this.send({ cmd: 'power' })) return;
    this.#from = this.link.state.level;
    this.wait(3000);
  }
}

/** Steps to the amp's next antenna or input. */
class Next extends AmpKey {
  #from = '';

  constructor(link, out, field, head) {
    super(link, out);
    this.field = field;
    this.head = head;
  }
  face() { return numberFace(this.link.state, this.field, this.head); }
  settled() { return !this.link.state?.online || this.link.state[this.field] !== this.#from; }
  press() {
    const s = this.link.state;
    if (s?.online && s[this.field] === undefined) return this.out.alert('this key needs SPE Dash 0.5.24 or newer');
    if (!this.send({ cmd: this.field })) return;
    this.#from = s[this.field];
    // Not a fault: the band may have only one antenna.
    this.wait(3000, `the ${this.field} didn't change`);
  }
}
export class Antenna extends Next {
  constructor(link, out) { super(link, out, 'antenna', 'ANT'); }
}
export class Input extends Next {
  constructor(link, out) { super(link, out, 'input', 'INPUT'); }
}

/** Keeps the keys in step with the app. */
export function follow(link, keys) {
  link.on('status', () => keys.forEach((k) => k.update()));
  link.on('refused', (why) => keys.filter((k) => k.waiting).forEach((k) => k.fail(why)));
}
