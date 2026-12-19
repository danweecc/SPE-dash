'use strict';
// Synthesised audio cues (Web Audio API, no sound files).
// Browsers only allow audio after a user gesture, so the context is created/resumed
// from a click: the SOUND button, or any click on the page once sound was enabled earlier.
window.SpeSound = (() => {
  let ctx = null;
  let enabled = localStorage.getItem('spe.sound') !== '0'; // on unless switched off
  const listeners = new Set();
  const notify = () => listeners.forEach((f) => f(state()));

  function state() {
    return { enabled, ready: !!ctx && ctx.state === 'running' };
  }

  function unlock(force) {
    if (!enabled && !force) return;
    if (!ctx) {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      ctx.onstatechange = notify;
    }
    if (ctx.state !== 'running') ctx.resume().then(notify, notify);
    notify();
  }

  // Try to start audio right away. Browsers that allow autoplay for this site (frequent
  // use, or autoplay allowed in site settings) run it immediately; otherwise it stays
  // suspended until the first click/key press, which calls unlock().
  if (enabled) {
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      ctx.onstatechange = notify;
      if (ctx.state !== 'running') ctx.resume().then(notify, () => {});
    } catch { ctx = null; }
  }

  // One tone: frequency (Hz), start offset and duration (s), peak gain.
  function tone(freq, at, dur, gain = 0.15, type = 'square') {
    const t = ctx.currentTime + at;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(gain, t + 0.003);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    osc.connect(g).connect(ctx.destination);
    osc.start(t);
    osc.stop(t + dur + 0.02);
  }

  // `force` lets the test buttons play while alerts are switched off.
  const playable = (force) => (enabled || force) && ctx && ctx.state === 'running';

  return {
    state,
    onChange(f) { listeners.add(f); f(state()); },
    setEnabled(on) {
      enabled = on;
      localStorage.setItem('spe.sound', on ? '1' : '0');
      if (window.speSavePrefs) speSavePrefs();
      if (on) unlock(); else notify();
    },
    unlock,
    // Test buttons: also switch alerts on, so a test you can hear means cues will play.
    test(kind) {
      if (!enabled) { enabled = true; localStorage.setItem('spe.sound', '1'); if (window.speSavePrefs) speSavePrefs(); }
      unlock(true);
      const go = () => this[kind](true);
      if (ctx.state === 'running') go(); else ctx.resume().then(go, () => {});
    },
    // Short tick: band change.
    click(force) { if (playable(force)) tone(1800, 0, 0.035, 0.12); },
    // Amplifier came on: rising three-note chime (sine, softer than the warning).
    powerOn(force) {
      if (!playable(force)) return;
      [523, 659, 784].forEach((f, i) => tone(f, i * 0.11, 0.22, 0.2, 'sine'));
    },
    // Amplifier went off / stopped answering: falling three-note chime.
    powerOff(force) {
      if (!playable(force)) return;
      [784, 659, 523].forEach((f, i) => tone(f, i * 0.11, 0.22, 0.2, 'sine'));
    },
    // Two bright rising notes: tune finished.
    tuneDone(force) {
      if (!playable(force)) return;
      tone(784, 0, 0.16, 0.2, 'sine');
      tone(1175, 0.13, 0.3, 0.2, 'sine');
    },
    // Three quick beeps: the amp dropped out of OPERATE.
    standby(force) {
      if (!playable(force)) return;
      [0, 0.15, 0.3].forEach((at) => tone(660, at, 0.09, 0.18));
    },
    // Fast high-low siren, four times: the amp reported an alarm.
    alarm(force) {
      if (!playable(force)) return;
      for (let i = 0; i < 4; i++) {
        tone(1568, i * 0.24, 0.1, 0.2);
        tone(1047, i * 0.24 + 0.12, 0.1, 0.2);
      }
    },
    // Two-tone pair: high SWR (repeated by the caller while the condition lasts).
    warn(force) {
      if (!playable(force)) return;
      tone(1320, 0, 0.12, 0.18);
      tone(990, 0.16, 0.12, 0.18);
    },
  };
})();
