'use strict';
// Amp settings page: read the amp's SET and CAT settings through the server (POST /api/settings,
// spe-core's menu engine), edit them here, apply only the differences, and save / restore backups
// as files. Same behaviour as the app's AMP SETTINGS window.
(() => {
  const $ = (id) => document.getElementById(id);
  const CONFIG = 'OTHER SETTINGS';
  const MODES = ['REMOTE ANTENNA SWITCH', 'SO2R MATRIX ANTENNA SWITCH', 'COMBINER MODE'];
  const phase = (p) => (p === CONFIG ? 0 : p.startsWith('TUNABLE') ? 2 : p.startsWith('RX-') ? 3 : p.startsWith('SET ANTENNA') ? 4 : 1);

  let backup = null;   // last full read (or applied edits merged in)
  let choices = {};    // page -> stop -> values, from the firmware's library
  let edits = {};      // "scope\u0000page\u0000stop" -> value
  let scope = '';
  let busy = null;
  let stale = null; // a write that stopped part way: the amp may not match the page until read again
  let restoreFile = null;
  let catProfile = null; // the firmware's CAT choices
  // A release that isn't built in, read with the menus of another one:
  // { model, firmware, nearest, tested, locked: {page: why}, new: {page: [entries]} }.
  let guess = null;
  let report = null;     // the compatibility test's report, ready to save
  const lookedUp = {};   // releases already looked up on GitHub's list of cleared ones
  const CLEARED_URL = 'https://raw.githubusercontent.com/danweecc/SPE-dash/main/core/menu-libs/cleared.json';
  let catEdit = null;    // edited CAT inputs (null: as read)
  // The amp showed CAT ERROR, which stops a read: read again (these options) once it has cleared.
  let catWait = null;
  let catClearAt = null; // when the server last reported the CAT error gone (null: still there)
  let lastFail = null;
  const MODE_RADIOS = ['KENWOOD', 'YAESU', 'TEN-TEC', 'ELECRAFT'];
  const modelChoices = (radio) => (radio === 'NONE' || radio === 'BAND DATA' ? [] : (catProfile.models[radio] || ['ALL']));
  const civChoices = () => ['DISABLED', ...Array.from({ length: catProfile.civ_max + 1 }, (_, n) => n.toString(16).toUpperCase().padStart(2, '0') + 'h')];
  // Exactly the fields an interface needs (as the engine checks them), keeping edited values that are allowed.
  function normalize(x) {
    const p = catProfile, radio = x.interface || 'NONE', out = { interface: radio };
    const models = modelChoices(radio);
    if (!models.length) return out;
    out.model = models.includes(x.model) ? x.model : models[0];
    if (out.model !== 'BAND-DATA') {
      out.baud = p.rates.includes(Number(x.baud)) ? Number(x.baud) : p.rates[p.rates.length - 1];
      if (MODE_RADIOS.includes(radio) && p.option && p.choices.length) out[p.option] = p.choices.includes(x[p.option]) ? x[p.option] : p.choices[0];
    }
    if (radio === 'ICOM' && p.civ_max > 0) out.civ = civChoices().includes(x.civ) ? x.civ : 'DISABLED';
    return out;
  }
  const two = () => backup && backup.model === '2K-FA';
  const K = (s, p, k) => [s, p, k].join('\u0000');

  function note(text, ok) {
    const n = $('note');
    n.textContent = text || '';
    n.className = 'note ' + (text ? (ok ? 'ok' : 'bad') : '');
  }

  // Progress from the amp link, over the dashboard's WebSocket.
  function connect() {
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.type === 'status') {
        if (m.catError) catClearAt = null; else if (catClearAt === null) catClearAt = Date.now();
        follow(m.status);
        return;
      }
      if (m.type !== 'settingsProgress') return;
      const p = $('prog');
      if (m.finished) { p.hidden = !busy; p.removeAttribute('value'); return; }
      p.hidden = false;
      p.max = m.total || 1;
      p.value = m.done || 0;
      const act = m.action || busy;
      const verb = { apply: 'Applying', applyCat: 'Writing CAT', restoreAll: 'Restoring', compat: 'Testing' }[act] || 'Reading';
      // A job started earlier (this page reloaded, or another window) is still running: ours waits for it.
      const other = busy && m.action && m.action !== busy ? 'Finishing a job started earlier, then reading. ' : '';
      note(`${other}${verb}: ${m.what} (${m.done}/${m.total})`, true);
    };
    ws.onclose = () => setTimeout(connect, 2000);
  }

  async function ask(req) {
    busy = req.action;
    SpeSound.click();
    note(req.action === 'readAll' ? 'Reading…' : 'Working…', true);
    $('prog').hidden = false;
    $('prog').removeAttribute('value');
    render();
    let v;
    try {
      const r = await fetch('/api/settings', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(req) });
      v = r.status === 404 ? { ok: false, error: 'this server is too old for amp settings', kind: 'refused' } : await r.json();
    } catch (e) {
      v = { ok: false, error: String(e) };
    }
    busy = null;
    $('prog').hidden = true;
    lastFail = v.ok ? null : v;
    // A failed read of a guessed release says so too, so the test can still be offered.
    if (req.action === 'readAll' && (v.ok || v.nearest)) {
      guess = v.nearest ? { model: v.model, firmware: v.firmware, nearest: v.nearest, tested: v.tested, locked: v.locked || {}, new: v.new || {} } : null;
    }
    if (!v.ok) {
      SpeSound.warn();
      const err = v.error || 'failed';
      if (v.kind === 'caterror') catClearAt = null;
      if (v.kind === 'caterror' && ['readAll', 'read', 'identify', 'compat'].includes(req.action)) note(err, false);
      else if (v.kind === 'conflict' || v.kind === 'refused') note(`Refused, nothing was sent to the amp: ${err}`, false);
      else if (req.action === 'compat') note(`The test did not finish (${err}). No setting was changed.`, false);
      else if (['readAll', 'read', 'identify'].includes(req.action)) note(`The read did not finish (${err}). Nothing on the amp was changed.`, false);
      else {
        note(err, false);
        stale = `The write did not finish (${err}). The amp's settings may now differ from what is shown here. Press READ SETTINGS to see what the amp really has, then apply again or restore your backup.`;
      }
      render();
      return null;
    }
    if (req.action === 'readAll') stale = null;
    if (req.action !== 'readAll') SpeSound.tuneDone();
    return v;
  }

  function value(s, p, k) {
    const e = edits[K(s, p, k)];
    if (e !== undefined) return e;
    const pg = backup && backup.scopes[s] && backup.scopes[s][p];
    return pg ? pg[k] : undefined;
  }

  // The values a stop can take: the library's list; grids: ports (6 with a mode on, or on the 2K)
  // and local bypass "Nb" for antennas that are not tunable.
  function options(s, p, k) {
    if (p === CONFIG) return ['off', 'on'];
    if (phase(p) === 4) {
      const wide = two() || MODES.some((m) => value(s, CONFIG, m) === 'on');
      const tun = Object.keys(backup.scopes[s]).find((x) => phase(x) === 2);
      const out = ['NO'];
      for (let n = 1; n <= (wide ? 6 : 4); n++) {
        out.push(String(n));
        if (tun && value(s, tun, `SET ANTENNA ${n} AS TUNABLE TYPE`) === 'No') out.push(n + 'b');
      }
      return out;
    }
    const lib = (choices[p] || {})[k];
    if (lib && lib.length) return lib;
    return phase(p) === 2 ? ['Yes', 'No'] : [];
  }

  // Pages shared by both banks (or, on the 2K, both inputs except the grids).
  const shared = (p) => phase(p) === 1 || (two() && phase(p) !== 4);

  function title(s, p) {
    const t = p === 'MAIN' ? 'SETUP OPTIONS (main menu)' : p;
    return two() ? t.replace('INPUT 1', `INPUT ${s}`) : t.replace('BANK "A"', `BANK "${s}"`);
  }

  // CAT for both inputs, applied on its own with a confirmation (a wrong CAT setting can cut off
  // the radio or software on that input).
  function renderCat(idle) {
    const cat = $('cat');
    const h = document.createElement('div');
    h.innerHTML = '<b>CAT</b>';
    cat.append(h);
    if (!catProfile) {
      for (const [side, x] of Object.entries(backup.cat.inputs || {})) {
        const d = document.createElement('div');
        d.textContent = `INPUT ${side}: ${Object.values(x).join(', ')} (press READ SETTINGS to edit)`;
        cat.append(d);
      }
      return;
    }
    const cur = catEdit || JSON.parse(JSON.stringify(backup.cat.inputs));
    const rows = document.createElement('div');
    rows.className = 'catrows';
    const mk = (opts, val, onch) => {
      const sel = document.createElement('select');
      sel.disabled = !idle;
      for (const o of opts) { const op = document.createElement('option'); op.value = op.textContent = String(o); sel.append(op); }
      sel.value = String(val);
      sel.addEventListener('change', () => onch(sel.value));
      return sel;
    };
    const set = (side, k, v) => {
      const next = JSON.parse(JSON.stringify(cur));
      next[side][k] = k === 'baud' ? Number(v) : v;
      next[side] = normalize(next[side]);
      catEdit = JSON.stringify(next) === JSON.stringify(backup.cat.inputs) ? null : next;
      $('confirmCat').checked = false;
      render();
    };
    for (const [side, x] of Object.entries(cur)) {
      const lab = document.createElement('label');
      lab.textContent = `INPUT ${side}${side === backup.cat.active_input ? ' (selected)' : ''}`;
      const cell = document.createElement('div');
      cell.className = 'catcell';
      cell.append(mk(catProfile.interfaces, x.interface, (v) => set(side, 'interface', v)));
      const models = modelChoices(x.interface);
      if (models.length) cell.append(mk(models, x.model, (v) => set(side, 'model', v)));
      if ('baud' in x) cell.append(mk(catProfile.rates, x.baud, (v) => set(side, 'baud', v)));
      if ('civ' in x) { const t = document.createElement('span'); t.className = 'dim'; t.textContent = 'CI-V'; cell.append(t, mk(civChoices(), x.civ, (v) => set(side, 'civ', v))); }
      const o = catProfile.option;
      if (o && o in x) { const t = document.createElement('span'); t.className = 'dim'; t.textContent = o.toUpperCase(); cell.append(t, mk(catProfile.choices, x[o], (v) => set(side, o, v))); }
      const was = document.createElement('span');
      was.className = 'was';
      was.textContent = JSON.stringify(x) !== JSON.stringify(backup.cat.inputs[side]) ? `was ${Object.values(backup.cat.inputs[side]).join(', ')}` : '';
      cell.append(was);
      rows.append(lab, cell);
    }
    cat.append(rows);
    $('catBar').hidden = !catEdit;
    $('applyCat').disabled = !idle || !catEdit || !$('confirmCat').checked || !!stale;
  }

  // A release that isn't built in: offer the compatibility test, say what is locked, and offer the
  // report after a test.
  function renderCompat(idle) {
    $('compat').hidden = !guess && !report;
    const box = $('compatText');
    box.replaceChildren();
    const line = (t, bold) => { const d = document.createElement(bold ? 'b' : 'div'); d.textContent = t; box.append(d); };
    if (guess) {
      if (guess.tested) line(`Firmware ${guess.firmware} differs from ${guess.nearest} in places.`, true);
      else {
        line(`Firmware ${guess.firmware} is new to SPE Dash.`, true);
        line(`It is read with the menus of ${guess.nearest}. The test compares every menu page and changes no settings.`);
      }
      for (const [p, why] of Object.entries(guess.locked)) line(`Locked: ${p} (${why})`);
      for (const [p, l] of Object.entries(guess.new)) line(`New, not shown: ${l.join(', ')} (${p})`);
    }
    if (report) line('Please send us the report, so the next version knows this firmware. It holds the amp\'s menu screens, and no IP address.');
    $('compatTest').hidden = !guess;
    $('compatTest').disabled = !idle;
    $('compatTest').textContent = guess && guess.tested ? 'TEST AGAIN' : 'TEST COMPATIBILITY';
    for (const id of ['compatSave', 'compatSend', 'compatClose']) $(id).hidden = !report;
  }

  $('compatTest').addEventListener('click', async () => {
    report = null;
    const v = await ask({ action: 'compat' });
    if (!v) return;
    report = v.report;
    if (v.result === 'safe') {
      guess = null;
      note(`Every menu page matches. Firmware ${v.firmware} is now marked as safe on this setup.`, true);
    } else {
      if (guess) {
        guess.tested = true;
        guess.locked = Object.fromEntries(v.pages.filter((p) => p.changed.length).map((p) => [p.page, p.changed.join('; ')]));
        guess.new = Object.fromEntries(v.pages.filter((p) => p.new.length).map((p) => [p.page, p.new]));
      }
      note(`Firmware ${v.firmware} differs in places. The parts that match can be used.`, true);
    }
    render();
  });
  $('compatClose').addEventListener('click', () => { report = null; render(); });
  $('compatSave').addEventListener('click', () => {
    const part = (s) => String(s || '').replace(/[/ ]/g, '-');
    // .txt: GitHub and the forum accept it as an attachment.
    download(`SPE-${part(report.model)}-${part(report.firmware)}-report.txt`, report);
  });

  // A release we aren't sure about: see whether it was cleared since this server came out. Only
  // fetches the list; nothing about the amp is sent. No internet: the test is offered as usual.
  async function lookUp() {
    const g = guess;
    if (!g || g.tested || lookedUp[g.firmware]) return;
    lookedUp[g.firmware] = true;
    let list = [];
    try { list = await (await fetch(CLEARED_URL, { signal: AbortSignal.timeout(6000) })).json(); } catch { return; }
    if (!Array.isArray(list) || !list.some((t) => t.safe !== false && t.model === g.model && t.firmware === g.firmware && t.menus === g.nearest)) return;
    if (busy || guess !== g) { lookedUp[g.firmware] = false; return; }
    if (await ask({ action: 'clearFirmware', model: g.model, firmware: g.firmware, menus: g.nearest })) {
      guess = null;
      note('This firmware is on the list of cleared versions. Everything can be used.', true);
      render();
    }
  }

  function download(name, data) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const open = {}; // page -> details open?
  function render() {
    const idle = !busy;
    $('read').disabled = !idle;
    $('openBtn').disabled = !idle;
    // A backup without every page can't be restored.
    $('save').disabled = !idle || !backup || !!(guess && Object.keys(guess.locked).length);
    $('restore').disabled = !idle || !restoreFile || !$('confirm').checked;
    $('unlockWrap').hidden = !two();
    $('stale').hidden = !stale;
    $('stale').textContent = stale ? '⚠ ' + stale : '';
    $('fw').textContent = backup ? `${backup.model}  firmware ${backup.firmware}` : '';
    renderCompat(idle);
    const cat = $('cat');
    cat.replaceChildren();
    $('catBar').hidden = true;
    const pages = $('pages');
    pages.replaceChildren();
    const sc = $('scopes');
    sc.replaceChildren();
    if (!backup) { $('apply').disabled = true; $('discard').disabled = true; $('others').textContent = ''; return; }

    renderCat(idle);

    for (const s of allScopes()) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = `${two() ? 'INPUT' : 'BANK'} ${s}${s === backup.active ? ' (active)' : !(s in backup.scopes) ? ' (not read)' : ''}`;
      b.className = s === scope ? 'sel' : '';
      // Picking a bank that hasn't been read reads it straight away.
      b.addEventListener('click', () => {
        scope = s;
        if (!busy && !(s in backup.scopes)) readAll({ only: s, cat: false }); else render();
      });
      sc.append(b);
    }

    if (!(scope in backup.scopes)) {
      const d = document.createElement('div');
      d.className = 'dim';
      d.textContent = busy ? `Reading ${scopeName(scope)}…` : `${two() ? 'Input' : 'Bank'} ${scope} not read.`;
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = `READ ${scopeName(scope).toUpperCase()}`;
      b.disabled = !idle;
      const s = scope;
      b.addEventListener('click', () => readAll({ only: s, cat: false }));
      pages.append(d, b);
      $('apply').disabled = true; $('discard').disabled = true; $('others').textContent = '';
      return;
    }
    // Lists as wide as the longest choice (FAHRENHEIT on every build so far), the same on every page.
    let longest = 3;
    for (const [p, vals] of Object.entries(backup.scopes[scope] || {})) {
      for (const [k, v] of Object.entries(vals || {})) for (const o of [v, ...options(scope, p, k)]) longest = Math.max(longest, String(o).length);
    }
    pages.style.setProperty('--listw', `calc(${longest}ch + 34px)`);
    for (const [p, vals] of Object.entries(backup.scopes[scope] || {})) {
      const det = document.createElement('details');
      det.open = open[p] !== undefined ? open[p] : phase(p) !== 4;
      det.addEventListener('toggle', () => { open[p] = det.open; });
      const sum = document.createElement('summary');
      sum.textContent = title(scope, p);
      det.append(sum);
      if (!vals) {
        const d = document.createElement('div');
        d.className = 'dim';
        d.textContent = 'hidden by the CONFIG setting: cannot be read now';
        det.append(d);
      } else {
        const rows = document.createElement('div');
        rows.className = 'rows';
        for (const [k, orig] of Object.entries(vals)) {
          const lab = document.createElement('label');
          lab.textContent = k;
          const sel = document.createElement('select');
          sel.disabled = !idle;
          const cur = value(scope, p, k);
          const opts = options(scope, p, k);
          if (!opts.includes(cur)) opts.unshift(cur);
          for (const o of opts) {
            const op = document.createElement('option');
            op.value = op.textContent = o;
            sel.append(op);
          }
          sel.value = cur;
          sel.addEventListener('change', () => {
            if (sel.value === orig) delete edits[K(scope, p, k)];
            else edits[K(scope, p, k)] = sel.value;
            render();
          });
          const was = document.createElement('span');
          was.className = 'was';
          was.textContent = cur !== orig ? `was ${orig}` : '';
          rows.append(lab, sel, was);
        }
        det.append(rows);
      }
      pages.append(det);
    }

    const all = Object.keys(edits);
    const mine = all.filter((x) => x.split('\u0000')[0] === scope);
    $('apply').textContent = `APPLY ${mine.length} CHANGE${mine.length === 1 ? '' : 'S'}`;
    $('apply').disabled = !idle || !mine.length || !!stale;
    $('discard').disabled = !idle || !all.length;
    const others = all.length - mine.length;
    $('others').textContent = others ? `${others} more on the other ${two() ? 'input' : 'bank'}` : '';
  }

  // Read CAT and the active bank (opts.only = 'active'), or one more scope (opts.only = 'B', cat
  // false). Reading only the active bank switches nothing, so the amp saves nothing; reading
  // another bank switches to it and back (the amp shows STORING twice). A partial read is merged
  // into the earlier one.
  const allScopes = () => (backup && backup.model === '2K-FA' ? ['1', '2'] : ['A', 'B']);
  const scopeName = (s) => `${two() ? 'input' : 'bank'} ${s}`;
  const missingScope = () => (backup ? allScopes().find((s) => !(s in backup.scopes)) : undefined);
  let followed = null; // the bank (2K: input) last followed, so a failed read is not retried in a loop
  async function readAll(opts = { only: 'active' }) {
    const withCat = opts.cat !== false;
    const v = await ask({ action: 'readAll', allowUnlock: $('unlock').checked, choices: true, ...opts });
    if (!v) {
      if (lastFail && lastFail.kind === 'caterror') catWait = opts;
      lookUp();
      return false;
    }
    catWait = null;
    choices = v.choices || {};
    catProfile = v.catProfile || null;
    delete v.choices; delete v.catProfile; delete v.ok; delete v.build;
    for (const k of ['nearest', 'tested', 'locked', 'new']) delete v[k];
    const read = Object.keys(v.scopes);
    if (backup && backup.model === v.model && backup.firmware === v.firmware) {
      for (const [s, pages] of Object.entries(backup.scopes)) if (!read.includes(s)) v.scopes[s] = pages;
      v.scopes = Object.fromEntries(Object.entries(v.scopes).sort(([a], [b]) => a.localeCompare(b)));
      if (!withCat) v.cat = backup.cat;
      for (const x of Object.keys(edits)) if (read.includes(x.split('\u0000')[0])) delete edits[x];
    } else {
      edits = {};
    }
    if (withCat) catEdit = null;
    backup = v;
    followed = backup.active;
    if (!(scope in backup.scopes) || opts.only === 'active') scope = backup.active;
    note('Settings read. Change values below, then APPLY.', true);
    render();
    lookUp();
    return true;
  }
  $('read').addEventListener('click', () => readAll());

  // The bank (2K: input) changed, from this page or on the amp: read the newly active one. That
  // saves nothing on the amp, since the switch already happened.
  function follow(st) {
    if (!st || !backup || busy || stale) return;
    const now = two() ? String(st.input) : st.bank;
    if (!now || now === backup.active || now === followed) return;
    followed = now;
    // Already read (e.g. B, then back to A): just show it as the active one.
    if (now in backup.scopes) { backup.active = now; scope = now; render(); return; }
    note(`The amp is now on ${scopeName(now)}: reading it.`, true);
    readAll({ only: 'active', cat: false });
  }

  $('apply').addEventListener('click', async () => {
    const mine = Object.entries(edits).filter(([x]) => x.split('\u0000')[0] === scope);
    const changes = mine.map(([x, v]) => { const [, p, k] = x.split('\u0000'); return [p, k, v]; });
    const s = scope;
    const v = await ask({ action: 'apply', scope: s, changes });
    if (!v) return;
    // The amp now holds these values: merge them into the read (shared pages on every scope).
    for (const [x, val] of mine) {
      const [, p, k] = x.split('\u0000');
      for (const t of shared(p) ? Object.keys(backup.scopes) : [s]) {
        const pg = backup.scopes[t][p];
        if (pg) pg[k] = val;
      }
      delete edits[x];
    }
    note(`Applied ${mine.length} change${mine.length === 1 ? '' : 's'}.`, true);
    render();
  });

  $('discard').addEventListener('click', () => { edits = {}; render(); });

  $('confirmCat').addEventListener('change', render);
  $('undoCat').addEventListener('click', () => { catEdit = null; $('confirmCat').checked = false; render(); });
  $('applyCat').addEventListener('click', async () => {
    const target = JSON.parse(JSON.stringify(backup.cat));
    target.inputs = catEdit;
    const v = await ask({ action: 'applyCat', cat: target, allowUnlock: $('unlock').checked });
    if (!v) return;
    backup.cat = target;
    catEdit = null;
    $('confirmCat').checked = false;
    note('CAT settings applied and checked on the amp.', true);
    render();
  });

  $('save').addEventListener('click', async () => {
    const m = missingScope();
    if (m) {
      // A backup holds both banks: read the missing one first (the amp shows STORING twice).
      if (!(await readAll({ only: m, cat: false }))) return;
      note(`Read ${scopeName(m)} for the backup.`, true);
      if (missingScope()) { note('Backup not saved: the other bank could not be read.', false); return; }
    }
    SpeSound.click();
    const ts = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15);
    const name = `${backup.model}-${backup.firmware}-${ts}.json`;
    download(name, backup);
    note(`Saved ${name} (in your browser's downloads).`, true);
  });

  $('openBtn').addEventListener('click', () => $('file').click());
  $('file').addEventListener('change', async () => {
    const f = $('file').files[0];
    $('file').value = '';
    if (!f) return;
    try {
      const b = JSON.parse(await f.text());
      if (!b.scopes || !b.cat || !b.firmware) throw new Error('not a settings backup');
      if (backup && b.firmware !== backup.firmware) note(`Note: this backup is from firmware ${b.firmware}, the amp has ${backup.firmware}.`, false);
      restoreFile = { name: f.name, backup: b };
      $('restoreName').textContent = `${f.name} (${b.model}, firmware ${b.firmware})`;
      $('confirm').checked = false;
      $('restoreBar').hidden = false;
    } catch (e) {
      SpeSound.warn();
      note(`${f.name}: ${e.message}`, false);
    }
    render();
  });
  $('confirm').addEventListener('change', render);
  $('cancelRestore').addEventListener('click', () => { restoreFile = null; $('restoreBar').hidden = true; render(); });
  $('restore').addEventListener('click', async () => {
    const b = restoreFile.backup;
    const v = await ask({ action: 'restoreAll', backup: b, allowUnlock: $('unlock').checked });
    if (!v) return;
    backup = JSON.parse(JSON.stringify(b));
    edits = {};
    catEdit = null;
    if (!(scope in backup.scopes)) scope = backup.active;
    restoreFile = null;
    $('restoreBar').hidden = true;
    note('Backup restored and checked on the amp.', true);
    render();
  });

  // CAT ERROR stopped a read: read again once the amp has shown its normal screen for 3 s.
  setInterval(() => {
    if (!catWait || busy || catClearAt === null || Date.now() - catClearAt < 3000) return;
    const opts = catWait;
    catWait = null;
    note('CAT error cleared: reading settings.', true);
    readAll(opts);
  }, 500);

  connect();
  render();
  // Read as soon as the page opens, so it always starts from what the amp really has.
  readAll({ only: 'active' });
})();
