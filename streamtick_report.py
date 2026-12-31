"""Render a self-contained read-only timing audit. No network or runtime dependencies."""
import json
import os
from pathlib import Path

_TEMPLATE = r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>StreamTick · Timing Audit</title>
<style>
:root{color-scheme:light;--ink:#17263b;--muted:#566b81;--accent:#087969;--border:#d9e2e8;--bg:#edf3f5;--warn:#a64725;--paper:#fff}
*{box-sizing:border-box}body{background:var(--bg);font:15px/1.5 system-ui,sans-serif;color:var(--ink);margin:0}
header{background:#152e3f;color:#effbf9;padding:18px 4%;font-weight:700;letter-spacing:.5px}header span{font:12px monospace;color:#a2ddce;margin-left:12px}
main{max-width:1450px;margin:auto;padding:25px 4%}h1,h2,h3,p{margin:0 0 10px}h1{font-size:clamp(24px,4vw,36px);letter-spacing:-1px}h2{font-size:18px}h3{font-size:15px}
.sub{font-size:13px;color:var(--muted)}.eyebrow{font:700 12px monospace;color:var(--muted);text-transform:uppercase;letter-spacing:1.4px}
.panel{border:1px solid var(--border);border-radius:12px;background:var(--paper);padding:17px;min-width:0}
.grid{display:grid;grid-template-columns:minmax(220px,27%) minmax(0,1fr);gap:18px;margin:18px 0}
.metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:16px 0}.metric{overflow-wrap:anywhere}.metric b{font-size:clamp(18px,2.4vw,28px);display:block}
label{display:block;font-weight:500}input,button,select{font:inherit;border:1px solid #bfd1d4;border-radius:6px;background:white;padding:8px;color:inherit;max-width:100%}
button{cursor:pointer}button:hover,button:focus{border-color:var(--accent)}button[aria-pressed=true]{border-color:var(--accent);background:#def3ed}
#search{width:100%;margin:8px 0}#streams{max-height:60vh;overflow:auto;padding:1px}
#streams button{width:100%;text-align:left;display:block;margin:5px 0;overflow-wrap:anywhere}
nav,.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.row>*{min-width:0}nav{margin-bottom:14px}
.tag{display:inline-block;font-size:12px;font-weight:600;color:#2d635e;background:#e3f4ef;border-radius:5px;padding:3px 7px;margin:2px 3px 2px 0}
.warning{color:var(--warn);background:#fff1df}.muted{color:var(--muted);background:#eff2f6}
#notice{white-space:pre-wrap}
.bar{display:flex;height:14px;background:#edf2f4;border-radius:5px;overflow:hidden;margin:8px 0 15px}.bar span{min-width:0}.backward{background:#b55542}.duplicate{background:#a78b23}.gap{background:#4b81ac}
.swatch{display:inline-block;width:12px;height:12px;margin-right:5px;border-radius:3px}
.scroll{overflow:auto;max-height:60vh}
table{width:100%;border-collapse:collapse;font-size:13px;text-align:left}td,th{padding:8px 10px;border-bottom:1px solid var(--border);vertical-align:top;overflow-wrap:anywhere}th{background:#f2f7f7;position:sticky;top:0}tbody tr:hover{background:#f4faf8}
.mono{font:12px/1.5 monospace;word-break:break-all}.card{background:#f4f7f8;border:1px solid var(--border);border-radius:8px;padding:11px;margin:10px 0;overflow-wrap:anywhere}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}[hidden]{display:none!important}
@media(max-width:850px){.grid{display:block}.grid>*{margin-bottom:12px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}#streams{max-height:220px}.cols{grid-template-columns:1fr}}
</style>
<header>◇ StreamTick <span> TIMING AUDIT / OFFLINE</span></header>
<main>
<div class="eyebrow">Ordered stream observations</div><h1>Timing inspection</h1>
<p id="settings" class="sub"></p>
<div id="metrics" class="metrics"></div>
<div id="notice" class="card warning"></div>
<div class="grid">
<aside class="panel"><h2>Streams</h2>
<label>Find stream <input id="search" type="search" placeholder="Exact key text"></label>
<label><input type="checkbox" id="flagged"> Anomalies only</label>
<div id="streams"></div>
</aside>
<section class="panel">
<nav><button id="overview" aria-pressed="true">Profile</button><button id="findings" aria-pressed="false">Retained findings</button><button id="compare" aria-pressed="false">Baseline</button><button id="policy" aria-pressed="false">Quality gate</button></nav>
<div id="detail"></div></section></div>
<p class="sub">Positive interval statistics use adjacent records in each stream and include large intervals. Reverse and zero deltas are excluded. Detected gaps are not proof of packet loss; no synchronization or clock normalization is performed. Stream identifiers may be sensitive.</p>
</main>
<script id="report" type="application/json">__BUNDLE__</script>
<script>
'use strict';
const $=x=>document.getElementById(x);
const data=JSON.parse($('report').textContent);
const kinds=['backward','duplicate','gap'], labels={backward:'Backward',duplicate:'Duplicate',gap:'Gap'};
const key=x=>JSON.stringify(x);
const label=x=>x.length?key(x):'(single stream)';
const count=o=>kinds.reduce((s,k)=>s+(o?.[k]||0),0);
const profiles=data.profiles||[];
const baseline=data.baseline;
const comparison=data.comparison||[];
let selection=null,mode='overview',kindFilter='all',page=0;
const PAGE=100;
function tag(p,t,c){return add(p,'span',t,'tag '+(c||''))}
function add(p,t,v='',cls=''){const n=document.createElement(t);n.textContent=v;n.className=cls;p.append(n);return n}
function card(p,title,value){const c=add(p,'div','','card');add(c,'div',title,'eyebrow');add(c,'div',value,'mono');return c}
function rational(r){return !r?'—':r.denominator==='1'?r.numerator:r.numerator+' / '+r.denominator}
function distribution(p,c,heading='All anomaly counts'){
  add(p,'h3',heading);
  const bar=add(p,'div','','bar');bar.setAttribute('aria-hidden','true');
  const total=count(c);
  for(const k of kinds){const seg=add(bar,'span','',k);seg.style.width=total?String((c[k]/total)*100)+'%':'0%'}
  for(const k of kinds){const t=tag(p,'');add(t,'i','','swatch '+k);add(t,'span',labels[k]+': '+c[k]);}
}
function list(){
  const p=$('streams');p.replaceChildren();
  const query=$('search').value.toLowerCase(),only=$('flagged').checked;
  function choice(s){
    const b=add(p,'button',s?label(s.stream):'All streams');
    b.setAttribute('aria-pressed',String(s===selection));
    if(s){add(b,'div',s.records+' records · '+count(s.counts)+' anomalies','sub')}
    b.onclick=()=>{selection=s;page=0;list();render()};
  }
  choice(null);
  for(const s of profiles){if(only&&!count(s.counts))continue;if(!key(s.stream).toLowerCase().includes(query))continue;choice(s)}
}
function table(p,head,rows){
  const scroll=add(p,'div','','scroll'),t=add(scroll,'table'),h=add(add(t,'thead'),'tr');
  for(const v of head)add(h,'th',v).scope='col';
  const body=add(t,'tbody');
  for(const row of rows){const tr=add(body,'tr');for(const v of row)add(tr,'td',String(v??'—'),'mono')}
}
function overview(p){
  if(!selection){
    distribution(p,data.counts);
    table(p,['Stream key','Records','Positive intervals','Min ticks','Max ticks','Mean ticks','Anomalies'],
     profiles.map(s=>[label(s.stream),s.records,s.positive_intervals,s.min_interval,s.max_interval,rational(s.mean_interval),count(s.counts)]));
    return;
  }
  distribution(p,selection.counts,'Stream anomaly counts');
  if(data.policy)add(p,'p','Contract: max gap '+(selection.max_gap??'not checked')+' ticks · expected period '+(selection.expected_period??'not set')+' ticks.','sub');
  const c=add(p,'div','','cols');
  card(c,'Records',String(selection.records));
  card(c,'Positive intervals',String(selection.positive_intervals));
  card(c,'Min interval · ticks',selection.min_interval??'—');
  card(c,'Max interval · ticks',selection.max_interval??'—');
  card(c,'Mean interval · ticks',rational(selection.mean_interval));
  card(c,'Variance · ticks²',rational(selection.variance_interval));
  card(c,'Mean absolute deviation from expected · ticks',rational(selection.mean_absolute_deviation_from_expected));
  add(p,'p','Means and variance are exact fractions, not rounded floating-point values.','sub');
}
function findings(p){
  const controls=add(p,'div','','row');const filter=add(controls,'select');
  filter.setAttribute('aria-label','Filter by anomaly type');
  for(const k of ['all',...kinds]){const op=add(filter,'option',k==='all'?'All types':labels[k]);op.value=k}
  filter.value=kindFilter;filter.onchange=()=>{kindFilter=filter.value;page=0;render()};
  const rows=data.findings.filter(f=>(!selection||key(f.stream)===key(selection.stream))&&(kindFilter==='all'||f.kind===kindFilter));
  const full=kindFilter==='all'?count(selection?.counts||data.counts):(selection?.counts||data.counts)[kindFilter];
  add(p,'p',rows.length+' retained of '+full+' detected for this filter. '+(full>rows.length?'Omitted findings are not shown.':'No omitted findings in this filter.'),'sub');
  const last=Math.max(0,Math.ceil(rows.length/PAGE)-1);page=Math.min(page,last);
  const prev=add(controls,'button','Previous');prev.disabled=page===0;prev.onclick=()=>{page--;render()};
  const next=add(controls,'button','Next');next.disabled=page===last;next.onclick=()=>{page++;render()};
  add(controls,'span','Page '+(page+1)+' of '+(last+1),'sub');
  if(!rows.length){add(p,'p','No retained findings match the current selection.');return}
  table(p,['Stream','Kind','Records','Previous tick','Current tick','Delta ticks'],rows.slice(page*PAGE,(page+1)*PAGE)
     .map(f=>[label(f.stream),labels[f.kind],f.previous_record+' → '+f.record,f.previous,f.current,f.delta]));
}
function compare(p){
  if(!baseline){add(p,'p','No baseline supplied.');return}
  add(p,'p','Exact stream keys; comparison does not align individual records or synchronize clocks. Counts use the complete audit, not the retained samples.','sub');
  const rows=comparison.filter(c=>(!selection||key(c.stream)===key(selection.stream))&&key(c.stream).toLowerCase().includes($('search').value.toLowerCase()));
  table(p,['Stream','Presence','Baseline records','Current records','Baseline B / D / G','Current B / D / G','Baseline finding rate','Current finding rate','Rate change'],rows.map(c=>[
    label(c.stream),c.status,c.baseline_records,c.current_records,c.baseline_counts?kinds.map(k=>c.baseline_counts[k]).join(' / '):'—',c.current_counts?kinds.map(k=>c.current_counts[k]).join(' / '):'—',rational(c.baseline_finding_rate),rational(c.current_finding_rate),rational(c.finding_rate_delta)]));
  add(p,'p','B = Backward · D = Duplicate · G = Gap. Rates divide findings by adjacent intervals. Exact fractions.','sub');
}
function quality(p){
  if(!data.policy){add(p,'p','No policy supplied.');return;}
  const policy=data.policy;
  add(p,'p',policy.passed?'Policy gates passed.':policy.violations+' policy violations (including not evaluable).');
  if(baseline?.policy)add(p,'p','Baseline policy violations: '+baseline.policy.violations,'sub');
  add(p,'p','Checks use full counts; raw timestamp anomalies remain visible. Missing and unexpected streams are included.','sub');
  const rows=policy.checks.filter(c=>(!selection||key(c.stream)===key(selection.stream))&&key(c.stream).toLowerCase().includes($('search').value.toLowerCase()));
  table(p,['Stream','Check','Status','Observed','Limit'],rows.map(c=>[
    label(c.stream),c.check,c.status,c.observed===null?'—':typeof c.observed==='object'?rational(c.observed):c.observed,c.limit]));
}
function render(){
  const p=$('detail');p.replaceChildren();
  for(const id of ['overview','findings','compare','policy'])$(id).setAttribute('aria-pressed',String(id===mode));
  add(p,'h2',selection?label(selection.stream):'All streams');
  if(mode==='overview')overview(p);
  else if(mode==='findings')findings(p);
  else if(mode==='compare')compare(p);
  else quality(p);
}
$('settings').textContent='Timestamp: '+data.timestamp+' · Group: '+label(data.group)+' · '+(data.policy?'Per-stream policy':'Max gap: '+(data.max_gap??'not checked')+' · Expected period: '+(data.expected_period??'not set'))+' · ticks as supplied';
for(const [title,val] of [['Records',data.records],['Streams',data.streams],['Backward',data.counts.backward],['Duplicates',data.counts.duplicate],['Gaps',data.counts.gap]]){
 const c=add($('metrics'),'div','','panel metric');add(c,'span',title,'eyebrow');add(c,'b',String(val));}
$('notice').textContent='Evidence sample: '+data.findings.length+' retained · '+data.omitted+' omitted. All anomaly counts include omitted findings.';
$('notice').classList.toggle('warning',data.omitted>0);
$('search').oninput=()=>{list();if(mode==='compare'||mode==='policy')render()};$('flagged').onchange=list;
for(const id of ['overview','findings','compare','policy'])$(id).onclick=()=>{mode=id;page=0;render()};
$('compare').disabled=!baseline;$('policy').disabled=!data.policy;list();render();
</script></html>'''

MAX_REPORT_BYTES = 32 * 1024 * 1024


def render_report(report):
    """Build an offline HTML report with escaped, inert source data."""
    if report.get("version") != 2 or "profiles" not in report:
        raise ValueError("HTML report requires profiled version 2 data")
    payload = json.dumps(report, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    if len(payload) > MAX_REPORT_BYTES:
        raise ValueError("HTML report exceeds 32 MiB data limit; narrow the input")
    return _TEMPLATE.replace("__BUNDLE__", payload)


def write_report(report, destination):
    """Write only to a new file; never replace an existing file."""
    html = render_report(report)
    # Exclusive creation also guards an existing symlink or input path.
    target = Path(destination)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
        file.write(html)
