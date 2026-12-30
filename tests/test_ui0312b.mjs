import {Window} from 'happy-dom';
import {fileURLToPath} from 'node:url';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync} from 'node:child_process';
const root=fileURLToPath(new URL('../static/',import.meta.url)),w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
// Deliver the page-ready event explicitly so initialization is checked once.
const bootListeners=new Set(),nativeAdd=w.addEventListener.bind(w),nativeRemove=w.removeEventListener.bind(w);
w.addEventListener=(type,fn,options)=>type==='DOMContentLoaded'?bootListeners.add(fn):nativeAdd(type,fn,options);
w.removeEventListener=(type,fn,options)=>type==='DOMContentLoaded'?bootListeners.delete(fn):nativeRemove(type,fn,options);
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})}, {get:(o,k)=>o[k]||(()=>{})});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};w.requestAnimationFrame=()=>0;w.setTimeout=(fn,ms=0)=>[80,6500,1000].includes(ms)?0:setTimeout(fn,Math.min(ms,5));w.clearTimeout=clearTimeout;w.setInterval=setInterval;w.clearInterval=clearInterval;w.confirm=()=>true;
class Param{constructor(v=0){this.value=v}setValueAtTime(v){this.value=v}setTargetAtTime(v){assert.ok(Number.isFinite(v));this.value=v}exponentialRampToValueAtTime(v){this.value=v}}
class AudioNode{constructor(){this.gain=new Param(1);this.frequency=new Param(440);this.playbackRate=new Param(1);this.started=false;this.stopped=false}connect(n){return n}disconnect(){}start(){this.started=true}stop(time){if(time!=null){this.endAt=time;return}this.stopped=true;this.onended?.()}}
class Context{constructor(){this.sampleRate=100;this.currentTime=0;this.state='suspended';this.destination=new AudioNode()}createGain(){return new AudioNode()}createOscillator(){return new AudioNode()}createBiquadFilter(){return new AudioNode()}createBufferSource(){return new AudioNode()}createBuffer(channels,length){return {getChannelData:()=>new Float32Array(length)}}resume(){this.state='running';return Promise.resolve()}decodeAudioData(){return Promise.resolve({sample:true})}}
w.AudioContext=Context;let speech=[],cancelled=0;w.SpeechSynthesisUtterance=function(text){this.text=text};w.speechSynthesis={getVoices:()=>[{lang:'zh-TW'},{lang:'ja-JP'},{lang:'en-US'}],speak:s=>speech.push(s),cancel:()=>cancelled++};
const fixture=JSON.parse(execFileSync('python',['-c',`import json,sys
sys.path.insert(0,'tests')
from test_v031 import route
from engine import create_game,TRAINS
r=route();g=create_game(r)
print(json.dumps(dict(route=g.route.data,state=g.state(),trains=TRAINS,profile=g.route.profile())))`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8'}));fixture.state.session_id='test-service';fixture.state.event_seq=0;fixture.state.announcements={};
let batch={session_id:'test-service',seq:0,events:[]},missingSample=false,initRequests=0;
w.fetch=async(url,options)=>{if(url.endsWith('/init'))initRequests++;return {ok:!missingSample,json:async()=>url.includes('/events?')?structuredClone(batch):url.endsWith('profiles.json')?{metro:{base:90,harmonic:2}}:url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')||url.endsWith('/mode')?structuredClone(fixture.state):{profile:[],length:0},arrayBuffer:async()=>new ArrayBuffer(4)}};
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js','event_editor.js','safety.js','environment.js','environment_ranges.js','visibility.js','loading.js','sidebar_layout.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
const boot=Promise.all([...bootListeners].map(fn=>fn.call(w,new w.Event('DOMContentLoaded'))));assert.equal(w.RailLoading.busy,true);await boot;
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
check('page initialization runs once inside loading and restores interaction',()=>{assert.equal(initRequests,1);assert.equal(w.RailLoading.busy,false);assert.equal(w.document.getElementById('loadingOverlay').hidden,true);});
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));


const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const settled=async()=>{for(let i=0;i<200&&w.RailLoading.busy;i++)await sleep(10);assert.equal(w.RailLoading.busy,false,'loading must settle');};
const defaults=[['safetyPanel','drivingAssist','drivingMapPanel','activeIncidents'],['environmentPanel','operationPanel','waysidePanel','trainPanel','performancePanel','audioPanel','eventLogPanel']];
const snap=()=>JSON.parse(JSON.stringify(w.RailSidebar.snapshot()));
check('sidebar default columns exactly match requested panel order',()=>{assert.deepEqual(snap(),defaults);assert.equal(w.document.querySelectorAll('.panelDragHandle').length,11);});
const originalConfirm=el('safetyConfirm'),handle=el('safetyPanel').querySelector('.panelDragHandle'),wasOpen=el('safetyPanel').open;
handle.click();check('drag handle does not toggle the panel',()=>assert.equal(el('safetyPanel').open,wasOpen));
handle.dispatchEvent(new w.Event('dragstart',{bubbles:true}));const over=new w.Event('dragover',{bubbles:true,cancelable:true});Object.defineProperty(over,'clientY',{value:99999});el('sidebarOuter').dispatchEvent(over);el('sidebarOuter').dispatchEvent(new w.Event('drop',{bubbles:true,cancelable:true}));
check('drag moves a panel across columns and preserves its existing controls',()=>{assert.equal(snap()[1].at(-1),'safetyPanel');assert.equal(el('safetyConfirm'),originalConfirm);assert.equal(el('safetyPanel').open,wasOpen);assert.ok(w.localStorage.getItem('rail-sidebar-layout-v1').includes('safetyPanel'));});
handle.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));check('keyboard can move the same panel between columns',()=>assert.ok(snap()[0].includes('safetyPanel')));
el('resetSidebarLayout').click();check('reset restores exactly the requested default order',()=>{assert.deepEqual(snap(),defaults);assert.equal(w.localStorage.getItem('rail-sidebar-layout-v1'),null);});
// Fresh page restoration: run the panel controller on a new document.
const fresh=new Window({settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});fresh.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));fresh.$=id=>fresh.document.getElementById(id);fresh.localStorage.setItem('rail-sidebar-layout-v1',JSON.stringify({version:1,columns:[['activeIncidents','safetyPanel','safetyPanel','unknown'],['drivingAssist']]}));vm.runInContext(fs.readFileSync(root+'sidebar_layout.js','utf8'),vm.createContext(fresh));
check('saved placement restores safely without duplicate or missing panels',()=>{const cols=JSON.parse(JSON.stringify(fresh.RailSidebar.snapshot()));assert.equal(cols[0][0],'activeIncidents');assert.equal(cols[1][0],'drivingAssist');assert.equal(new Set(cols.flat()).size,11);});await fresh.happyDOM.close();
let release;const gate=new Promise(r=>release=r),operation=w.RailLoading.run('測試長運算',async()=>{await gate;return 42;},{key:'test-gate'});await sleep(130);
check('loading dims the screen and shows bounded estimated progress and remaining time',()=>{assert.equal(el('loadingOverlay').hidden,false);assert.ok(w.document.body.classList.contains('app-is-loading'));const percent=Number(el('loadingProgress').getAttribute('aria-valuenow'));assert.ok(percent>0&&percent<100);assert.match(el('loadingEta').textContent,/預估剩餘 \d\d:\d\d/);});
let leaked=false;const keyboard=e=>{if(e.key==='w')leaked=true;};w.document.addEventListener('keydown',keyboard);w.document.body.dispatchEvent(new w.KeyboardEvent('keydown',{key:'w',bubbles:true,cancelable:true}));check('loading blocks driving shortcuts',()=>assert.equal(leaked,false));w.document.removeEventListener('keydown',keyboard);
release();assert.equal(await operation,42);check('only completed operations reach 100 percent and restore interaction',()=>{assert.equal(el('loadingProgress').getAttribute('aria-valuenow'),'100');assert.equal(el('loadingOverlay').hidden,true);assert.equal(w.RailLoading.busy,false);assert.ok(!w.document.body.classList.contains('app-is-loading'));});
let childRelease;const child=new Promise(r=>childRelease=r),nested=w.RailLoading.run('草稿與預覽',()=>{void w.RailLoading.request('preview',{route:fixture.route},()=>child);});await sleep(25);check('outer loading waits for background draft preview requests',()=>assert.equal(w.RailLoading.busy,true));childRelease({ok:true});await nested;
await assert.rejects(w.RailLoading.run('錯誤測試',()=>w.RailLoading.request('preview',{},async()=>{throw Error('預覽失敗')})),/預覽失敗/);
check('request errors remove the overlay and restore controls',()=>{assert.equal(w.RailLoading.busy,false);assert.equal(el('loadingOverlay').hidden,true);});
let terminated=0;w.Worker=class{postMessage(text){let result;const self={postMessage:x=>result=x};vm.runInNewContext(fs.readFileSync(root+'json_worker.js','utf8'),{self,JSON});self.onmessage({data:text});setTimeout(()=>this.onmessage({data:result}),0);}terminate(){terminated++;}};
const parsed=await w.RailLoading.run('解析 JSON',()=>w.RailLoading.readJSON({text:async()=>JSON.stringify({name:'測試',segments:[]})}));assert.equal(parsed.name,'測試');await assert.rejects(w.RailLoading.run('解析錯誤 JSON',()=>w.RailLoading.readJSON({text:async()=>'{broken'})),/JSON 解析失敗/);
check('JSON worker succeeds and reports parse errors without hanging',()=>{assert.equal(terminated,2);assert.equal(w.RailLoading.busy,false);});
const oldFetch=w.fetch,requests=[];w.fetch=async(url,options)=>{if(!url.endsWith('/load'))return oldFetch(url,options);const body=JSON.parse(options.body);requests.push(body);await sleep(15);const result=structuredClone(fixture);result.state.service_direction=body.direction||'forward';return{ok:true,json:async()=>result};};
for(const id of ['apply','startFromStation','reverseService','restart']){const p=el(id).onclick();assert.equal(w.RailLoading.busy,true);await p;await settled();}
check('apply start station reverse direction and restart all use loading and retain correct request data',()=>{assert.equal(requests.length,4);assert.ok('start_station' in requests[1]);assert.equal(requests[2].direction,'backward');assert.equal(el('loadingOverlay').hidden,true);});
run('currentTab="editor";fillEditor()');el('global_limit').value='65';el('global_limit').dispatchEvent(new w.Event('change',{bubbles:true}));assert.equal(w.RailLoading.busy,false);await settled();
check('draft inputs commit without a modal while the preview runs',()=>{assert.equal(snapshot().global_limit,65);assert.equal(el('loadingOverlay').hidden,true);});
el('envVisibilityMode').value='custom';el('envVisibilityMode').dispatchEvent(new w.Event('change',{bubbles:true}));el('envVisibility_fog_min_m').value='100';el('envVisibility_fog_min_m').dispatchEvent(new w.Event('change',{bubbles:true}));
check('unsaved setting inputs stay editable without blocking their save button',()=>assert.equal(w.RailLoading.busy,false));
const file={size:100,text:async()=>JSON.stringify(fixture.route)};Object.defineProperty(el('load'),'files',{configurable:true,value:[file]});await el('load').onchange({target:el('load')});await settled();
check('JSON import keeps loading through parse validation and editor application',()=>{assert.equal(snapshot().name,fixture.route.name);assert.equal(el('loadingOverlay').hidden,true);});
console.log(`${count} v0.3.1.2b loading and sidebar checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();await settled();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
