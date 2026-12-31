"""Self-contained exact frame alignment report; no external JS or network."""
import json


def render_html(report):
    data = json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return TEMPLATE.replace("__REPORT__", data)


TEMPLATE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>StreamTick · Frame alignment</title>
<style>
*{box-sizing:border-box}:root{--ink:#17263b;--quiet:#51657a;--line:#d9e2e8;--accent:#087969;--warn:#944222}body{margin:0;color:var(--ink);background:#edf3f5;font:15px/1.5 system-ui,sans-serif}header{background:#152e3f;color:white;font-weight:700;padding:17px 4%}main{max-width:1380px;margin:auto;padding:20px 4%}h1,h2,p{margin:0 0 10px}h1{font-size:clamp(25px,4vw,36px);letter-spacing:-1px}h2{font-size:18px}.muted{color:var(--quiet);font-size:13px}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.grid{display:grid;grid-template-columns:minmax(200px,25%) minmax(0,1fr);gap:15px;margin:15px 0}.panel{background:white;border:1px solid var(--line);border-radius:11px;padding:17px;min-width:0;overflow-wrap:anywhere}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:10px 0}.card{border:1px solid var(--line);border-radius:8px;background:#f6f9f9;padding:11px;overflow-wrap:anywhere}.card strong{display:block;font-size:20px;color:var(--accent)}
button,select,input{font:inherit;padding:7px 10px;border:1px solid #b9cbd0;border-radius:6px;color:inherit;background:white;max-width:100%}button{cursor:pointer;font-weight:600}button:disabled{opacity:.45;cursor:default}button:hover,button:focus{border-color:var(--accent)}aside button{display:block;width:100%;text-align:left;margin-block:7px;overflow-wrap:anywhere}aside button.selected{border-color:var(--accent);background:#e4f4f0}button.metric{width:100%;text-align:left}
.tag{display:inline-block;background:#e2f4ee;color:#13635b;border-radius:5px;font-size:12px;font-weight:650;padding:3px 7px}.warn{background:#fff0df;color:var(--warn)}.neutral{background:#edf2f5;color:#54687a}
label{display:block;color:var(--quiet);font-size:12px}label input,label select{display:block;width:100%;margin:4px 0 8px}table{width:100%;border-collapse:collapse;text-align:left;font-size:13px}td,th{padding:9px 6px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}th{background:#f1f5f5;color:var(--quiet)}.scroll{overflow:auto}code,pre{font:12px/1.55 monospace;white-space:pre-wrap;overflow-wrap:anywhere}pre{background:#f2f6f8;padding:10px;max-height:250px;overflow:auto}hr{border:0;border-bottom:1px solid var(--line);margin:16px 0}.right{margin-left:auto}.positive{color:#944222}.negative{color:#176777}@media(max-width:775px){.grid{grid-template-columns:1fr}}
</style>
<header>◇ StreamTick · FRAME ALIGNMENT / OFFLINE</header>
<main><h1>Cross-stream frame alignment</h1>
<p>Pair observations by the explicitly supplied frame identity. Skew = target timestamp − reference timestamp, in original ticks.</p>
<p class="muted">Assumes the declared streams share a clock domain and tick unit. This report does not synchronize clocks, prove correspondence beyond the supplied IDs, or establish physical lag.</p>
<div id="settings" class="panel"></div>
<div class="grid"><aside class="panel"><h2>Stream pairs</h2><div id="pairs"></div></aside>
<section class="panel"><div id="pairSummary"></div><hr>
<h2>Retained finding evidence</h2><p id="scope" class="muted"></p>
<div class="row"><label>Finding type<select id="kind"><option value="">All retained findings</option><option value="reference_only">Reference only</option><option value="target_only">Target only</option><option value="ambiguous">Ambiguous</option><option value="over_skew">Over skew</option></select></label>
<label>Exact frame text search<input id="search" type="search"></label>
</div>
<div class="row"><button id="prev">Previous</button><span id="count" class="muted"></span><button id="next">Next</button></div>
<div class="scroll"><table><thead><tr><th>Frame ID</th><th>Finding</th><th>Reference<br>record · tick</th><th>Target<br>record · tick</th><th>Signed skew</th></tr></thead><tbody id="findings"></tbody></table></div><p id="empty" class="muted" hidden>No matching retained findings.</p>
<div id="detail"></div></section></div>
<details class="panel"><summary>Full report JSON (may contain sensitive stream/frame identifiers)</summary><pre id="raw"></pre></details>
<p class="muted">No external dependencies, network requests or hidden data transfer. Review the source identifiers before sharing this report.</p></main>
<script id="data" type="application/json">__REPORT__</script>
<script>
'use strict';
const $=id=>document.getElementById(id),r=JSON.parse($('data').textContent);
function add(p,t,v='',cls=''){const e=document.createElement(t);e.textContent=v;e.className=cls;p.append(e);return e}
const box=(p,c='')=>add(p,'div','',c);
const pretty=x=>String(x).replaceAll('_',' ');
const exact=x=>x==null?'—':String(x);
const frac=x=>x==null?'—':x.denominator==='1'?x.numerator:x.numerator+'/'+x.denominator;
const signed=x=>x==null?'—':x==='0'?'0':x.startsWith('-')?x:'+'+x;
const names={matched:'Matched',reference_only:'Reference only',target_only:'Target only',ambiguous:'Ambiguous',over_skew:'Over skew'};
let selected=null,page=0;
add($('settings'),'div',r.records+' input records · '+r.pairs.length+' configured pairs');
const config=r.settings||{};
if(r.gate){
  add($('settings'),'span',r.gate.passed?'Alignment gate passed':'Alignment gate failed','tag '+(r.gate.passed?'':'warn'));
  add($('settings'),'p','Gate uses full pair counts, not just retained finding examples.','muted');
}
add($('settings'),'p','Timestamp column: '+exact(config.timestamp)+' · Frame column: '+exact(config.frame)+' · Groups: '+JSON.stringify(config.group||[]),'muted');
for(const p of r.pairs){
 const b=add($('pairs'),'button',JSON.stringify(p.reference)+' → '+JSON.stringify(p.target));
 add(b,'div',p.matched+' matched · '+p.reference_only+' reference only · '+p.target_only+' target only · '+p.ambiguous+' ambiguous','muted');
 b.onclick=()=>choose(p,b);
}
function card(p,n,v,filter){
 const c=filter===undefined?box(p,'card'):add(p,'button','','card metric');
 add(c,'div',n,'muted');add(c,'strong',String(v));
 if(filter!==undefined)c.onclick=()=>{$('kind').value=filter;page=0;renderFindings()};
}
function choose(p,b){
 selected=p;page=0;$('kind').value='';$('search').value='';
 for(const x of $('pairs').children)x.classList.toggle('selected',x===b);
 const view=$('pairSummary');view.replaceChildren();add(view,'h2',JSON.stringify(p.reference)+' → '+JSON.stringify(p.target));
 const counts=box(view,'cards');
 card(counts,'Matched',p.matched);
 for(const kind of ['reference_only','target_only','ambiguous','over_skew'])card(counts,names[kind],p[kind],kind);
 card(counts,'Coverage (exact fraction)',frac(p.coverage));
 const checks=r.gate?.checks?.filter(c=>JSON.stringify(c.reference)===JSON.stringify(p.reference)&&JSON.stringify(c.target)===JSON.stringify(p.target))||[];
 if(checks.length){
   const block=box(view,'card');add(block,'h2','Pair gate checks');
   for(const c of checks){
     const line=box(block,'row');
     add(line,'span',c.passed?'Passed':'Failed','tag '+(c.passed?'':'warn'));
     add(line,'span',pretty(c.code)+' · observed '+c.observed+' / limit '+c.limit);
   }
 }
 const stats=box(view,'cards');
 card(stats,'Minimum signed skew',signed(p.min_skew));card(stats,'Maximum signed skew',signed(p.max_skew));
 card(stats,'Mean signed skew (fraction)',frac(p.mean_skew));
 card(stats,'Maximum absolute skew',exact(p.max_absolute_skew));
 card(stats,'Skew change / reference tick',frac(p.skew_change_per_reference_tick));
 card(stats,'Trend status',pretty(p.trend_status));
 add(view,'p','Matched includes retained pairs that exceed the skew limit; finding counts may overlap. Slope is descriptive, not proof of clock drift.','muted');
 $('scope').textContent=p.findings.length+' retained finding records · '+p.omitted+' omitted. Successful matches are counted above, not listed as source evidence.';
 renderFindings();
}
function evidence(f){
 const target=$('detail');target.replaceChildren();add(target,'h2','Frame evidence');const e=box(target,'card');add(e,'pre',JSON.stringify(f,null,2));
}
function renderFindings(){
 const f=selected.findings.filter(x=>(!$('kind').value||x.kind===$('kind').value)&&String(x.frame).includes($('search').value));
 const limit=35,max=Math.max(0,Math.ceil(f.length/limit)-1);page=Math.min(page,max);
 $('prev').disabled=page===0;$('next').disabled=page===max;$('count').textContent=f.length?(page*limit+1)+'–'+Math.min((page+1)*limit,f.length)+' / '+f.length+' retained':'0 matching retained findings';
 $('findings').replaceChildren();$('detail').replaceChildren();$('empty').hidden=!!f.length;
 for(const x of f.slice(page*limit,(page+1)*limit)){
   const tr=add($('findings'),'tr'),button=add(add(tr,'td'),'button',JSON.stringify(x.frame));button.onclick=()=>evidence(x);
   add(add(tr,'td'),'span',names[x.kind]||pretty(x.kind),'tag warn');
   add(tr,'td',exact(x.reference_record)+' · '+exact(x.reference_tick));
   add(tr,'td',exact(x.target_record)+' · '+exact(x.target_tick));
   add(tr,'td',signed(x.skew),x.skew?.startsWith('-')?'negative':x.skew&&x.skew!=='0'?'positive':'');
 }
}
$('kind').onchange=$('search').oninput=()=>{page=0;renderFindings()};
$('prev').onclick=()=>{page--;renderFindings()};$('next').onclick=()=>{page++;renderFindings()};
$('raw').textContent=JSON.stringify(r,null,2);
if(r.pairs.length)choose(r.pairs[0],$('pairs').firstChild);
else {$('pairSummary').textContent='No stream pairs';$('kind').disabled=$('search').disabled=$('prev').disabled=$('next').disabled=true}
</script></html>"""
