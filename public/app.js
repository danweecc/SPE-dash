'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  // Model scales come from the server with each status (st.profile). This table is only for
  // a server too old to send them: watts at LOW/MID/MAX per model.
  const OLD_LEVELS = { '10K': [600, 600, 1000], '13K': [500, 900, 1300], '15K': [500, 1000, 1500], '15T': [500, 1000, 1500], '10T': [500, 1000, 1000], '20K': [500, 1000, 2000] };
  function profileOf(st) {
    if (st.profile) return st.profile;
    const [L, M, H] = OLD_LEVELS[st.model] || [500, 1000, 1500];
    const name = `SPE EXPERT ${st.model.replace('10K', '1K').replace('13K', '1.3K').replace('10T', '1K').replace(/^15[KT]$/, '1.5K').replace('20K', '2K')}-FA`;
    return { name, levelWatts: { L, M, H }, currentScale: { '15K': 60, '15T': 60, '20K': 80 }[st.model] || 50, voltageScale: 60, tempWarn: 60, tempHot: 75, tempScale: 90 };
  }
  let maxW = 1500;
  let ws, retry = 0, last = null, lastStatus = null;
  let peak = 0, peakAt = 0;
  const PEAK_HOLD_MS = 1500, PEAK_DECAY_W_PER_S = 800;

  function connect() {
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onopen = () => { retry = 0; linkSamples = []; };
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === 'status') { thermalLog.receive(m); render(m); }
      else if (m.type === 'cmd' && !m.ok) flash(m.error);
    };
    ws.onclose = () => {
      thermalLog.receive({});
      setConn(false, 'NO SERVER');
      setTimeout(connect, Math.min(5000, 500 * 2 ** retry++));
    };
  }

  // An FTDI D2XX (USB ID) port shows as its bare serial number.
  const portShown = (p) => String(p || '').replace(/^FTDI:/i, '');
  // As the port list names it: no "/dev/" (Linux) or "/dev/cu." (Mac) either.
  const portShort = (p) => portShown(p).replace(/^\/dev\/(cu\.(?=.))?/, '');
  function setConn(ok, text, title = '', cls = '') {
    const c = $('conn');
    c.className = 'pill ' + (cls || (ok ? 'ok' : 'off'));
    c.textContent = text;
    c.title = title;
    c.classList.toggle('click', !!(last && last.portReleased) && text === 'NOT CONNECTED');
  }

  // Link quality between the server and the amp: the share of requests the amp didn't answer,
  // from the server's cumulative counters over about a minute (shown on the pill's tooltip).
  let linkSamples = []; // [ms, frames, missed]
  function linkTrack(stats) {
    if (!stats || typeof stats.frames !== 'number') return;
    const now = Date.now(), prev = linkSamples[linkSamples.length - 1];
    if (prev && (stats.frames < prev[1] || stats.missed < prev[2])) linkSamples = []; // server restarted
    linkSamples.push([now, stats.frames, stats.missed]);
    // Keep the newest sample that is at least a minute old as the baseline.
    while (linkSamples.length > 2 && now - linkSamples[1][0] >= 60000) linkSamples.shift();
  }
  function linkText(m) {
    const a = linkSamples[0], b = linkSamples[linkSamples.length - 1], st = m.stats || {};
    const df = b ? b[1] - a[1] : 0, dm = b ? b[2] - a[2] : 0;
    let t = df + dm > 0
      ? `Amp link: ${Math.round((dm * 100) / (df + dm))}% of requests unanswered over the last ` +
        `${Math.round((b[0] - a[0]) / 1000)} s (${df} replies)\n` +
        '(Some loss is normal while KTerm shares the port: missed replies are retried.)'
      : 'Amp link: measuring…';
    if (typeof st.frames === 'number') {
      t += `\nSince the server started: ${st.frames} replies, ${st.missed} missed`;
      if (st.badFrames) t += `, ${st.badFrames} garbled`;
      if (st.noAck != null) t += `, ${st.noAck} keys without ACK`;
      if (st.writeFails) t += `, ${st.writeFails} writes failed`;
    }
    return t + (m.tuneLed == null ? '\nTUNE LED: not watched now' : '\nTUNE LED: watched');
  }

  function pct(v, lo, hi) { return Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100)); }
  function setBar(id, p) { $(id).style.width = p.toFixed(1) + '%'; }
  // An SWR reading as text; the server sends 99.99 for infinite.
  const swrText = (v) => (v >= 99 ? '∞' : v.toFixed(2));
  function cls(el, map) { for (const [k, on] of Object.entries(map)) el.classList.toggle(k, !!on); }

  function buildScale() {
    const steps = 5, s = $('s-power');
    s.innerHTML = '';
    for (let i = 0; i <= steps; i++) {
      const span = document.createElement('span');
      span.textContent = Math.round((maxW / steps) * i);
      s.appendChild(span);
    }
  }

  let lastKey = '', lastChange = '';
  // MENU > INFO: what we know about this amp. Firmware and series come from SYSTEM INFO, read
  // the first time amp settings are used (or with READ FIRMWARE).
  let infoKey = '';
  function renderInfo(m) {
    const st = m.status, p = st && st.profile, ai = m.ampInfo, x = m.stats || {};
    const lv = p && p.levelWatts ? ['L', 'M', 'H'].map((k) => `${k} ${p.levelWatts[k]} W`).join(' · ') : null;
    const u = m.tempUnit ? `°${m.tempUnit}` : '';
    const rows = [
      ['Model', (p && p.name) || (ai && ai.model)],
      ['Firmware', ai ? ai.firmware : 'not read yet'],
      ['Series', ai && ai.series],
      ['Amp IP address', ai && ai.ip],
      ['Power levels', lv],
      ['Antennas', p && p.antennas],
      ['Temperature', p ? `warning ${p.tempWarn}${u}, hot ${p.tempHot}${u}` : null],
      ['Now', st && m.online ? `input ${st.input} · bank ${st.bank} · ${st.band} · ant ${st.txAntenna}` : null],
      ['Serial port', m.serialPort ? `${portShown(m.serialPort)}${m.baud ? ` @ ${m.baud} baud` : ''}` : null],
      ['Protocol', m.protocol],
      ['Link', `${x.frames || 0} status replies · ${x.badFrames || 0} bad · ${x.missed || 0} missed`],
      ['Server', m.server ? `spe-server ${m.server.version} (built ${m.server.built})` : 'Node.js server'],
    ].filter(([, v]) => v !== null && v !== undefined && v !== '');
    const key = JSON.stringify(rows);
    if (key !== infoKey) {
      infoKey = key;
      const dl = $('ampInfo');
      dl.replaceChildren(...rows.flatMap(([k, v]) => {
        const dt = document.createElement('dt'); dt.textContent = k;
        const dd = document.createElement('dd'); dd.textContent = String(v);
        return [dt, dd];
      }));
    }
    $('readFw').textContent = ai ? 'READ FIRMWARE AGAIN' : 'READ FIRMWARE';
    $('readFw').disabled = m.powerState !== "lcd_only" && (!(m.online && st) || st.operate) || readingFw;
  }
  let readingFw = false;
  $('readFw').addEventListener('click', async () => {
    readingFw = true;
    $('infoNote').textContent = 'Reading the firmware version on the amp…';
    if (last) renderInfo(last);
    try {
      const r = await fetch('/api/settings', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'identify', refresh: !!(last && last.ampInfo) }) });
      const v = r.status === 404 ? { ok: false, error: 'this server is too old for this' } : await r.json();
      $('infoNote').textContent = v.ok ? v.note || '' : `Not read: ${v.error || 'failed'}`;
    } catch (e) {
      $('infoNote').textContent = `Not read: ${e}`;
    }
    readingFw = false;
    if (last) renderInfo(last);
  });

  // The drive limit pop-up: a tuning aid for amps with a FlexRadio CAT. After an arrow key the
  // amp shows the radio's drive limit (driveLimit, in %) for about 3 s; the pop-up opens then,
  // and stays to walk through SPE's procedure: set a low limit, transmit, check the output,
  // raise it. The app has the same one (client/src/drive.rs).
  const aid = { open: false, showing: false, key: '', value: null, peak: 0 };
  function driveAid(m, live, st) {
    const pop = $('driveAid');
    if (!live) {
      Object.assign(aid, { open: false, showing: false, key: '', value: null, peak: 0 });
      pop.classList.add('hidden');
      return;
    }
    const limit = m.driveLimit ?? null, name = st.levelText || st.level;
    const key = `${st.band} ${name}`;
    // The amp keeps a limit for each band and power level: a new one isn't known yet.
    if (key !== aid.key) Object.assign(aid, { key, value: null, peak: 0 });
    if (limit !== null && limit !== aid.value) Object.assign(aid, { value: limit, peak: 0 });
    if (limit !== null && !aid.showing && !aid.open) { aid.open = true; showMenu(false); }
    aid.showing = limit !== null;
    if (st.tx && aid.value !== null) aid.peak = Math.max(aid.peak, st.power);
    pop.classList.toggle('hidden', !aid.open);
    if (!aid.open) return;
    const lw = profileOf(st).levelWatts, full = lw[st.level] || lw.H, peakW = Math.round(aid.peak);
    pop.querySelectorAll('button[data-cmd]').forEach((b) => { b.disabled = !m.portOpen || !st.operate || st.tx; });
    $('daBand').textContent = `${st.band} · ${name}`;
    $('daVal').textContent = aid.value === null ? '—' : `${aid.value}%`;
    $('daFill').style.width = `${aid.value || 0}%`;
    const watts = st.tx ? st.power : aid.peak;
    $('daOutOf').textContent = `OUTPUT of ${full} W`;
    $('daOut').textContent = st.tx ? `${Math.round(st.power)} W` : peakW ? `peak ${peakW} W` : '—';
    $('daOutFill').style.width = `${pct(watts, 0, full)}%`;
    cls($('daOutFill'), { bad: watts > full });
    const [text, tone] = st.alarm === 'D' || st.warning === 'P' ? ['The amp reports too much drive: stop transmitting and lower the limit.', 'warn']
      : peakW > full ? [`${peakW} W is above the ${name} level (${full} W): lower the limit.`, 'warn']
      : st.tx ? ['Transmitting. Stop before changing the limit.', '']
      : !st.operate ? ['The limit can be set only in OPERATE.', 'warn']
      : aid.showing ? ["Start low, e.g. 10%. Then wait about 3 s for the amp's display to clear.", '']
      : aid.value === null ? ['Press ◀ or ▶ to show the limit for this band and level.', '']
      : peakW ? [`Peak ${peakW} W of ${full} W. Raise the limit in small steps if you want more.`, 'good']
      : ['Now transmit (CW or RTTY) and check the output.', ''];
    $('daHint').textContent = text;
    cls($('daHint'), { good: tone === 'good', warn: tone === 'warn' });
  }
  $('daClose').addEventListener('click', () => { aid.open = false; $('driveAid').classList.add('hidden'); });

  function render(m) {
    last = m;
    // The server also resends every few seconds (fresh counters): "last change" is when
    // anything but the counters changed.
    const key = JSON.stringify({ ...m, stats: 0, lastSeen: 0 });
    if (key !== lastKey) { lastKey = key; lastChange = new Date().toLocaleTimeString(); }
    // A closed port has no status: the last one still sets the model and scales (readings blank).
    const st = m.status || lastStatus;
    lastStatus = st;
    const shutting = ['shutting_down', 'waiting_off'].includes(m.powerState);
    const lcdOnly = m.powerState === "lcd_only";
    $('legacySettings').classList.toggle('hidden', !lcdOnly);
    const queued = shutting && m.powerOnQueued;
    const live = m.online && m.status;
    powerCue(m);
    linkTrack(m.stats);
    // NO RESPONSE: the amp's port or USB chip can't be found or opened (why: on the tooltip).
    // AMP OFF: the port is fine but the amp doesn't answer, almost always because it's switched
    // off (its USB chip runs from the cable); not shown as an error.
    // NOT CONNECTED: picked in the port list, so other programs can use the port.
    if (m.portReleased) {
      setConn(false, 'NOT CONNECTED', `${portShort(m.serialPort)} is free for other programs to use.\nClick to connect to ${portShort(m.serialPort)} again.`, 'warn');
    } else if (lcdOnly) {
      setConn(false, 'LCD ONLY', '2K-FA standby LCD replies confirmed. STATUS telemetry unavailable.', 'warn');
    } else if (m.powerState === 'unconfirmed') {
      setConn(false, 'UNCONFIRMED', 'No verified startup. Check the amplifier before retrying.', 'warn');
    } else if (shutting) {
      setConn(false, queued ? 'ON QUEUED' : m.powerState === 'waiting_off' ? 'WAITING FOR OFF' : 'SHUTTING DOWN',
        queued ? 'Power-on will wait for shutdown and a quiet interval.' : 'Press QUEUE ON to restart after shutdown.', 'busy');
    } else if (m.connecting) {
      // Opening the port, or waiting for the first answer on it (or after POWER ON).
      setConn(false, 'CONNECTING', 'Waiting for the amp to answer.', 'busy');
    } else if (!m.portOpen) {
      setConn(false, 'NO RESPONSE', (m.portError ? `${portShown(m.serialPort)}: ${m.portError.replace(/^Opening \S+: /, '')}` : `${portShown(m.serialPort)} is closed`)
        + (m.portHint ? `\n${m.portHint}` : ''));
    } else if (live) {
      setConn(true, 'ONLINE', linkText(m));
    } else {
      setConn(false, 'AMP OFF', `No reply from the amp: it's probably switched off. POWER ON turns it on.\n${linkText(m)}`, 'idle');
    }
    const sel = $('portSel');
    const listed = `${m.serialPort} ${m.portReleased}`; // what the list was last built for
    if (sel.dataset.listed !== listed) {
      sel.dataset.listed = listed;
      loadPorts();
    } else if (document.activeElement !== sel) sel.value = m.portReleased ? NONE : m.serialPort;
    const tuningFine = !!(m.fineTune && m.fineTune.running); // the server refuses keys meanwhile
    document.querySelectorAll('button[data-cmd]').forEach((b) => {
      // POWER ON is only useful while the amp is off; every other key needs it on.
      const on = b.dataset.cmd === 'power_on';
      if (on) b.textContent = queued ? 'CANCEL ON' : shutting ? 'QUEUE ON' : 'POWER ON';
      b.disabled = !m.portOpen || tuningFine || (lcdOnly ? b.dataset.cmd !== "switch_off" : shutting ? !on : on ? live : !live);
    });
    // Temperature unit: the amp's menu setting isn't in STATUS; the server guesses or is told.
    const tu = $('tempUnit');
    if (m.tempUnitSetting && document.activeElement !== tu) tu.value = m.tempUnitSetting;
    $('tempUnitNote').textContent = m.tempUnitSetting === 'auto' ? (m.tempUnit ? `(guessed °${m.tempUnit})` : '(no reading yet)') : '';
    $('u-temp').textContent = m.tempUnit ? `°${m.tempUnit}` : '°';
    $('foot').textContent = `${portShown(m.serialPort)} · updates pushed on change · ` +
      `last change ${lastChange} · ` +
      (m.server ? `server ${m.server.version}` : 'Node.js server');
    renderInfo(m);
    // AMP SETTINGS only with the amp on and in STANDBY: its menus don't open in OPERATE.
    const why = tuningFine ? 'fine-tuning is running' : lcdOnly ? '' : !live ? 'needs the amp switched on' : (m.protocol || '').startsWith('1K') ? 'not available for the 1K-FA'
      : st.tx || st.operate ? 'put the amp in STANDBY first' : '';
    $('settingsLink').classList.toggle('off', !!why);
    $('settingsLink').setAttribute('aria-disabled', String(!!why));
    $('settingsLink').tabIndex = why ? -1 : 0;
    $('settingsWhy').hidden = !why;
    $('settingsWhy').textContent = why ? `AMP SETTINGS: ${why}` : '';
    driveAid(m, live, st);
    $('foot').title = m.server ? `spe-server ${m.server.version}, built ${m.server.built}` : 'Old Node.js server (server.js)';

    // No units next to a dash: there is no reading.
    document.querySelectorAll('.mval .unit').forEach((u) => { u.hidden = !live; });
    // The mode and TX/RX chips only while the amp answers: hidden when it's off.
    $('opmode').hidden = $('txrx').hidden = !live;
    if (lcdOnly) $('model').textContent = 'SPE EXPERT 2K-FA';
    else if (!st) $('model').textContent = 'SPE EXPERT';
    if (!st) return;
    // Full scale follows the selected power level: the model's watts at LOW / MID / MAX.
    const prof = profileOf(st), lw = prof.levelWatts;
    const fs = Math.ceil((lw[st.level] || lw.H) / 100) * 100;
    if (fs !== maxW) { maxW = fs; buildScale(); }
    $('model').textContent = lcdOnly ? 'SPE EXPERT 2K-FA' : prof.name;
    // The 1K-FA's and 1K-FA Taurus's power key toggles HALF / FULL.
    const twoLevels = st.model === '10K' || st.model === '10T';
    const pb = document.querySelector('button[data-cmd="power"]');
    pb.lastChild.textContent = twoLevels ? ' HALF/FULL' : ' L/M/H';
    pb.title = twoLevels ? 'Power mode HALF / FULL' : 'Power level LOW / MID / HIGH';
    $('model').title = prof.known === false ? `Model ID ${st.model} is new to this dashboard: meter scales are a guess` : `Model ID ${st.model}`;

    tuneStatus(live, st, m);
    const op = $('opmode');
    const phase = live ? tunePhase() : '', tuning = !!phase;
    op.textContent = phase === 'armed' ? 'ARMED' : tuning ? 'TUNING' : st.operate ? 'OPERATE' : 'STANDBY';
    cls(op, { tuning, oper: live && !tuning && st.operate, stby: live && !tuning && !st.operate });
    const tx = $('txrx');
    tx.textContent = st.tx ? 'TX' : 'RX';
    cls(tx, { tx: live && st.tx });
    const ob = $('btn-oper');
    // Label the button with the action, worded so it can't be read as the current mode
    // (the mode chip in the header shows that).
    ob.textContent = st.operate ? 'GO STANDBY' : 'GO OPERATE';
    ob.title = st.operate ? 'Amp is in OPERATE: switch to STANDBY' : 'Amp is in STANDBY: switch to OPERATE';
    cls(ob, { isoper: st.operate });
    const tb = document.querySelector('button[data-cmd="tune"]');
    tb.textContent = phase === 'armed' ? 'CANCEL TUNE' // TUNE is a toggle; the chip shows ARMED
      : tuning ? (st.swrAtu > 0 ? `TUNING… SWR ${swrText(st.swrAtu)}` : `TUNING… ${Math.floor((performance.now() - tune.tuningAt) / 1000)} s`) : 'TUNE';
    cls(tb, { tuning });
    // The amp ignores TUNE in OPERATE: only offer it in STANDBY.
    // Nor with a signal present (it won't arm), unless cancelling or tuning.
    const txBusy = st.tx && !tuning;
    if (st.operate || txBusy) tb.disabled = true;
    tb.title = !live ? '' : st.operate ? 'TUNE works only in STANDBY: press GO STANDBY first'
      : txBusy ? 'Stop transmitting first: TUNE arms only with no signal present' : '';

    // power + peak hold
    const now = performance.now();
    if (st.power >= peak) { peak = st.power; peakAt = now; }
    $('v-power').textContent = Math.round(st.power);
    setBar('b-power', pct(st.power, 0, maxW));
    updatePeak();

    for (const k of ['swrAnt', 'swrAtu']) {
      const v = st[k];
      $('v-' + k).textContent = v > 0 ? swrText(v) : '—';
      setBar('b-' + k, v > 0 ? pct(v, 1, 3) : 0);
      cls($('b-' + k), { hi: v >= 1.5, bad: v >= 2.0 });
    }
    $('v-voltage').textContent = st.voltage.toFixed(1);
    setBar('b-voltage', pct(st.voltage, 0, prof.voltageScale));
    $('v-current').textContent = st.current.toFixed(1);
    setBar('b-current', pct(st.current, 0, prof.currentScale));
    const t = Math.max(st.tempUpper, st.tempLower, st.tempCombiner);
    $('v-temp').textContent = Math.round(t);
    setBar('b-temp', pct(t, 0, prof.tempScale || 90));
    cls($('b-temp'), { hi: t >= prof.tempWarn, bad: t >= prof.tempHot });

    $('i-band').textContent = st.band;
    $('i-input').textContent = st.input;
    $('i-ant').textContent = st.txAntenna + (st.rxAntenna && st.rxAntenna !== '0r' ? ` / RX ${st.rxAntenna}` : '');
    // Compact view hides the words the tile's label already says: "ATU ON" -> "ON",
    // "ATU BYPASS" -> "BYPASS", "TUNABLE ANT" -> "TUNABLE".
    const atuEl = $('i-atu'), atu = st.atuText || st.atu || '—';
    atuEl.textContent = '';
    for (const [i, word] of atu.split(' ').entries()) {
      const s = document.createElement('span');
      s.textContent = (i ? ' ' : '') + word;
      if (atu.includes(' ') && (word === 'ATU' || word === 'ANT')) s.className = 'long';
      atuEl.appendChild(s);
    }
    $('i-level').textContent = st.levelText;
    $('i-bank').textContent = st.bank === 'x' ? '—' : st.bank;
    // The amp is off (or silent): the last readings are stale, so show nothing at all. The last STATUS
    // still sets the model and the meter scales.
    if (!live) {
      for (const id of ['v-power', 'v-swrAnt', 'v-swrAtu', 'v-voltage', 'v-current', 'v-temp',
        'i-band', 'i-input', 'i-ant', 'i-atu', 'i-level', 'i-bank']) $(id).textContent = '\u00a0'; // keeps the line height
      for (const id of ['b-power', 'b-swrAnt', 'b-swrAtu', 'b-voltage', 'b-current', 'b-temp']) setBar(id, 0);
      cls($('b-temp'), { hi: false, bad: false });
      for (const k of ['swrAnt', 'swrAtu']) cls($('b-' + k), { hi: false, bad: false });
      peak = 0; updatePeak();
    }


    audioCues(live, st, m);
    alarmCue(m.alarmEvent);

    // Any banner goes away with a click anywhere on it; the amp's current alarm or warning stays
    // hidden until its text changes.
    const b = $('banner'), ev = keptAlarm(m.alarmEvent);
    const liveAlarm = live && st.alarmText ? 'ALARM: ' + st.alarmText : '';
    // (its SWR warning: from the user's level up, and not while the tuner searches)
    const liveWarn = live && st.warningText && (st.warning !== 'S' || (!tuneActive() && !(m.fineTune && m.fineTune.running) && ampSwrWarning(st))) ? 'WARNING: ' + st.warningText : '';
    if (bannerHidden && bannerHidden !== liveAlarm && bannerHidden !== liveWarn) bannerHidden = '';
    b.title = 'Click to dismiss';
    bannerKind = 'live';
    if (liveAlarm && liveAlarm !== bannerHidden) { b.className = 'banner alarm'; b.textContent = liveAlarm; }
    else if (ev) {
      // Kept until dismissed: the amp may have shown it for a moment only.
      bannerKind = 'kept';
      b.className = 'banner ' + (ev.kind === 'alarm' ? 'alarm-kept' : 'warn');
      b.textContent = alarmLine(ev) + '  ×';
      b.title = alarmDetails(ev) + '\n\nClick to dismiss';
    }
    else if (tuneResult) { bannerKind = 'tune'; b.className = 'banner ' + (tuneResult.ok ? 'ok' : 'warn'); b.textContent = tuneResult.text; }
    else if (liveWarn && liveWarn !== bannerHidden) { b.className = 'banner warn'; b.textContent = liveWarn; }
    else b.className = 'banner hidden';
  }

  // ---- latest alarm or trip, kept by the server (alarmEvent) until a newer one ----
  // Shown until dismissed on this page; a new alarm sounds the alarm tone once.
  let alarmSeen = Number(localStorage.getItem('spe.alarmSeen')) || 0;
  let alarmHeard = null, alarmToneAt = -1e9;
  const keptAlarm = (ev) => (ev && ev.at > alarmSeen ? ev : null);
  const clock = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  function alarmLine(ev) {
    // The screen message (e.g. CAT ERROR) is the headline of a trip; the whole screen is in the server log.
    const msg = ev.message || '';
    let t = ev.kind === 'alarm' ? `ALARM at ${clock(ev.at)}: ${ev.text}` : `LEFT OPERATE at ${clock(ev.at)}: ${msg || 'no alarm reported'}`;
    if (ev.warnings && ev.warnings.length) t += ` · ${ev.warnings.join(', ')}`;
    if (ev.kind === 'alarm' && msg) t += ` · screen: ${msg}`;
    return t;
  }
  function alarmDetails(ev) {
    // Short lines only: the whole screen read-out is in the server log.
    return [`${ev.kind === 'alarm' ? `Alarm: ${ev.text}` : 'Left OPERATE'} at ${new Date(ev.at).toLocaleString()}`,
      `Amp message: ${ev.message || 'none'}`,
      `Warnings: ${ev.warnings && ev.warnings.length ? ev.warnings.join(', ') : 'none'}`].join('\n');
  }
  function alarmCue(ev) {
    const at = ev ? ev.at : 0;
    if (alarmHeard === null) { alarmHeard = at; return; } // not for an event from before this page opened
    if (at !== alarmHeard) {
      alarmHeard = at;
      if (ev && ev.kind === 'alarm') { SpeSound.alarm(); alarmToneAt = performance.now(); }
    }
  }
  // A click anywhere on the banner dismisses whatever it shows.
  let bannerKind = '', bannerHidden = '';
  $('banner').addEventListener('click', () => {
    const ev = last && keptAlarm(last.alarmEvent);
    if (bannerKind === 'kept' && ev) {
      alarmSeen = ev.at;
      localStorage.setItem('spe.alarmSeen', String(ev.at));
    } else if (bannerKind === 'tune') {
      tuneResult = null;
    } else if (bannerKind === 'live') {
      bannerHidden = $('banner').textContent;
    } // 'flash': just show what's under it
    if (last) render(last); else $('banner').className = 'banner hidden';
  });

  // ---- audio cues (non-blocking: tones are scheduled on the audio thread) ----
  // Power on/off: the amp starting or stopping to answer while the serial port stays open.
  // Ignored: page load, port switches/reopen (first 5 s after the port opens), server restarts.
  let prevLive = null, portOpenedAt = 0;
  function powerCue(m) {
    const nowLive = !!(m.online && m.status);
    if (!m.portOpen) { prevLive = null; portOpenedAt = 0; return; }
    if (!portOpenedAt) portOpenedAt = performance.now();
    const settled = performance.now() - portOpenedAt > 5000;
    if (prevLive !== null && settled && nowLive !== prevLive) {
      if (nowLive) SpeSound.powerOn(); else SpeSound.powerOff();
    }
    prevLive = nowLive;
  }

  // ---- TUNE follow-up ---- (same rules as the native client, net.rs)
  // STATUS has no tune flag; the server adds tuneLed, the front-panel TUNE LED from the LCD frames:
  //   LED on + RX = armed (waiting for a carrier); LED on + TX = tuning (ATU SWR changes live);
  //   LED off + TX = finished while the carrier is still on: stop transmitting;
  //   LED off + RX before any TX = cancelled (TUNE is a toggle) or timed out.
  // tuneLed is null while the server isn't reading LCD frames; a server without the field gets
  // the older guess: ARMED from the key press, done when TX returns to RX.
  const TUNE_LONG_MS = 20000, LED_CONFIRM_MS = 2500, ARM_WAIT_MS = 30000;
  let tuneResult = null, tuneTimer = null, tuneResultId = 0, ledMode = false;
  let tune;
  const tuneActive = () => !!(tune.led || tune.pressed);
  const tunePhase = () => (!tuneActive() ? '' : tune.tuningAt ? 'tuning' : 'armed');
  const freshTune = (o = {}) => ({ pressed: 0, led: false, txSeen: false, rf: false, noPower: false, tuningAt: 0, swr: [0, 0], longWarned: false, cancelAt: 0, ...o });
  tune = freshTune();
  function tuneTimerOn(on) {
    if (on && !tuneTimer) tuneTimer = setInterval(tuneTick, 500); // also refreshes the button
    if (!on && tuneTimer) { clearInterval(tuneTimer); tuneTimer = null; }
  }
  function tuneKey() {
    // A press while the LED is on cancels (the LED going off reports it). Without LED: keep
    // following a tune that is running.
    if (tune.led) tune.cancelAt = performance.now();
    else if (!(tune.pressed && tune.txSeen)) tune = freshTune({ pressed: performance.now() });
    tuneTimerOn(true);
    if (last) render(last);
  }
  function tuneEvent(e) {
    if (!e) return;
    if (e.end) { tune = freshTune(); tuneTimerOn(false); }
    tuneResult = { text: e.text, ok: e.ok };
    const id = ++tuneResultId;
    if (!e.quiet) { if (e.ok) SpeSound.tuneDone(); else SpeSound.warn(); }
    setTimeout(() => { if (id === tuneResultId) { tuneResult = null; if (last) render(last); } }, 12000);
  }
  const ev = (text, ok, end = true) => ({ text, ok, end, quiet: false });
  const note = (text) => ({ text, ok: false, end: true, quiet: true });
  function tuneTrack(st) {
    if (!st.tx) return;
    tune.txSeen = true;
    if (st.warning === 'W') tune.noPower = true;
    if (st.power > 0) { tune.rf = true; tune.tuningAt ||= performance.now(); tune.swr = [st.swrAtu, st.swrAnt]; }
  }
  function tuneResultEv(txNow) {
    const [atu, ant] = tune.swr;
    if (!tune.rf || tune.noPower) return ev('TUNE FAILED: NO POWER FROM THE RADIO', false);
    const stop = txNow ? ' · STOP TRANSMITTING' : '';
    if (atu >= swrThreshold()) return ev(`TUNE ENDED · SWR ATU ${swrText(atu)} TOO HIGH${stop}`, false);
    return ev(`TUNE DONE${stop} · SWR ATU ${swrText(atu)} · ANT ${swrText(ant)}`, true);
  }
  function tuneStatus(live, st, m) {
    if (!live) {
      const was = tuneActive();
      tune = freshTune(); tuneTimerOn(false);
      if (was) tuneEvent(ev('TUNE STOPPED: AMP NOT RESPONDING', false));
      return;
    }
    ledMode = 'tuneLed' in m;
    if (!ledMode) {
      if (!tune.pressed) return;
      tuneTrack(st);
      if (st.tx || !tune.txSeen) return;
      return tuneEvent(tuneResultEv(false));
    }
    if (m.tuneLed === true) {
      if (!tune.led) tune = freshTune({ led: true }); // new tune: this window, another, or the front panel
      tuneTimerOn(true);
      tuneTrack(st);
    } else if (m.tuneLed === false && tune.led) {
      tuneTrack(st);
      tuneEvent(tune.txSeen ? tuneResultEv(st.tx)
        : performance.now() - tune.cancelAt < 2000 ? note('TUNE CANCELLED')
        // The amp drops the armed state ~3 s after arming without a carrier.
        : ev('TUNE TIMED OUT: NO CARRIER DETECTED', false));
    }
  }
  function tuneTick() {
    const now = performance.now();
    if (tune.pressed && !tune.led && !tune.txSeen) {
      if (ledMode && now - tune.pressed > LED_CONFIRM_MS) tuneEvent(note("TUNE DIDN'T ARM (IT ARMS ONLY WITH NO SIGNAL PRESENT)"));
      else if (!ledMode && now - tune.pressed > ARM_WAIT_MS) tuneEvent(note(`NO TRANSMISSION ${ARM_WAIT_MS / 1000} S AFTER TUNE`));
    }
    if (tune.tuningAt && tuneActive() && !tune.longWarned && now - tune.tuningAt > TUNE_LONG_MS) {
      tune.longWarned = true; // the tune isn't abandoned
      tuneEvent(ev(`STILL TUNING AFTER ${TUNE_LONG_MS / 1000} S · SWR ATU ${swrText(tune.swr[0])}`, false, false));
    }
    if (!tuneActive()) tuneTimerOn(false);
    if (last) render(last);
  }

  let prevBand = null, swrTimer = null, prevOperate = null, userOperateAt = -1e9, tunedAt = -1e9, userPressAt = -1e9;
  const swrThreshold = () => Number($('swrThr').value);
  const ANT_SWR_LIMIT = 5.0; // fixed antenna-SWR warning level
  const swrOver = (st) => st.swrAtu >= swrThreshold() || st.swrAnt >= ANT_SWR_LIMIT;
  // The newer amps give their own SWR warning in STANDBY from a fixed SWR of about 1.7, so it only
  // counts from the user's level up; the 1K-FA's means too much reverse power.
  const ampSwrWarning = (st) => st.warning === 'S' && (st.model === '10K' || swrOver(st));
  function audioCues(live, st, m) {
    // Band change click (not on page load or when the amp comes back online).
    if (!live) prevBand = null;
    else {
      // (not right after a press here: that press already clicked)
      if (prevBand !== null && st.bandCode !== prevBand && performance.now() - userPressAt > 2000) SpeSound.click();
      prevBand = st.bandCode;
    }
    // OPERATE -> STANDBY while the amp stays on, unless this page just pressed the key.
    if (!live) prevOperate = null;
    else {
      if (tuneActive()) userOperateAt = performance.now(); // the amp drops to STANDBY for a tune
      // (Not right after the alarm tone: the alarm already said why.)
      const now = performance.now();
      if (prevOperate === true && !st.operate && now - userOperateAt > 5000 && now - alarmToneAt > 3000) SpeSound.standby();
      prevOperate = !!st.operate;
    }
    // High SWR while transmitting: ATU SWR (what the amp sees) at the chosen threshold, or
    // antenna SWR at 5.0 (the tuner handles lower values); or the amp's own SWR warning/alarm.
    // A high SWR is normal in a tune: only the amp's alarm counts then (and until a second later,
    // as the SWR and the TUNE LED are read separately).
    if (tuneActive() || (m.fineTune && m.fineTune.running)) tunedAt = performance.now();
    const tuning = performance.now() - tunedAt < 1000;
    const swrHigh = live && ((!tuning && ((st.tx && swrOver(st)) || ampSwrWarning(st))) || st.alarm === 'S');
    if (swrHigh && !swrTimer) {
      SpeSound.warn();
      swrTimer = setInterval(() => SpeSound.warn(), 1000); // repeat while the condition lasts
    } else if (!swrHigh && swrTimer) {
      clearInterval(swrTimer);
      swrTimer = null;
    }
  }

  // Sound toggle (on by default). If the browser is still blocking audio, the first
  // click or key press anywhere on the page starts it.
  const sb = $('soundBtn');
  let readyAtPress = false; // audio state when the current click began
  const unlockFromGesture = () => { readyAtPress = SpeSound.state().ready; SpeSound.unlock(); };
  document.addEventListener('pointerdown', unlockFromGesture, true);
  document.addEventListener('keydown', unlockFromGesture, true);
  sb.addEventListener('click', () => {
    const { enabled } = SpeSound.state();
    // A click that merely unblocked audio keeps it on; otherwise the button toggles.
    if (enabled && !readyAtPress) return;
    SpeSound.setEnabled(!enabled);
  });
  SpeSound.onChange(({ enabled, ready }) => {
    sb.textContent = enabled ? 'SOUND ON' : 'SOUND OFF';
    cls(sb, { on: enabled && ready, locked: enabled && !ready });
    sb.title = enabled && !ready ? 'Browser is blocking audio: click anywhere on the page' : 'Audio alerts';
    $('audioHint').classList.toggle('hidden', !(enabled && !ready));
  });
  // Compact view: the whole page at half size (remembered per browser; applied in <head>
  // before first paint, so the page doesn't jump on load).
  const cb = $('compactBtn');
  const showCompact = () => {
    const on = document.documentElement.classList.contains('compact');
    cb.textContent = on ? 'FULL SIZE' : 'COMPACT';
  };
  cb.addEventListener('click', () => {
    const on = document.documentElement.classList.toggle('compact');
    localStorage.setItem('spe.compact', on ? '1' : '0');
    speSavePrefs();
    showCompact();
  });
  showCompact();

  // Theme button: AUTO (follow the system) -> DARK -> LIGHT -> AUTO. Remembered per browser.
  const tb = $('themeBtn');
  const themeLabel = { auto: 'AUTO', dark: 'DARK', light: 'LIGHT' };
  const showTheme = () => {
    const p = speTheme.get();
    tb.textContent = themeLabel[p] || 'AUTO';
    tb.title = p === 'auto' ? 'Theme follows the system (click: dark)' : p === 'dark' ? 'Dark theme (click: light)' : 'Light theme (click: follow the system)';
  };
  tb.addEventListener('click', () => {
    const next = { auto: 'dark', dark: 'light', light: 'auto' }[speTheme.get()] || 'auto';
    localStorage.setItem('spe.theme', next);
    speSavePrefs();
    speTheme.apply();
    showTheme();
  });
  showTheme();

  // MENU > VIEW: FLASHING or STEADY. Remembered per browser.
  const flashBtns = document.querySelectorAll('[data-flash]');
  const showFlash = () => {
    speFlash.apply();
    flashBtns.forEach((b) => {
      const on = b.dataset.flash === speFlash.get();
      b.classList.toggle('picked', on);
      b.setAttribute('aria-pressed', String(on));
    });
  };
  flashBtns.forEach((b) => b.addEventListener('click', () => {
    localStorage.setItem('spe.flash', b.dataset.flash);
    speSavePrefs();
    showFlash();
  }));
  showFlash();

  // Remember this window's size and position for app.bat (it opens the page with
  // ?win=<PC name>). There is no "window moved" event, so check every 2 s.
  const winKey = new URLSearchParams(location.search).get('win');
  if (winKey && /^[\w.-]{1,40}$/.test(winKey)) {
    let last = '';
    setInterval(() => {
      const b = { w: outerWidth, h: outerHeight, x: screenX, y: screenY };
      const s = JSON.stringify(b);
      // Skip a minimised window (Windows parks it at -32000). Not document.hidden: Chrome
      // also reports a window that is merely covered by another as hidden.
      if (s === last || b.x < -10000 || b.y < -10000 || b.w < 200 || b.h < 150) return;
      if (!last) { last = s; return; } // the launch size itself needn't be saved
      last = s;
      fetch(`/api/window/${winKey}`, { method: 'POST', body: s }).catch(() => {});
    }, 2000);
  }

  $('swrThr').value = localStorage.getItem('spe.swrThr') || '2.0';
  $('swrThr').addEventListener('change', (e) => { localStorage.setItem('spe.swrThr', e.target.value); speSavePrefs(); });
  $('testClick').addEventListener('click', () => SpeSound.test('click'));
  $('testWarn').addEventListener('click', () => SpeSound.test('warn'));
  $('testOn').addEventListener('click', () => SpeSound.test('powerOn'));
  $('testOff').addEventListener('click', () => SpeSound.test('powerOff'));
  $('testStby').addEventListener('click', () => SpeSound.test('standby'));
  $('testTuned').addEventListener('click', () => SpeSound.test('tuneDone'));
  $('testAlarm').addEventListener('click', () => SpeSound.test('alarm'));

  // MENU drop-down (same tabs as the desktop app's MENU). Pressing a key inside leaves it
  // open, so L/C can be stepped repeatedly; a click outside or Esc closes it.
  const menuBtn = $('menuBtn');
  const menuPop = $('menuPop');
  const placeMenu = () => {
    const r = menuBtn.getBoundingClientRect();
    const w = menuPop.offsetWidth;
    menuPop.style.top = `${r.bottom + 6}px`;
    menuPop.style.left = `${Math.max(12, Math.min(r.right - w, innerWidth - w - 12))}px`;
  };
  const showMenu = (open) => {
    menuPop.classList.toggle('hidden', !open);
    menuBtn.classList.toggle('open', open);
    menuBtn.setAttribute('aria-expanded', String(open));
    if (open) placeMenu();
  };
  const menuTab = (t) => {
    if (!menuPop.querySelector(`.tab[data-tab="${t}"]`)) t = 'keys';
    menuPop.querySelectorAll('[data-tab]').forEach((el) => el.classList.toggle('on', el.dataset.tab === t));
    localStorage.setItem('spe.menuTab', t);
  };
  menuTab(localStorage.getItem('spe.menuTab') || 'keys');
  menuBtn.addEventListener('click', () => showMenu(menuPop.classList.contains('hidden')));
  menuPop.querySelector('.tabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-tab]');
    if (b) menuTab(b.dataset.tab);
  });
  document.addEventListener('pointerdown', (e) => {
    if (!menuPop.classList.contains('hidden') && !menuPop.contains(e.target) && !menuBtn.contains(e.target)) showMenu(false);
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') showMenu(false); });
  for (const ev of ['resize', 'scroll']) addEventListener(ev, () => { if (!menuPop.classList.contains('hidden')) placeMenu(); }, { passive: true });
  $('compactBtn').addEventListener('click', () => { if (!menuPop.classList.contains('hidden')) placeMenu(); });

  // Peak marker decays smoothly only while it is above the live value.
  function updatePeak() {
    const cur = last && last.status ? last.status.power : 0;
    const now = performance.now();
    if (peak > cur && now - peakAt > PEAK_HOLD_MS) {
      peak = Math.max(cur, peak - PEAK_DECAY_W_PER_S / 60);
    }
    $('pk-power').style.left = `calc(${pct(peak, 0, maxW).toFixed(1)}% - 1px)`;
    $('v-peak').textContent = peak > 0 ? `pk ${Math.round(peak)}` : '';
    if (peak > cur) requestAnimationFrame(updatePeak);
  }

  function flash(msg) {
    SpeSound.warn(); // a refused command or failed request is heard as well as shown
    const b = $('banner');
    b.className = 'banner warn';
    b.textContent = msg;
    b.title = 'Click to dismiss';
    bannerKind = 'flash';
    setTimeout(() => last && render(last), 5000);
  }

  document.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-cmd]');
    if (!btn || btn.disabled) return;
    if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
    if (btn.dataset.cmd === 'operate' || btn.dataset.cmd === 'tune') userOperateAt = performance.now();
    if (btn.dataset.cmd === 'tune') tuneKey();
    if (ws && ws.readyState === 1) {
      SpeSound.click(); // hear the press
      userPressAt = performance.now();
      const cancel = btn.dataset.cmd === 'power_on' && last?.powerOnQueued;
      ws.send(JSON.stringify({ cmd: cancel ? 'cancel_power_on' : btn.dataset.cmd }));
    }
    btn.classList.add('busy');
    setTimeout(() => btn.classList.remove('busy'), 250);
  });

  // ---- serial port selector ----
  // The list's "Not connected" entry. A server without portReleased in its status can't do this.
  const NONE = '@none';
  async function loadPorts() {
    const sel = $('portSel');
    try {
      const r = await (await fetch('/api/ports', { cache: 'no-store' })).json();
      const released = last && last.portReleased; // undefined: not supported
      sel.innerHTML = '';
      const line = (text, value = '', disabled = true) => {
        const o = document.createElement('option');
        o.value = value;
        o.textContent = text;
        o.disabled = disabled;
        sel.appendChild(o);
      };
      // The configured port, when it isn't on the computer now, is shown but can't be picked.
      for (const p of r.ports) {
        const o = document.createElement('option');
        o.value = p.path;
        o.textContent = p.label && p.label !== p.path ? p.label : p.path;
        if (p.present === false) o.disabled = true;
        sel.appendChild(o);
      }
      if (!r.ports.some((p) => p.present !== false)) line('No serial ports or FTDI devices found');
      if (r.note) line(r.note); // why a USB ID may be missing
      if (released !== undefined) line('Not connected', NONE, false);
      sel.value = released ? NONE : r.current;
    } catch { /* server unreachable; keep old list */ }
  }
  $('portSel').addEventListener('focus', loadPorts); // refresh list when opened (USB plug/unplug)
  $('portSel').addEventListener('change', async (e) => {
    const path = e.target.value;
    if (path === NONE) {
      await releasePort(true);
      // The next status redraws the list; if it failed, put it back.
      e.target.blur();
      return loadPorts();
    }
    const r = await (await fetch('/api/port', { method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path }) })).json();
    if (!r.ok || r.warning) flash(r.error || r.warning);
    e.target.blur();
  });
  // Close the port and leave it closed, so another program can use it, or connect again.
  async function releasePort(on) {
    try {
      const r = await (await fetch(`/api/port/${on ? 'release' : 'connect'}`, { method: 'POST' })).json();
      if (!r.ok || r.warning) flash(r.error || r.warning);
    } catch { flash(`Port not ${on ? 'released' : 'connected'}: server not answering`); }
  }
  $('conn').addEventListener('click', () => { if (last && last.portReleased) releasePort(false); });

  $('tempUnit').addEventListener('change', async (e) => {
    try {
      const r = await (await fetch('/api/temp-unit', { method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ unit: e.target.value }) })).json();
      if (!r.ok) flash(r.error);
    } catch { flash('Temperature unit not saved: server not answering'); }
    e.target.blur();
  });

  buildScale();
  loadPorts();
  connect();
})();
