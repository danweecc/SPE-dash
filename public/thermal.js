'use strict';
// Local, passive recorder. No timers, WebSocket sends or hardware access.
const thermalLog = (() => {
  const el = id => document.getElementById(id);
  const start = el('logStart'), save = el('logSave'), count = el('logCount');
  const ambient = el('logAmbient'), air = el('logAir');
  const header = 'utc,elapsed_ms,online,model,firmware,level,operate,tx,input,band,antenna,forward_W,swr_ant,swr_atu,V,A,upper,lower,combiner,unit,unit_setting,warning,alarm,ambient_C,airflow_notes';
  let recording = false, begin, prev, rows = [], saved = true;
  function cell(value) {
    if (value == null || (typeof value === 'number' && !Number.isFinite(value))) return '';
    let s = String(value);
    if (typeof value === 'string' && /^[\s]*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  }
  function update() {
    count.textContent = rows.length + (recording ? ' · recording' : ' · stopped');
    start.textContent = recording ? 'STOP LOG' : 'START LOG';
    save.disabled = !rows.length;
  }
  start.onclick = () => {
    if (!recording) {
      if (!ambient.checkValidity()) return ambient.reportValidity();
      if (!saved && !confirm('Discard unsaved readings?')) return;
      rows = [];
      begin = performance.now();
      prev = null;
    }
    recording = !recording;
    update();
  };
  save.onclick = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([[header,...rows,''].join('\r\n')], {type:'text/csv;charset=utf-8'}));
    a.download = 'spe-thermal-' + Date.now() + '.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    saved = true;
  };
  return {receive(m) {
    if (!recording) return;
    const online = !!(m.online && m.status);
    const s = online ? m.status : {};
    const t = Math.round(performance.now() - begin);
    const state = [online,s.model,s.tx,s.operate,s.level,s.warning,s.alarm].join('|');
    if (prev && state === prev.state && t - prev.t < 1000) return;
    prev = {state,t};
    rows.push([new Date().toISOString(),t,online,s.model,m.ampInfo?.firmware,s.level,s.operate,
      s.tx,s.input,s.band,s.txAntenna,s.power,s.swrAnt,s.swrAtu,s.voltage,s.current,
      s.tempUpper,s.tempLower,s.tempCombiner,m.tempUnit,m.tempUnitSetting,s.warningText,
      s.alarmText,ambient.valueAsNumber,air.value].map(cell).join(','));
    if (rows.length >= 43200) recording = false;
    saved = false;
    update();
  }};
})();
