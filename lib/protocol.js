'use strict';
// SPE Expert 1.3K-FA / 1.5K-FA / 2K-FA serial protocol.
// Reference: SPE "Application Programmer's Guide" Rev 1.1 (15.10.2015).
//
// Host -> amp : 55 55 55 CNT DATA... CHK      (CHK = sum(DATA) & 0xFF)
// Amp  -> host: AA AA AA CNT DATA... CHK...
//   ACK    : AA AA AA 01 <cmd> <cmd>
//   STATUS : AA AA AA 43 <67 ASCII CSV bytes> <chk lo> <chk hi> CR LF
//   RCU    : AA AA AA 6A <367 bytes>: one LCD screen per RCU_ON (0x80) request, 371 bytes in
//            all (measured 2026-12-03; the amp sends nothing more until the next RCU_ON).
//            Screen text is ASCII - 0x20. Byte 4 of the payload, bit 0x40 CLEAR = front-panel
//            TUNE LED on (armed or tuning; from vu2cpl/spe-remote, confirmed on this amp).

const CMD = {
  input: 0x01,
  band_down: 0x02,
  band_up: 0x03,
  antenna: 0x04,
  l_minus: 0x05,
  l_plus: 0x06,
  c_minus: 0x07,
  c_plus: 0x08,
  tune: 0x09,
  switch_off: 0x0a,
  power: 0x0b, // power level L/M/H
  display: 0x0c,
  operate: 0x0d, // toggles OPERATE / STANDBY
  cat: 0x0e,
  left: 0x0f,
  right: 0x10,
  set: 0x11,
  rcu_on: 0x80,
  rcu_off: 0x81,
  backlight_on: 0x82,
  backlight_off: 0x83,
  status: 0x90,
};

function packet(code) {
  return Buffer.from([0x55, 0x55, 0x55, 0x01, code, code]);
}

const BANDS = {
  '00': '160m', '01': '80m', '02': '60m', '03': '40m', '04': '30m', '05': '20m',
  '06': '17m', '07': '15m', '08': '12m', '09': '10m', '10': '6m', '11': '4m',
};

const WARNINGS = {
  M: 'ALARM AMPLIFIER', A: 'NO SELECTED ANTENNA', S: 'SWR ANTENNA', B: 'NO VALID BAND',
  P: 'POWER LIMIT EXCEEDED', O: 'OVERHEATING', Y: 'ATU NOT AVAILABLE', W: 'TUNING WITH NO POWER',
  K: 'ATU BYPASSED', R: 'POWER SWITCH HELD BY REMOTE', T: 'COMBINER OVERHEATING', C: 'COMBINER FAULT',
  N: '',
};

const ALARMS = {
  S: 'SWR EXCEEDING LIMITS', A: 'AMPLIFIER PROTECTION', D: 'INPUT OVERDRIVING',
  H: 'EXCESS OVERHEATING', C: 'COMBINER FAULT', N: '',
};

const ATU = { t: 'TUNABLE ANT', b: 'ATU BYPASS', a: 'ATU ON' };
const LEVEL = { L: 'LOW', M: 'MID', H: 'HIGH' };

const num = (s) => {
  const v = parseFloat(s);
  return Number.isFinite(v) ? v : 0;
};

// Per-model scales and limits, the same as spe-server's (server/src/protocol.rs): watts at
// LOW/MID/MAX from SPE's manuals; current scales are meter ranges, not amp limits.
const MODELS = {
  '10K': ['SPE EXPERT 1K-FA', 600, 600, 1000, 4, 50], // spe-server's ID for the 1K-FA (this server can't talk to one)
  '13K': ['SPE EXPERT 1.3K-FA', 500, 900, 1300, 4, 50],
  '15K': ['SPE EXPERT 1.5K-FA', 500, 1000, 1500, 4, 60],
  '15T': ['SPE EXPERT 1.5K-FA TAURUS', 500, 1000, 1500, 4, 60],
  '10T': ['SPE EXPERT 1K-FA TAURUS', 500, 1000, 1000, 4, 50], // HALF is sent as L, FULL as M
  '20K': ['SPE EXPERT 2K-FA', 500, 1000, 2000, 6, 80],
};
function profile(id) {
  const m = MODELS[id];
  const high = m ? m[3] : Math.min(3000, Math.max(500, (parseInt(id, 10) || 15) * 100));
  const [name, L, M, H, antennas, currentScale] = m ||
    [`SPE EXPERT ${id}`, 500, Math.max(500, Math.round(high * 0.5)), high, 6, Math.ceil(high / 25)];
  return { name, levelWatts: { L, M, H }, antennas, currentScale, voltageScale: 60, tempWarn: 60, tempHot: 75, known: !!m };
}

// An SWR field. The amp sends "inf" from 31.00 up; shown as infinite from 99 (as core/ does).
const swr = (s) => (/^\s*inf/i.test(s) ? 99.99 : num(s));

// Parse the 67-byte CSV payload (starts with a comma).
function parseStatus(text) {
  const all = text.split(',').map((s) => s.trim());
  // Normally all[0] is '' (leading comma) and the ID is all[1]; locate the ID
  // defensively in case a firmware shifts the layout by a field.
  const at = all.findIndex((s, i) => i < 4 && /^\d\d[A-Z]$/.test(s));
  if (at < 0) return null;
  const f = at === 0 ? ['', ...all] : all.slice(at - 1);
  if (f.length < 20) return null;
  const [, id, opby, rxtx, bank, input, band, txAnt, rxAnt, level, pout,
    swrAtu, swrAnt, vpa, ipa, tUpr, tLwr, tCmb, warn, alarm] = f;
  if (!/^\d\d[A-Z]$/.test(id) || !'SO'.includes(opby) || !'RT'.includes(rxtx)) return null;
  return {
    model: id, // 13K, 15K, 15T and 10T (Taurus), 20K
    profile: profile(id),
    operate: opby === 'O',
    tx: rxtx === 'T',
    bank, // A/B on 1.3K, x on 2K
    input: Number(input),
    bandCode: band,
    band: BANDS[band] || band,
    txAntenna: Number(txAnt[0]),
    atu: txAnt[1] || '',
    atuText: ATU[txAnt[1]] || '',
    rxAntenna: rxAnt, // "0r" = none
    level, // L/M/H
    levelText: (id === '10T' && { L: 'HALF', M: 'FULL' }[level]) || LEVEL[level] || level,
    power: num(pout), // W
    swrAtu: swr(swrAtu),
    swrAnt: swr(swrAnt),
    voltage: num(vpa),
    current: num(ipa),
    tempUpper: num(tUpr),
    tempLower: num(tLwr),
    tempCombiner: num(tCmb),
    warning: warn,
    warningText: WARNINGS[warn] ?? `WARNING ${warn}`,
    alarm,
    alarmText: ALARMS[alarm] ?? `ALARM ${alarm}`,
    raw: text,
  };
}

const LCD_FRAME_LEN = 371;

// Readable text on an LCD screen: printable runs (byte + 0x20) of 3+ characters, ' / '-joined.
function lcdText(p) {
  const runs = [];
  let cur = '';
  for (const b of p) {
    const c = String.fromCharCode(b + 0x20);
    if (b + 0x20 < 0x7f && /[A-Za-z0-9 .:%\-+/]/.test(c)) cur += c;
    else { if (cur.trim().length >= 3) runs.push(cur.trim()); cur = ''; }
  }
  if (cur.trim().length >= 3) runs.push(cur.trim());
  return runs.join(' / ');
}

// Streaming frame splitter. Calls onStatus(parsed) / onAck(code).
class FrameParser {
  constructor({ onStatus, onAck, onBadFrame, onLcd }) {
    this.buf = Buffer.alloc(0);
    this.onStatus = onStatus;
    this.onLcd = onLcd || (() => {});
    this.onAck = onAck || (() => {});
    this.onBadFrame = onBadFrame || (() => {});
  }

  push(chunk) {
    this.buf = this.buf.length ? Buffer.concat([this.buf, chunk]) : chunk;
    for (;;) {
      const i = this._findSync();
      if (i < 0) {
        // keep last 2 bytes in case a sync sequence is split across chunks
        this.buf = this.buf.subarray(Math.max(0, this.buf.length - 2));
        return;
      }
      if (i > 0) this.buf = this.buf.subarray(i);
      if (this.buf.length < 4) return;
      const cnt = this.buf[3];
      if (cnt === 0x43) {
        const need = 4 + 67 + 2;
        if (this.buf.length < need) return;
        const data = this.buf.subarray(4, 71);
        let sum = 0;
        for (const b of data) sum += b;
        const ok = this.buf[71] === (sum & 0xff) && this.buf[72] === ((sum >> 8) & 0xff);
        // Trailer: the guide's example shows "<chk>,CRLF"; consume ',', CR, LF if present.
        let end = need;
        for (let k = 0; k < 3 && end < this.buf.length && [0x2c, 0x0d, 0x0a].includes(this.buf[end]); k++) end++;
        if (ok) {
          const st = parseStatus(data.toString('latin1'));
          if (st) this.onStatus(st);
          else this.onBadFrame('unparseable status', data);
          this.buf = this.buf.subarray(end);
        } else {
          this.onBadFrame('checksum', this.buf.subarray(0, need));
          this.buf = this.buf.subarray(3); // resync
        }
      } else if (cnt === 0x01) {
        if (this.buf.length < 6) return;
        if (this.buf[4] === this.buf[5]) this.onAck(this.buf[4]);
        this.buf = this.buf.subarray(6);
      } else if (cnt === 0x6a) {
        if (this.buf.length < LCD_FRAME_LEN) return;
        const p = this.buf.subarray(4, LCD_FRAME_LEN);
        this.onLcd({ tuneLed: (p[4] & 0x40) === 0, text: lcdText(p) });
        this.buf = this.buf.subarray(LCD_FRAME_LEN);
      } else {
        // Unknown frame: skip the sync and resync on the next AA AA AA.
        this.buf = this.buf.subarray(3);
      }
    }
  }

  _findSync() {
    const b = this.buf;
    for (let i = 0; i + 2 < b.length; i++) {
      if (b[i] === 0xaa && b[i + 1] === 0xaa && b[i + 2] === 0xaa) {
        // skip runs longer than 3 (take the last 3 AAs)
        let j = i;
        while (j + 3 < b.length && b[j + 3] === 0xaa) j++;
        return j;
      }
    }
    return -1;
  }
}

module.exports = { CMD, packet, parseStatus, profile, FrameParser };
