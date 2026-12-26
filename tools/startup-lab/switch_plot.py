"""Generate the standalone local switching timeline from the compact traces."""

import csv
import json
from pathlib import Path

rows = []
for path in ("switch-times.csv", "switch-pulses.csv"):
    with open(path, encoding="utf8") as f:
        for row in csv.DictReader(f):
            if row["stage"] in ("lock", "key", "release"):
                continue
            rows.append([row["file"], row["stage"], row["events"]])

with open("switch-isolated.csv", encoding="utf8") as f:
    for row in csv.DictReader(f):
        if row["stage"] == "excursion":
            beginning = row["events"]
        if row["stage"] == "return":
            dwell = int(row["dwell"])
            merged = [beginning, f"{dwell}:return=7140"]
            for token in row["events"].split():
                t, op = token.split(":")
                merged.append(f"{float(t) + dwell:g}:{op}")
            rows.append(
                [row["file"], "fresh" + row["dwell"], " ".join(merged), row["work"]]
            )
page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Startup Lab | Switching timelines</title>
<style>
body{max-width:1080px;margin:auto;padding:2em 4%;background:#f1f5f6;color:#152e40;font:16px/1.5 system-ui}
h1{margin:.1em 0;font-size:1.9rem}strong{color:#02635c}select{font:inherit;margin:.25em .8em .25em 0;padding:.45em;border:1px solid #93afbb;border-radius:6px;background:white;color:inherit}
section{background:white;border:1px solid #dbe4e5;padding:1.2em;margin:1em 0;border-radius:12px}
.axis,.track{display:grid;grid-template-columns:25% auto 23%;align-items:center;border-bottom:1px solid #e5eeee;padding:.45em 0;gap:1em}
.track span{background:#e6edee;height:8px;border-radius:5px}.track i{display:block;height:100%;border-radius:5px}
.axis{font-size:13px;color:#506575}b{font:14px monospace}details{margin-top:1.2em}summary{cursor:pointer}pre{max-height:24em;overflow:auto;background:#162f40;color:#e1ffff;padding:1em}
@media(max-width:600px){body{font-size:14px}.track,.axis{grid-template-columns:38% auto 22%;gap:.35em}}
</style>
<strong>SPE STARTUP LAB / OFFLINE</strong><h1>Switching timelines</h1>
<p>Pick an application pair and a stimulus. Times start at the simulated RF step or ANT key closure. Bars show elapsed time to each event. They do not measure contact motion or RF suppression.</p>
<label>Package <select id="pkg"></select></label><label>Stimulus <select id="step"></select></label>
<section><strong id="status"></strong><div id="chart"></div>
<details><summary>Transaction order and raw values</summary><pre id="log"></pre></details></section>
<p>RF1 is the CPU1 output associated with bias on the 2K reference. RF0 belongs to CPU2. Signal destinations can differ across models. See <a href="SWITCH-TIMING.md">the study</a> for assumptions. Keyed crossings are simulator experiments only.</p>
<script>
const rows=DATA,el=id=>document.getElementById(id),pkg=el('pkg'),step=el('step');
const labels={adjacent:'7.140 → 7.160 MHz',reverse:'7.160 → 7.140 MHz',up:'7.140 → 14.200 MHz',down:'14.200 → 7.140 MHz',ant2:'ANT 1 → 2 in RX',ant1:'ANT 2 → 1 in RX'};
for(const file of new Set(rows.map(r=>r[0])))pkg.add(new Option(file,file));
pkg.value='08_06_26_A_V3.pk2';
function choose(){
 const old=step.value;step.length=0;
 for(const [file,s] of rows)if(file===pkg.value)step.add(new Option(labels[s]||s.replace('pulse','Continuous run, 7.160 MHz for ').replace('back','Continuous run, return after ').replace('fresh','Fresh run, return after ')+' ms',s));
 if(Array.from(step.options).some(o=>o.value===old))step.value=old;draw()
}
function draw(){
 const [,,raw,work]=rows.find(r=>r[0]===pkg.value&&r[1]===step.value);
 el('status').style.color=work&&work.slice(0,4)!=='3ca0'?'#a62345':'#02635c';
 el('status').textContent=work?'2 seconds at 7.140 MHz · selected slot 60 · working L '+parseInt(work.slice(0,2),16)+' / C low '+parseInt(work.slice(2,4),16)+' · expected 60 / 160':'';
 const items=raw.split(' ').filter(Boolean).map(x=>x.split(/[:=]/));
 const out=el('chart'),used=new Set(),events=[];
 for(const [t,k,v] of items){
 let label={return:'Input back to 7140 kHz',khz:'Measured '+v+' kHz',row:'Selected row '+v,MF1:'CPU1 RF1 → '+v,PF0:'CPU2 RF0 → '+v,MA7:'CPU1 RA7 → '+v,MG14:'CPU1 RG14 → '+v,P21A:'CPU2 port 21A → '+v,P21B:'CPU2 port 21B → '+v,EE:'ATU memory read',write:'EEPROM store',M22A:'Filter port '+v,M21A:'L command '+(v&127),M20A:'C low byte '+v,M20B:'Route bits '+((v>>2)&63)}[k];
 if(k==='M21B'&&pkg.value.endsWith('pk1'))label='Filter code '+((v>>2)&7);
 if(!label||used.has(label))continue;used.add(label);events.push([Number(t),label,k]);
 }
 const max=Math.max(50,Math.ceil(Math.max(...events.map(e=>e[0]))/50)*50);
 out.innerHTML='<div class="axis"><span>First occurrence</span><span>0 – '+max+' simulated ms</span><span>Elapsed</span></div>';
 for(const [t,name,k] of events){
 const row=document.createElement('div');row.className='track';
 const ink=k==='return'?'#ab2958':['MF1','PF0','MA7','MG14'].includes(k)?'#bb661e':k.startsWith('M2')?'#006f69':'#456fa6';
 row.innerHTML='<span style="background:none;height:auto"></span><span><i style="width:'+100*t/max+'%;background:'+ink+'"></i></span><b>'+t+' ms</b>';
 row.firstChild.textContent=name;out.append(row)
 }
 el('log').textContent=items.map(([t,k,v])=>t.padStart(7)+' ms   '+k.padEnd(9)+v).join('\\n');
}
pkg.onchange=choose;step.onchange=draw;choose()
</script></html>"""
Path("switch-timeline.html").write_text(
    page.replace("DATA", json.dumps(rows).replace("<", r"\u003c")), encoding="utf8"
)
