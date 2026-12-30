import readFleet from './read_fleet.cjs';
import {mockGoogle} from './fixtures/mock_google_scene.mjs';
import {Window} from 'happy-dom';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../static/',import.meta.url)),w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const paints=[],ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}}),stroke(){paints.push(this.strokeStyle)},fill(){paints.push(this.fillStyle)}},{get:(o,k)=>o[k]||(()=>{})});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
const fixture=JSON.parse(fs.readFileSync(new URL('ui_fixture.json',import.meta.url)));fixture.trains=readFleet();for(const t of Object.values(fixture.trains)){t.name=t.model+'・'+t.cars+' 節編組';t.vmax=t.operating_max_kmh;t.accel=t.acceleration_mps2;t.brake=t.service_brake_mps2;t.emergency=t.emergency_brake_mps2;t.lateral=t.curve.comfort_lateral_mps2;}w.fetch=async url=>({ok:true,json:async()=>url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')?structuredClone(fixture.state):{profile:[],length:0}});
const context=vm.createContext(w),run=code=>vm.runInContext(code,context),el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
for(const file of ['geometry.js','station_layout.js','track_network.js','connection_guidance.js','scenery.js','track_plan.js','google_scene.js','app.js','elevation.js','editor.js','connection_guidance_editor.js','station_scene_editor.js','track_layout_editor.js','track_plan_view.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
await w.init();run('currentTab="editor";fillEditor()');let count=0;const check=(name,fn)=>{fn();console.log('PASS '+name);count++};
function change(node,value){if(node.type==='checkbox')node.checked=value;else node.value=value;node.dispatchEvent(new w.Event('change',{bubbles:true}));}

run("mutate(()=>{draft.segments=[{length:6000,radius:0,mode:'ground'}];draft.stations=[{name:'雙向島式',center:3000,platform:240,arrival:300,dwell:20,station_scene:RailStationLayout.ensure(RailStationLayout.preset('island'))}];draft.track_layout={count:3,spacing_m:15,forward_track:'L1',backward_track:'L3'};draft.track_crossovers=[];const c=draft.stations[0].station_scene;c.mainline_connections.transition_m=400;c.mainline_connections.track_links={T0:{start:'L1',end:'L1'},T1:{start:'L3',end:'L3'}};c.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};c.active_tracks={forward:'random',backward:'random'}})");
const auto=()=>Array.from(w.document.querySelectorAll('[data-auto-crossover]')),field=key=>auto()[0].querySelector('[data-key="'+key+'"]'),overrides=()=>snapshot().stations[0].station_scene.mainline_connections.crossover_overrides;
check('both station ends appear as editable double crossovers',()=>{assert.equal(auto().length,2);assert.ok(auto().every(tr=>tr.textContent.includes('雙向島式')));assert.ok(auto().every(tr=>tr.querySelector('[data-key="double"]').checked));assert.ok(el('trackCrossoverPage').textContent.includes('自動 2 組'));});
const key=run('getEditorTrackPlan().scene.autoCrossovers[0].key');
change(field('s'),'2460');change(field('length_m'),'120');change(field('to_track'),'L2');change(field('double'),false);
check('automatic position length endpoints and double flag persist independently',()=>assert.deepEqual(overrides()[key],{disabled:false,s:2460,length_m:120,from_track:'L1',to_track:'L2',double:false}));
el('undoEdit').click();check('automatic edits support undo redo',()=>{assert.equal(overrides()[key].double,true);el('redoEdit').click();assert.equal(overrides()[key].double,false)});
const edited=JSON.parse(JSON.stringify(overrides()[key]));auto()[0].querySelector('[data-delete-cross]').click();
check('delete stores a tombstone and removes the generated geometry',()=>{assert.deepEqual(overrides()[key],{disabled:true});assert.equal(auto().length,1);run('invalidateTrackPlan();renderTrackLayoutEditor();invalidateTrackPlan();renderTrackLayoutEditor()');assert.equal(auto().length,1);assert.equal(run('getEditorTrackPlan().scene.deletedAutoCrossovers.length'),1);assert.equal(el('stationScenePlan').querySelector('[data-scene-crossover="'+key+'"]'),null)});
el('undoEdit').click();check('undo deletion restores the edited path rather than its defaults',()=>{assert.deepEqual(overrides()[key],edited);assert.equal(auto().length,2)});
auto()[0].querySelector('[data-delete-cross]').click();
run('window.savedRoute=null;download=(name,text)=>{window.savedRoute={name,text}}');el('save').click();const saved=JSON.parse(w.savedRoute.text);
await el('load').onchange({target:{files:[new w.File([JSON.stringify(saved)],'automatic.json',{type:'application/json'})],value:'automatic.json'}});
check('deletion survives JSON export import and new scene creation',()=>{assert.deepEqual(overrides()[key],{disabled:true});assert.equal(auto().length,1);assert.equal(run('getEditorTrackPlan().scene.autoCrossovers.length'),1)});
el('trackResetAutoCrossovers').click();check('restore automatic settings recreates deleted rows',()=>{assert.equal(overrides(),undefined);assert.equal(auto().length,2)});
auto()[0].querySelector('[data-use-cross-recommendation]').click();
check('vehicle recommendation relocates the whole crossover outside its platform end',()=>{const r=overrides()[key];assert.ok(r.length_m>=160);assert.ok(r.s+r.length_m<=2880);assert.deepEqual(JSON.parse(run('JSON.stringify(RailTrackNetwork.issues(draft))')),[])});
auto()[0].querySelector('[data-restore-cross]').click();check('one row can return to its derived defaults',()=>assert.equal(overrides()[key],undefined));
const original=Number(field('s').value);change(field('s'),'-1');check('invalid numeric edits leave automatic data intact',()=>assert.equal(Number(field('s').value),original));
el('toggleActualTracks').click();run('offlineRef={lat:+draft.lat,lon:+draft.lon,projection_lat:draft.projection_lat};view={w:900,h:500,cx:0,cy:2800,scale:12}');el('editOverlay').getBoundingClientRect=()=>({left:0,top:0,width:900,height:500});el('trackPickCrossover').click();const rail=JSON.parse(run('JSON.stringify(projectMap(getEditorTrackPlan().world(2800,getEditorTrackPlan().scene.physicalRailPosition("L2",2800).offset)))'));el('editOverlay').dispatchEvent(new w.PointerEvent('pointerdown',{bubbles:true,button:0,clientX:rail.x,clientY:rail.y,pointerId:93}));check('map picking follows the actual widened bypass track',()=>assert.ok(Math.abs(Number(el('crossoverStart').value)-2800)<.2));el('toggleActualTracks').click();
// Snapshot commands at the same chainage must not restart camera interpolation.
run('state={...state,s:100,paused:false,done:false,session_id:"camera-test"};serviceRevision++');assert.equal(run('scenePosition(1000)'),100);
run('state={...state,s:101}');assert.equal(run('scenePosition(1100)'),100);assert.equal(run('scenePosition(1140)'),100.5);
run('state={...state}');check('same-position snapshots do not restart camera easing',()=>assert.equal(run('scenePosition(1160)'),100.75));
run('state={...state,paused:true}');check('pause snaps to authoritative position',()=>assert.equal(run('scenePosition(1161)'),101));
run('state={...state,paused:false,s:102}');run('scenePosition(1200)');assert.equal(run('scenePosition(1240)'),101.5);
run('state={...state,s:500}');check('teleports and new services reset interpolation',()=>{assert.equal(run('scenePosition(1250)'),500);run('state={...state,s:12,session_id:"new-service"}');assert.equal(run('scenePosition(1260)'),12)});
run('route={...draft,segments:[{length:3000,radius:1200,mode:"ground"},{length:3000,radius:1200,mode:"ground"}]};profile=RailGeometry.profile(route);state={...state,s:250,paused:false,done:false,service_stations:[],session_id:"cesium-test"};serviceRevision++;currentTab="drive";renderSettings.fps=0;lastRenderTime=-Infinity');
const google = mockGoogle(w);
await el('realBtn').onclick();
run('render(2000)');const yaw1=google.lastPose.orientation.heading;run('state={...state,s:251};render(2080);render(2120)');const yaw2=google.lastPose.orientation.heading;
check('3D real view uses interpolated route pose and continuous heading',()=>{assert.ok(yaw2>yaw1);assert.ok(Math.abs((yaw2-yaw1)-.5/1200)<1e-8);assert.ok(Number.isFinite(google.lastPose.destination.lon));assert.ok(Number.isFinite(google.lastPose.destination.lat))});
console.log(count+' automatic-crossover and camera UI checks passed');await new Promise(r=>setImmediate(r));await w.happyDOM.close();

