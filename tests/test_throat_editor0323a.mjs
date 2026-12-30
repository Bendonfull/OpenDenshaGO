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

const demo=JSON.parse(fs.readFileSync(new URL('../routes/example/軌道與銜接/軌道標示一致.json',import.meta.url)));
run('draft='+JSON.stringify(demo)+';editorAccepted();fillEditor()');change(el('stationSceneStation'),'0');
const order=end=>w.document.querySelector('[data-connection="'+end+'_order"]'),side=(id,end)=>w.document.querySelector('[data-ramp-side="'+id+'"][data-link-end="'+end+'"]');
change(order('start'),'height_first');change(order('end'),'lateral_first');change(side('T0','start'),'left');change(side('T0','end'),'right');
check('both approach orders and branch directions are independent',()=>{const c=snapshot().stations[0].station_scene.mainline_connections;assert.equal(c.start_order,'height_first');assert.equal(c.end_order,'lateral_first');assert.equal(c.track_links.T0.start_side,'left');assert.equal(c.track_links.T0.end_side,'right');assert.equal(side('T0','start').value,'left')});
const before=snapshot();el('undoEdit').click();el('redoEdit').click();check('new approach choices support undo redo',()=>assert.deepEqual(snapshot(),before));
w.document.querySelector('[data-nearest-station-links]').click();check('nearest-mainline action preserves chosen left right directions and operation order',()=>{const c=snapshot().stations[0].station_scene.mainline_connections;assert.equal(c.track_links.T0.start_side,'left');assert.equal(c.track_links.T0.end_side,'right');assert.equal(c.start_order,'height_first')});
check('preview contains finite geometry and remains inside the chosen horizontal envelope',()=>{assert.ok(!el('stationScenePlan').innerHTML.includes('NaN'));for(const node of el('stationScenePlan').querySelectorAll('path[data-plan-rail]')){const n=node.getAttribute('d').match(/-?\d+(?:\.\d+)?/g).map(Number);assert.ok(n.every(Number.isFinite));for(let i=0;i<n.length;i+=2)assert.ok(n[i]>=0&&n[i]<=900)}});
run('window.savedRoute=null;download=(name,text)=>{window.savedRoute={name,text}}');el('save').click();const saved=JSON.parse(w.savedRoute.text);await el('load').onchange({target:{files:[new w.File([JSON.stringify(saved)],'ordered.json',{type:'application/json'})],value:'ordered.json'}});
check('JSON export and reload preserve the new approach configuration',()=>assert.deepEqual(snapshot().stations[0].station_scene.mainline_connections,saved.stations[0].station_scene.mainline_connections));
run('state.target={...state.target,operational_delay_seconds:60};state.schedule+=60;classicMode=true;update()');
check('adjusted arrival target is visible in classic mode',()=>assert.equal(el('scheduleLabel').textContent,'調整後抵達'));
run('state.service_start_time=28800;state.service_stations=[{name:"調整站",arrival:120,scheduled_arrival:120,operational_arrival:180,operational_delay_seconds:60,stop_enabled:true}];state.results=[];renderServiceSchedule()');
check('classic timetable distinguishes adjusted target from original time',()=>{const text=el('serviceSchedule').textContent;assert.ok(text.includes('調整後'));assert.ok(text.includes('08:03:00'));assert.ok(text.includes('原定 08:02:00'));});
console.log(`${count} ordered-throat editor checks passed`);await new Promise(r=>setImmediate(r));await w.happyDOM.close();
