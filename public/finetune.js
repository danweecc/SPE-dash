'use strict';
// Fine-tune page: starts the search on the server (POST /api/finetune) and shows its state, which
// comes with every status message as "fineTune" (core/src/amp/finetune.rs).
(() => {
  const $ = (id) => document.getElementById(id);
  let last = null;
  let lastPhase = '';
  let siren = null;
  const swr = (v) => (v == null ? '—' : v >= 99 ? '∞' : v.toFixed(2));

  async function post(url, body) {
    try {
      const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
      return r.status === 404 ? { ok: false, error: 'not available on this server' } : await r.json();
    } catch {
      return { ok: false, error: 'server not answering' };
    }
  }
  // Names this page to the server. It says it's still there with every status that comes (not from
  // a timer: browsers slow those down in a hidden tab); a run whose page is gone stops unsaved.
  const me = `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  let watched = 0;
  const mine = (f) => !!f && f.running && f.window === me;
  function watch(f) {
    if (!mine(f) || performance.now() - watched < 1000) return;
    watched = performance.now();
    post('/api/finetune', { action: 'watch', window: me });
  }
  addEventListener('beforeunload', (e) => { if (last && mine(last.fineTune)) e.preventDefault(); });

  async function act(req) {
    SpeSound.click();
    const v = await post('/api/finetune', { ...req, window: me });
    $('note').textContent = v.ok ? '' : v.error;
    if (!v.ok) SpeSound.warn();
  }

  // Why START is off, or ''.
  function blocked(m) {
    const st = m.status;
    if (!m.online || !st) return 'The amp is not connected';
    if (st.model !== '13K') return 'Only for the 1.3K-FA for now';
    if (st.atu === 't') return 'Tunable antenna: the amp keeps its ATU off';
    if (st.atu !== 'a') return 'The ATU is off (bypassed) on this antenna. Turn it on in AMP SETTINGS';
    if (st.operate) return 'Put the amp in STANDBY first';
    if (st.tx) return 'Stop transmitting first';
    return '';
  }

  const st0 = (m) => (m.online && m.status ? m.status.atu : 'a');

  function message(f) {
    if (f.stopTx) return ['halt', 'STOP TRANSMITTING', ''];
    const err = f.error ? f.error[0].toUpperCase() + f.error.slice(1) : '';
    switch (f.phase) {
      case 'checking': return ['', 'Opening MANUAL TUNE…', 'Don’t transmit yet'];
      case 'waiting': if (f.putback) return ['go', 'TRANSMIT NOW', 'The amp only saves while you transmit (10 to 20 W)'];
        return ['go', 'TRANSMIT NOW', '10 to 20 W, steady carrier'];
      case 'searching': return ['go', 'Searching…', 'Keep transmitting'];
      case 'saving': return ['go', 'Checking and saving…', 'Keep transmitting'];
      case 'leaving': return ['', 'Checking the stored match…', ''];
      case 'saved': return f.putback ? ['go', 'REVERTED', 'The old match is stored again']
        : ['go', `SAVED: SWR ${swr(f.storedSwr)} → ${swr(f.best.swr)}`, f.complete === false ? 'Time ran out. CONTINUE looks further' : 'Read back from the amp'];
      case 'nobetter': return ['', 'Nothing better found', `The stored match is unchanged${f.complete === false ? '. CONTINUE looks further' : ''}`];
      case 'check': return ['bad', 'CHECK THE AMP', err];
      case 'failed': return ['bad', 'Stopped, nothing saved', err];
      default: return ['', 'Ready', ''];
    }
  }

  function cells(row, v, s) {
    const c = $(row).cells;
    c[1].textContent = v ? v.l.toFixed(2) : '—';
    c[2].textContent = v ? `${v.c.toFixed(1)} ${v.side}` : '—';
    c[3].textContent = swr(s);
  }
  function table(el, head, rows) {
    el.replaceChildren();
    el.dataset.rows = rows.length;
    $(`${el.id}Tab`).textContent = `${el.id === 'hist' ? 'REVERT' : 'TRIED'} (${rows.length})`;
    show();
    if (!rows.length) return;
    const tr = (list, tag) => {
      const r = el.insertRow();
      for (const x of list) {
        const c = document.createElement(tag);
        c.append(x);
        r.append(c);
      }
    };
    tr(head, 'th');
    rows.forEach((r) => tr(r, 'td'));
  }

  let tab = 'tried';
  function show(t) {
    if (t) tab = t;
    for (const x of ['tried', 'hist']) {
      $(x).hidden = x !== tab;
      $(`${x}Tab`).setAttribute('aria-pressed', x === tab);
    }
    const none = !+$(tab).dataset.rows;
    $('none').hidden = !none;
    $('how').hidden = none || tab !== 'hist';
    $('none').textContent = tab === 'tried' ? 'Settings tried show here' : 'No saves to revert yet';
  }

  let shown = 0;
  function render(m) {
    last = m;
    const f = m.fineTune || {};
    watch(f);
    const why = blocked(m);
    let [cls, big, small] = message(f);
    if (why && !f.running && st0(m) !== 'a') { cls = 'bad'; big = 'ATU OFF'; small = why; }
    else if (!f.phase) small = why || 'Saves the match only if it is better. STOP saves nothing';
    $('say').className = `say ${cls}`;
    $('say').textContent = big;
    if (small) {
      const s = document.createElement('small');
      s.textContent = small;
      $('say').append(s);
    }
    $('start').hidden = !!f.running;
    $('start').disabled = !!why;
    $('start').title = why;
    $('more').hidden = !!f.running || f.complete !== false;
    $('more').disabled = !!why;
    $('stop').hidden = !f.running || f.phase === 'leaving';
    const air = f.air;
    if (air == null || !f.running) $('air').value = 0;
    else { $('air').max = f.airMax; $('air').value = air; $('air').title = `${air} of ${f.airMax} s on the air`; }
    $('where').textContent = f.khz ? `${(f.khz / 1000).toFixed(3)} MHz, sub-band ${f.row}` : '';
    cells('stored', f.stored, f.storedSwr);
    cells('best', f.best, f.best && f.best.swr);
    $('stored').cells[0].textContent = f.phase === 'saved' ? 'BEFORE' : 'STORED';
    $('best').cells[0].textContent = f.phase === 'saved' ? 'STORED NOW' : 'BEST';
    cells('off', null, f.antSwr);
    const st = m.status;
    $('live').textContent = m.online && st && st.tx ? `Now: SWR ATU ${swr(st.swrAtu || null)}, ANT ${swr(st.swrAnt || null)}, ${st.power} W on the amp's meter` : 'Receiving';
    table($('tried'), ['L (µH)', 'C (pF)', 'SWR ATU'], (f.steps || []).map((s) => [s.l.toFixed(2), s.c.toFixed(1), s.weak ? `${swr(s.swr)} (low power)` : swr(s.swr)]));

    // Keep the newest in view, unless the user is looking elsewhere in the list.
    if ((f.steps || []).length !== shown && tab === 'tried') $('list').scrollTop = 1e6;
    shown = (f.steps || []).length;

    const phase = `${f.phase}${f.stopTx ? ' stop' : ''}`;
    if (phase !== lastPhase) {
      const first = !lastPhase;
      if (f.phase === 'checking') show('tried');
      lastPhase = phase;
      if (['saved', 'waiting'].includes(f.phase) && !f.stopTx && !first) SpeSound.tuneDone();
      if (['failed', 'check'].includes(f.phase) && !first) SpeSound.warn();
      if (!f.running) history();
    }
    if (f.stopTx && !siren) {
      SpeSound.alarm();
      siren = setInterval(() => SpeSound.alarm(), 1200);
    } else if (!f.stopTx && siren) {
      clearInterval(siren);
      siren = null;
    }
    demo(m);
  }

  async function history() {
    const v = await post('/api/finetune', { action: 'history' });
    if (!v.ok) return;
    const txt = (x, s) => `${x.l.toFixed(2)} / ${x.c.toFixed(1)}${s ? ` (${s.toFixed(2)})` : ''}`;
    table($('hist'), ['When', 'MHz', 'Old L / C', 'New L / C', ''], v.history.slice(0, 10).map((h) => {
      const b = document.createElement('button');
      b.textContent = 'REVERT';
      b.title = `Save the old match again (${h.place})`;
      b.disabled = !!(last && last.fineTune && last.fineTune.running);
      b.onclick = () => {
        if (confirm(`Save the old match ${txt(h.old)} again on ${(h.khz / 1000).toFixed(3)} MHz?\nYou will be asked to transmit 10 to 20 W: the amp only saves while you do.`)) act({ action: 'putback', at: h.at });
      };
      return [new Date(h.at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' }), (h.khz / 1000).toFixed(3), txt(h.old, h.oldSwr), txt(h.new, h.newSwr) + (h.saved ? '' : ' not saved'), b];
    }));
  }

  // The simulated radio (spe-server --demo).
  let sim = null;
  async function demo(m) {
    const on = /^SIM(:|$)/.test(m.serialPort || '');
    $('demo').hidden = !on;
    if (!on) return;
    if (!sim) { sim = {}; showSim(await post('/api/sim', {})); }
    const tx = !!(m.status && m.status.tx);
    $('key').textContent = tx ? 'UNKEY RADIO' : 'KEY RADIO';
    $('key').classList.toggle('on', tx);
    $('scene').disabled = !!(m.fineTune && m.fineTune.running);
  }
  function showSim(v) {
    if (!v.scenes) return;
    $('scene').replaceChildren(...v.scenes.map((s) => new Option(s.label, s.name, false, s.name === v.scene)));
  }
  $('scene').onchange = () => post('/api/sim', { scene: $('scene').value });
  $('key').onclick = () => post('/api/sim', { key: !$('key').classList.contains('on') });

  $('start').onclick = () => act({ action: 'start' });
  $('stop').onclick = () => act({ action: 'stop' });
  $('more').onclick = () => act({ action: 'start', continue: true });
  $('triedTab').onclick = () => show('tried');
  $('histTab').onclick = () => show('hist');
  document.addEventListener('click', () => SpeSound.unlock());

  (function connect() {
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === 'status') render(m); };
    ws.onclose = () => {
      if (last && last.fineTune && last.fineTune.running) {
        $('say').className = 'say bad';
        $('say').textContent = 'No connection to SPE Dash: STOP TRANSMITTING';
        SpeSound.alarm();
      }
      setTimeout(connect, 2000);
    };
  })();
})();
