// Run with Node and jsdom 26 installed: node --test test_report.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const {JSDOM,VirtualConsole}=require('jsdom');

test('real CLI HTML: select stream, filter findings, compare, preserve exact ticks', ()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'streamtick-ui-'));
 try {
  const output=path.join(tmp,'report.html');
  const baseline=path.join(tmp,'baseline.csv');
  fs.writeFileSync(baseline,'topic,timestamp_ns\nimu,0\nimu,1\nold,4\nold,5\n');
  const run=spawnSync(process.env.PYTHON||'python3',
    ['streamtick.py','example.csv','--max-gap','10000000','--limit','2','--baseline',baseline,'--report',output],
    {cwd:__dirname,encoding:'utf8',env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}});
  assert.equal(run.status,1,run.stderr);
  const errors=[];
  const virtualConsole=new VirtualConsole();
  virtualConsole.on('jsdomError',e=>errors.push(e));
  const dom=new JSDOM(fs.readFileSync(output,'utf8'),{runScripts:'dangerously',virtualConsole});
  const doc=dom.window.document,$=id=>doc.getElementById(id);
  assert.match($('notice').textContent,/2 retained · 1 omitted/);
  const stream=$('streams').querySelectorAll('button')[1];
  stream.click();
  assert.match($('detail').textContent,/22500000/);
  $('findings').click();
  assert.match($('detail').textContent,/1 retained of 2 detected/);
  assert.match($('detail').textContent,/1800000000005000001/);
  const filter=$('detail').querySelector('select');
  filter.value='gap';filter.dispatchEvent(new dom.window.Event('change'));
  assert.match($('detail').textContent,/0 retained of 1 detected/);
  $('streams').querySelector('button').click();
  $('compare').click();
  assert.match($('detail').textContent,/removed/);
  assert.match($('detail').textContent,/added/);
  $('search').value='old';$('search').dispatchEvent(new dom.window.Event('input'));
  assert.match($('detail').textContent,/removed/);
  assert.doesNotMatch($('detail').textContent,/matched/);
  assert.equal(errors.length,0);
  dom.window.close();
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
});
test('quality gate view: missing contracts, policy counts, baseline and scope',()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'streamtick-policy-'));
 try{
  const html=path.join(tmp,'report.html');
  const policy=JSON.parse(fs.readFileSync(path.join(__dirname,'timing-policy.json'),'utf8'));
  policy.streams.push({stream:['R1','lidar'],required:true});
  const json=path.join(tmp,'policy.json');fs.writeFileSync(json,JSON.stringify(policy));
  const run=spawnSync(process.env.PYTHON||'python3',
    ['streamtick.py','example.csv','--policy',json,'--baseline','baseline.csv','--report',html],
    {cwd:__dirname,encoding:'utf8',env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}});
  assert.equal(run.status,1,run.stderr);
  const dom=new JSDOM(fs.readFileSync(html,'utf8'),{runScripts:'dangerously'});
  const doc=dom.window.document,$=id=>doc.getElementById(id);
  assert.match($('settings').textContent,/Per-stream policy/);
  $('policy').click();
  assert.match($('detail').textContent,/6 policy violations/);
  assert.match($('detail').textContent,/Baseline policy violations: 1/);
  assert.match($('detail').textContent,/lidar/);
  $('search').value='lidar';$('search').dispatchEvent(new dom.window.Event('input'));
  assert.match($('detail').textContent,/missing/);
  assert.doesNotMatch($('detail').textContent,/max_backward/);
  dom.window.close();
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
});
