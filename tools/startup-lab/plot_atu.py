"""Build a self-contained offline plot of the paired ATU grid measurements."""
import csv
import json
from pathlib import Path


def grid(path):
    with Path(path).open(newline="") as f:
        rows = list(csv.DictReader(f))
    data = {}
    for r in rows:
        key = ",".join(str(int(float(r[k]))) for k in ("kHz","R","X"))
        if key in data or r["package"] != "08_06_26_A_V3.pk2":
            raise ValueError("Duplicate trial or wrong package")
        data[key] = [float(r[k]) if r[k] else None for k in (
            "bare_SWR", "min_search_SWR", "final_SWR", "stop_ms", "exit_state",
            "L", "C", "side", "transitions", "relay_bits", "ee_writes", "changed_bytes"
        )]
    if len(data) != 200:
        raise ValueError("Expected two complete frequency grids")
    return data


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ATU load map · SPE Startup Lab</title>
<style>
*{box-sizing:border-box}body{background:#0d1720;color:#ebf2f4;font:16px/1.45 system-ui;margin:auto;padding:24px;max-width:1150px}
header{font:600 13px monospace;letter-spacing:1.5px;color:#65e1c4}
h1{font-size:clamp(26px,4vw,42px);letter-spacing:-1px;line-height:1.12;margin:12px 0}
h2{font-size:24px;margin:3px 0 12px}p{color:#bccdd7;margin:8px 0 16px}
nav,main{display:flex;flex-wrap:wrap;gap:18px}nav{margin:24px 0}label{font-size:13px;color:#bbced8}
select{display:block;margin-top:4px;border:1px solid #446070;background:#142635;color:white;padding:8px;border-radius:5px;font:inherit;font-size:15px}
section{flex:1 1 560px;min-width:0}aside{flex:1 1 275px;min-width:0;background:#182835;padding:20px;border-radius:10px}
#plot{display:grid;grid-template-columns:2.2em repeat(10,1fr);gap:4px;align-items:center;text-align:center;font:13px monospace}
button{font:600 clamp(11px,1vw,14px) monospace;cursor:pointer;min-height:37px;color:#ecf5fa;border:0;border-radius:4px;padding:0}
button[aria-pressed=true],button:focus-visible{outline:2px solid white;outline-offset:1px}
.skip{background:repeating-linear-gradient(135deg,#273746 0 4px,#20303e 4px 8px)}
dt{color:#bed0da}dd{margin:0;font-family:monospace;text-align:right}
dl{display:grid;grid-template-columns:auto 1fr;gap:9px 6px;font-size:14px}
small,footer{color:#a5bfce;font-size:13px}footer{margin-top:20px;border-top:1px solid #304758;padding-top:14px}
.center{text-align:center}strong{color:#7ce4cc}
@media(max-width:600px){body{padding:12px}#plot{font-size:10px;gap:3px}button{font-size:9px;min-height:31px}}
</style>
<header>SPE STARTUP LAB &nbsp; / &nbsp; 1.3K-FA &nbsp; / &nbsp; 08_06_26_A_V3</header>
<h1>How does the tuner handle different loads?</h1>
<p>400 simulated trials with both processors running. Select a cell to inspect the relay settings and EEPROM activity.</p>
<nav>
<label>Frequency (kHz)<select id="freq"><option>7140</option><option>7150</option></select></label>
<label>Side 0 shunt position<select id="side"><option value="source">Source side</option><option value="load">Load side</option></select></label>
<label>Cell value<select id="metric"><option value="2">Final SWR</option><option value="3">Elapsed seconds</option><option value="9">Relay bit changes</option></select></label>
</nav>
<main><section>
<p id="summary"></p>
<small>Reactance X (Ω)</small>
<div id="plot"></div>
<p class="center">Resistance R (Ω)</p>
<small>Teal indicates lower values and amber indicates higher values. A striped cell with a dash indicates high antenna SWR at admission. Click it to see the rejected trial.</small>
</section>
<aside aria-live="polite"><header>SELECTED LOAD</header><h2 id="point"></h2><strong id="status"></strong><dl id="detail"></dl><small id="compare"></small></aside></main>
<footer>10 W synthetic input. SWR is calculated from the virtual network, including the selected shunt assumption. Times start at simulated PTT. Relay bit changes count sampled command changes, not physical relay wear. The two frequencies use different starting tuning records. These results are not operating instructions.</footer>
<script>
const data=__DATA__
const el=id=>document.getElementById(id)
const rs=[10,15,20,25,32,40,50,65,80,100], xs=[65,45,30,18,8,0,-12,-25,-40,-60]
let selected=[32,0]
function choose(r,x){
 selected=[r,x]
 const k=[el('freq').value,r,x].join(','),side=el('side').value
 const a=data[side][k],b=data[side==='source'?'load':'source'][k]
 document.querySelectorAll('#plot button').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.key===k)))
 el('point').textContent=r+' '+(x<0?'−':'+')+' j'+Math.abs(x)+' Ω'
 el('status').textContent=a[4]===9?'Completed and saved':a[4]===12?'High antenna SWR · no save':'State '+a[4]
 const labels=['Bare SWR','Lowest modeled SWR','Final modeled SWR','Elapsed','Exit state','L code','C code','Side bit','Command changes','Relay bit changes','EEPROM writes','Bytes changed']
 el('detail').replaceChildren()
 labels.forEach((s,i)=>{
 const label=document.createElement('dt'),v=document.createElement('dd')
 label.textContent=s
 v.textContent=a[i]===null?'—':i===3?(a[i]/1000).toFixed(3)+' s':i<3?a[i].toFixed(4):String(a[i])
 el('detail').append(label,v)
 })
 el('compare').textContent='With the opposite shunt assumption, the same trial '+(b[4]===9?'finished at '+b[2].toFixed(4)+' SWR in '+(b[3]/1000).toFixed(3)+' seconds.':'ended in state '+b[4]+'.')
}
function draw(){
 const plot=el('plot'), f=el('freq').value, d=data[el('side').value], metric=Number(el('metric').value)
 plot.replaceChildren()
 let saved=0,poor=0
 const axis=v=>{const t=document.createElement('span');t.textContent=v;plot.append(t)}
 for(const x of xs){
 axis(x)
 for(const r of rs){
 const k=[f,r,x].join(','),a=d[k],btn=document.createElement('button')
 btn.dataset.key=k
 const val=metric===3?a[metric]/1000:a[metric]
 if(a[4]===9){
 saved++
 if(a[2]>=2)poor++
 const q=Math.min(1,Math.max(0,metric===2?(val-1)/1.6:metric===3?val/20:val/700))
 btn.style.background='hsl('+(173-147*q)+' 57% '+(26+q*6)+'%)'
 btn.textContent=val.toFixed(metric===2?2:metric===3?1:0)
 }else{btn.className='skip';btn.textContent='—'}
 btn.title='R '+r+' Ω, X '+x+' Ω, state '+a[4]
 btn.setAttribute('aria-label',btn.title+', '+btn.textContent)
 btn.onclick=()=>choose(r,x)
 plot.append(btn)
 }}
 axis('');rs.forEach(axis)
 el('summary').textContent=saved+' saved · '+(100-saved)+' rejected · '+poor+' saved at SWR ≥ 2'
 choose(...selected)
}
document.querySelectorAll('select').forEach(x=>x.onchange=draw)
draw()
</script></html>
"""


if __name__ == "__main__":
    data = dict(source=grid("atu-grid.csv"), load=grid("atu-grid-load.csv"))
    Path("atu-load-map.html").write_text(
        PAGE.replace("__DATA__", json.dumps(data,separators=(",",":"))), encoding="utf8")
