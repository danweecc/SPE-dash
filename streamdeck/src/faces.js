// What each key shows for the app's state: plain functions, so they can be tested on their own.
const GREY = '#7c8794', WHITE = '#ffffff', AMBER = '#ffb020';

/** One key: a small heading, a big word (shrunk to fit) and a coloured bar. */
export function svg({ head, word, color = WHITE, bar = '#2b333c', bg = '#10151a' }) {
  const size = Math.min(40, Math.floor(185 / word.length));
  return `<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144" viewBox="0 0 144 144">`
    + `<rect width="144" height="144" fill="${bg}"/>`
    + `<text x="72" y="40" font-family="Arial,Helvetica,sans-serif" font-size="20" font-weight="bold" fill="${GREY}" text-anchor="middle">${head}</text>`
    + `<text x="72" y="${76 + size * 0.36}" font-family="Arial,Helvetica,sans-serif" font-size="${size}" font-weight="bold" fill="${color}" text-anchor="middle">${word}</text>`
    + `<rect x="16" y="116" width="112" height="12" rx="6" fill="${bar}"/></svg>`;
}

/** Why there is nothing to show, or null when the amp is on. */
function away(s) {
  if (!s) return 'NO APP';
  if (!s.link) return 'NO LINK';
  if (!s.portOpen) return 'NO PORT';
  if (s.online) return null;
  return s.connecting ? 'WAIT' : 'OFF';
}

export function operateFace(s, busy) {
  const no = away(s);
  if (no) return { head: 'AMP', word: no, color: GREY };
  if (busy) return { head: 'AMP', word: '…', color: AMBER, bar: AMBER };
  return s.operate
    ? { head: 'AMP', word: 'OPERATE', bg: '#3a1210', bar: '#ff453a' }
    : { head: 'AMP', word: 'STANDBY', bar: '#30b158' };
}

const WORDS = { LOW: 'LOW', MID: 'MID', MEDIUM: 'MID', HIGH: 'HIGH', HALF: 'HALF', FULL: 'FULL' };
const LEVEL = { L: 'LOW', M: 'MID', H: 'HIGH' };
const BARS = { LOW: '#30b158', HALF: '#30b158', MID: AMBER, HIGH: '#ff453a', FULL: '#ff453a' };
export function levelFace(s) {
  const no = away(s);
  if (no) return { head: 'POWER', word: no, color: GREY };
  const word = WORDS[(s.levelText || '').toUpperCase()] || LEVEL[s.level] || '?';
  return { head: 'POWER', word, bar: BARS[word] };
}

/** `phase`: null, "hold" (being held), "on" or "off" (asked, not there yet). */
export function onOffFace(s, phase) {
  const no = away(s);
  if (no && no !== 'OFF' && phase !== 'on') return { head: 'AMP', word: no, color: GREY };
  if (phase === 'hold') return { head: s.online ? 'SWITCH OFF' : 'POWER ON', word: 'HOLD', color: AMBER, bar: AMBER };
  if (phase) return { head: 'AMP', word: phase === 'on' ? 'STARTING' : 'STOPPING', color: AMBER, bar: AMBER };
  return no ? { head: 'AMP', word: 'OFF', color: GREY } : { head: 'AMP', word: 'ON', bar: '#30b158' };
}
