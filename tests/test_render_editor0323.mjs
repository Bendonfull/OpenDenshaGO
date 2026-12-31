import readFleet from './read_fleet.cjs';
import {Window} from 'happy-dom';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../static/',import.meta.url)),w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const paints=[],ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}}),stroke(){paints.push(this.strokeStyle)},fill(){paints.push(this.fillStyle)}},{get:(o,k)=>o[k]||(()=>{})});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
const fixture=JSON.parse(fs.readFileSync(new URL('ui_fixture.json',import.meta.url)));fixture.trains=readFleet();for(const t of Object.values(fixture.trains)){t.name=t.model+'・'+t.cars+' 節編組';t.vmax=t.operating_max_kmh;t.accel=t.acceleration_mps2;t.brake=t.service_brake_mps2;t.emergency=t.emergency_brake_mps2;t.lateral=t.curve.comfort_lateral_mps2;}w.fetch=async url=>({ok:true,json:async()=>url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')?structuredClone(fixture.state):{profile:[],length:0}});
const context=vm.createContext(w),run=code=>vm.runInContext(code,context),el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
for(const file of ['geometry.js','station_layout.js','track_network.js','connection_guidance.js','scenery.js','track_plan.js','app.js','elevation.js','editor.js','connection_guidance_editor.js','station_scene_editor.js','track_layout_editor.js','track_plan_view.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
await w.init();run('currentTab="editor";fillEditor()');let count=0;const check=(name,fn)=>{fn();console.log('PASS '+name);count++};
function change(node,value){if(node.type==='checkbox')node.checked=value;else node.value=value;node.dispatchEvent(new w.Event('change',{bubbles:true}));}

check('default scene renderer is WebGL with an automatic Canvas fallback',()=>{assert.equal(el('renderBackend').value,'auto');assert.equal(run('renderSettings.backend'),'auto')});
change(el('renderBackend'),'canvas');check('Canvas selection is saved locally without changing route JSON',()=>{const saved=JSON.parse(w.localStorage.getItem('rail-render'));assert.equal(saved.backend,'canvas');assert.equal(run('renderSettings.backend'),'canvas');assert.ok(!('backend' in snapshot()))});
change(el('renderBackend'),'auto');check('switching back enables WebGL preference and invalidates the paused-frame cache',()=>{assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).backend,'auto');assert.equal(run('idleFrame'),'')});
check('seven display titles keep the route names used by audio and saves',()=>{
 const names={e235:'JR山手線',jr223_2000:'JR京都˙琵琶湖˙湖西線',c341:'台北捷運板南線',e353:'JR富士回遊',toei5500:'都營地下鐵淺草線',krtc:'高雄捷運紅線'};
 let changed=0;
 for(const file of fs.readdirSync(root+'../routes').filter(f=>f.endsWith('.json'))){
  const line=JSON.parse(fs.readFileSync(root+'../routes/'+file,'utf8'));
  const display=run('routeTitle('+JSON.stringify(line.name)+')');
  assert.equal(display,names[line.recommended_train]??line.name);
  if(display!==line.name)changed++;
 }
 assert.equal(changed,6);assert.equal(run("routeTitle('台灣高鐵 南港至左營 簡化版')"),'台灣高鐵西部走廊（2027年3月14日終止）');assert.equal(run("routeTitle('自訂富士回遊')"),'自訂富士回遊');
});
check('GPU preference and render controls are local only',()=>{
 change(el('gpuPreference'),'low-power');change(el('renderAdaptive'),'off');change(el('renderAA'),'off');
 const saved=JSON.parse(w.localStorage.getItem('rail-render'));
 assert.equal(saved.power,'low-power');assert.equal(saved.adaptive,false);assert.equal(saved.antialias,false);
 change(el('renderBackend'),'canvas');assert.equal(el('gpuPreference').disabled,true);
 change(el('renderBackend'),'auto');assert.equal(el('gpuPreference').disabled,false);
 assert.ok(!('power' in snapshot()));
});
check('slow frames reduce decoration detail and stable frames restore it',()=>{
 run('detailControl.reset();renderSettings.quality="high";renderSettings.fps=60;for(let i=1;i<65;i++)detailControl.sample(i*34,24)');
 assert.equal(run('detailControl.quality()'),'performance');
 assert.equal(run('renderSettings.quality'),'high');
 run('for(let i=1;i<600;i++)detailControl.sample(64*34+i*16.67,7)');
 assert.equal(run('detailControl.quality()'),'high');
});
console.log(`${count} renderer preference checks passed`);await new Promise(r=>setImmediate(r));await w.happyDOM.close();
