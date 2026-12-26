"""Produce a portable, dependency-free comparison from the saved CSV summaries."""
import json,csv
from pathlib import Path
def read(name):
    with open('guard-'+name+'.csv',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
data={name:read(name) for name in ['builds','cycles','outcomes','alarms']}
html=r"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>SPE Startup Lab • PA protection</title>
<style>
*{box-sizing:border-box}body{font:15px system-ui,sans-serif;background:#0d1822;color:#e7f0f6;margin:0}main{margin:auto;max-width:1320px;padding:2vw 3vw 60px}header,.flex{display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between}h1{margin:6px 0;font-size:clamp(24px,3vw,38px);letter-spacing:-1px}small,h3,th{letter-spacing:.06em;color:#77dccb;font-size:12px;text-transform:uppercase}h2{font-size:20px;margin:24px 0 10px}h3{margin:0 0 8px}p{line-height:1.56;color:#b2c7d6}section{background:#172938;border:1px solid #2c4558;border-radius:12px;padding:18px;margin-top:12px;min-width:0;overflow:auto}select,button{background:#203b4f;color:white;padding:9px;border:1px solid #426279;border-radius:6px;max-width:100%;font-size:14px}button{cursor:pointer}button:hover,button:focus{border-color:#77dccb}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:8px;text-align:left;border-bottom:1px solid #274354}th{position:sticky;top:0;background:#172938}td b{font-weight:500;color:#ffca7a}.split{display:grid;grid-template-columns:1fr 1fr;gap:12px}.active{background:#225056}pre{color:#bcf3c4;font:clamp(11px,1.22vw,16px)/1.45 Consolas,monospace;padding:13px;border:1px solid #425b55;border-radius:6px;background:#10231e;overflow:auto;min-height:10em}strong{color:#ffca7a}#matrix{max-height:415px;padding-top:0}label{display:block}summary{cursor:pointer;margin:15px 0;color:#77dccb}#bar{display:flex;gap:4px;flex-wrap:wrap}#bar div{flex:auto;background:#244055;padding:12px;border-top:3px solid #78dfca}#bar div:nth-child(2){border-color:#e7ba70}#bar div:nth-child(3){border-color:#f58274}#bar b{display:block;font-size:26px}#bar span{font-size:12px;color:#cbdeeb}@media(max-width:830px){.split{grid-template-columns:1fr}section{padding:10px}pre{font-size:12px}}
</style><main>
<header><div><small>Startup Lab 0.9.0 / Offline observations</small><h1>Power amplifier protection</h1></div><label>Firmware build &nbsp; <select id=build></select></label></header>
<p>25 application pairs · 333 fault and recovery cases · 100 PTT intervals. These are firmware decisions and synthetic sensor inputs. <strong>Do not use them as safe operating limits or calibration instructions.</strong></p>
<h2 id=heading></h2>
<div class=split><section><h3>Thermal response from MAX</h3><div id=bar></div><p id=heat></p><p id=duty></p></section><section><h3>Calibration on startup</h3><div id=cal></div></section></div>
<h2>Paired firmware behaviour</h2>
<section><div class=flex><label>Test &nbsp; <select id=stim></select></label><span id=out></span></div>
<div class=split><div><p>While the stimulus was held</p><pre id=held></pre></div><div><p>After clearing, releasing and requesting PTT again</p><pre id=retry></pre></div></div><p id=note></p></section>
<section><h3>Transmit transitions · ticks after the relevant PTT edge</h3><div id=times></div><p>RF1 low requests bias. K7 refers to expander bit 7. Blank cells indicate no observed transition. End-of-step timing has half-tick resolution.</p></section>
<details><summary>Alarm bits, logging and source sites for this firmware</summary><section id=masks></section></details>
<h2>Compare revisions</h2><p>Choose a filename to inspect it above. Drive columns show countdown and recovery. Elapsed values list the first tested counts that triggered a step down for different selectors. The voltage multiplier is in thousandths.</p>
<section id=matrix></section><p>For method, exceptions and physical uncertainties see PROTECTION.md in the Startup Lab archive. LCD text is a compact transcription. Blank padding is trimmed and custom glyphs can appear as ~.</p>
</main><script>
const data=PAYLOAD;
const el=id=>document.getElementById(id), put=(id,t)=>el(id).textContent=t;
const cases={drive:"RA14 low · input power",swrpin:"RA15 low with forward samples",both:"Both protection pins low",AL:"Peer RA14 high",hot:"CPU1 temperature · 310",hotter:"CPU1 temperature · 400",peer0:"CPU2 AN0 · 310",peer8:"CPU2 AN8 · 310",loweff:"High current, no RF",reflected:"Reflected detector sample",overdrive:"CPU1 AN2 · 1023",forward:"CPU1 AN0 · 1023",link:"SPI2 disconnected",nominal:"Control",rd9:"RD9 low"};
const date=x=>x.file.slice(0,8).split('_').reverse().join('');
data.builds.sort((a,b)=>a.model.localeCompare(b.model)||date(a).localeCompare(date(b))||a.file.localeCompare(b.file));
const b=el('build'),s=el('stim');
for(const x of data.builds)b.add(new Option(x.model+'   '+x.file,x.file));
b.value='08_06_26_A_V3.pk2';
const by=name=>data[name].filter(x=>x.file===b.value);
function table(id,cols,rows){
 const dest=el(id),t=document.createElement('table'),h=t.createTHead().insertRow();
 for(const label of cols){const th=document.createElement('th');th.textContent=label;h.append(th)}
 const body=t.createTBody();
 for(const row of rows){const tr=body.insertRow();if(row[0]===b.value)tr.className='active';
 row.forEach((v,j)=>{const c=tr.insertCell();if(id==='matrix'&&!j){const a=document.createElement('button');a.textContent=v;a.onclick=()=>{b.value=v;render();window.scrollTo(0,0)};c.append(a)}else c.textContent=v===''?'—':v})}
 dest.replaceChildren(t)}
function result(){
 const x=by('outcomes').find(r=>r.case===s.value);
 put('out','Retry  /  '+(x.OP_retry==='1'?'OPERATE':'OP clear')+'  ·  bias '+(x.bias_active_retry==='1'?'requested':'released'));
 for(const key of ['held','retry'])put(key,x[key].split('|').join('\n'));
 put('note','Hold '+x.hold+' ticks. '+(x.bias_release_by?'Bias release observed by +'+x.bias_release_by+'. ':'No bias release sampled in the hold or early clearance interval. ')+(x.OP_clear_by?'OP clear reported by +'+x.OP_clear_by+'.':'No OP clear sampled in that interval.'))}
function render(){
 const x=by('builds')[0];put('heading',x.model+'   /   '+x.file);
 const bar=el('bar');bar.replaceChildren();
 for(const [tag,v] of [['To MID',x.thermal_MID],['To LOW',x.thermal_LOW],['Trip',x.thermal_trip],['Cooldown ≤',x.cooldown_at_or_below]]){
 const e=document.createElement('div'),lbl=document.createElement('span'),n=document.createElement('b');lbl.textContent=tag;n.textContent=v;e.append(lbl,n);bar.append(e)}
 put('heat','Internal temperature units. A jump to the trip point can skip both intermediate levels. '+(x.repeat_latch==='True'?'Repeated alarms can hold the warning screen.':''));
 put('duty','MAX output comparison at '+x.MAX_raw+' raw. First tested elapsed counts for reduction to MID: '+x.MAX_first_elapsed.split(' ').join(' / ')+'.');
 table('cal',['Field','Value'],[['Current offset address',x.I_offset_EE],['Initialized offset',x.I_init],['Invalid offset fallback',x.I_invalid],['Current multiplier',x.I_percent+'%'],['Voltage multiplier',x.V_per_mille],['Shared reads',x.shared_reads||'None observed']]);
 const old=s.value;s.replaceChildren();for(const y of by('outcomes'))s.add(new Option(cases[y.case],y.case));s.value=by('outcomes').some(y=>y.case===old)?old:'loweff';result();
 table('times',['IN','Power','P0','P1','RA6','ALC','SPI on','K7 on','Bias on','SPI off','Bias off','K7 off'],by('cycles').map(y=>[y.input,['LOW','MID','MAX'][y.level],y.P0,y.P1,y.RA6,y.ALC,y.spi_on,y.k7_on,y.bias_on,y.spi_off,y.bias_off,y.k7_off]));
 table('masks',['Mask','First logging call','Direct posts and event numbers'],by('alarms').map(y=>[y.mask,y.first_log,y.post_sites_and_events]));
 table('matrix',['Build','Model','MID','LOW','Trip','Cool ≤','Drive','MAX raw','Elapsed','I %','V ‰'],data.builds.map(y=>[y.file,y.model,y.thermal_MID,y.thermal_LOW,y.thermal_trip,y.cooldown_at_or_below,y.drive_default,y.MAX_raw,y.MAX_first_elapsed,y.I_percent,y.V_per_mille]))}
b.onchange=render;s.onchange=result;render();
</script>"""
Path('PA-comparison.html').write_text(html.replace('PAYLOAD',json.dumps(data,ensure_ascii=True).replace('<','\\u003c')),encoding='utf8')
