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
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of [...fs.readFileSync(root+'index.html','utf8').matchAll(/<script src="([^"?]+)\?v=[^"]+"/g)].map(m=>m[1]))vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
const boot=Promise.all([...bootListeners].map(fn=>fn.call(w,new w.Event('DOMContentLoaded'))));assert.equal(w.RailLoading.busy,true);await boot;
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
check('page initialization runs once inside loading and restores interaction',()=>{assert.equal(initRequests,1);assert.equal(w.RailLoading.busy,false);assert.equal(w.document.getElementById('loadingOverlay').hidden,true);});
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));

const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function settled(){for(let i=0;i<200&&w.RailLoading.busy;i++)await sleep(5);assert.equal(w.RailLoading.busy,false);}
run('currentTab="editor";fillEditor()');
let calls=[],statuses=[],statusGate=null,tokenSerial=0,routeForJob=null;
const baseFetch=w.fetch;
function resultFor(data){
 const route=structuredClone(data),length=route.segments.reduce((n,s)=>n+s.length,0);
 route.terrain=[[0,130],[length,132]];route.terrain_original=structuredClone(route.terrain);
 route.terrain_source={type:'GSI_DEM_ZIP',filename:'test.zip'};delete route.terrain_processing;
 return {route,metadata:{candidate_files:2,xml_tiles:2,used_tiles:1},count:2,
  stats:{min_z:130,max_z:132,max_grade_pct:.2},warnings:[]};
}
w.fetch=async(url,options)=>{
 if(!url.includes('/gsi-'))return baseFetch(url,options);
 calls.push({url,options});
 const data=options?.headers?.['Content-Type']==='application/json'?JSON.parse(options.body):null;
 if(url.endsWith('/gsi-preview')||url.endsWith('/gsi-start')){
  routeForJob=data.route;return {ok:true,json:async()=>({token:'test-'+(++tokenSerial)})};
 }
 if(url.includes('/gsi-upload/'))return {ok:true,json:async()=>({token:'test-'+tokenSerial})};
 if(url.endsWith('/gsi-cancel'))return {ok:true,json:async()=>({state:'cancelled'})};
 if(url.includes('/gsi-status/')){
  if(statusGate)await statusGate;
  const next=statuses.shift()||{state:'done',progress:{total:2,covered:2,xml_tiles:2,used_tiles:1},result:resultFor(routeForJob)};
  return {ok:true,json:async()=>next};
 }
 throw Error('Unexpected request '+url);
};
const baseline=snapshot();el('gsiPath').value='';await el('gsiPreview').onclick();
check('missing source is explained without changing the draft or creating a job',()=>{assert.equal(calls.length,0);assert.deepEqual(snapshot(),baseline);assert.match(el('processingStatus').textContent,/完整路徑/);});
el('gsiPath').value='G:\\OpenDenshaGO\\terrain';let release;
statusGate=new Promise(r=>release=r);statuses=[{state:'running',progress:{stage:'sample',total:2,covered:1,xml_tiles:1,used_tiles:1,current:'test.xml'}}];
const pending=el('gsiPreview').onclick();await sleep(10);
check('path import locks conflicting processing controls but leaves scoped cancel available',()=>{assert.equal(run('processingBusy'),true);assert.equal(el('gsiPreview').disabled,true);assert.equal(el('dtmFile').disabled,true);assert.equal(el('gsiCancel').disabled,false);assert.equal(el('gsiProgressPanel').hidden,false);assert.equal(el('loadingOverlay').hidden,true);assert.deepEqual(snapshot(),baseline);});
release();statusGate=null;await pending;
check('completed ZIP import is only a preview with controls restored',()=>{assert.deepEqual(snapshot(),baseline);assert.equal(run('processingBusy'),false);assert.equal(el('processingReview').hidden,false);assert.match(el('processingSummary').textContent,/GSI ZIP/);assert.equal(el('gsiProgressPanel').hidden,true);assert.equal(el('gsiPreview').disabled,false);});
check('path requests preserve shared sample settings and do not apply GeoTIFF CRS overrides',()=>{const request=JSON.parse(calls.find(c=>c.url.endsWith('/gsi-preview')).options.body);assert.equal(request.path,'G:\\OpenDenshaGO\\terrain');assert.equal(request.spacing,25);assert.equal(request.method,'bilinear');assert.equal(request.crs_override,undefined);assert.equal(request.gap_fill_max_m,300);});
await el('applyProcessing').onclick();await settled();
const applied=snapshot();
check('applying keeps route geometry and stores both current and original GSI terrain',()=>{assert.equal(applied.terrain_source.type,'GSI_DEM_ZIP');assert.equal(applied.terrain[0][1],130);assert.deepEqual(applied.terrain,applied.terrain_original);assert.deepEqual(applied.segments,baseline.segments);assert.deepEqual(applied.stations,baseline.stations);});
run('window.savedRoute=null;download=(name,text)=>{window.savedRoute={name,text}}');el('save').onclick();
check('downloaded JSON includes version and reusable terrain without the source ZIP',()=>{const data=JSON.parse(w.savedRoute.text);assert.equal(data.version,'0.4.2.1');assert.equal(data.terrain_source.type,'GSI_DEM_ZIP');assert.deepEqual(data.terrain,applied.terrain);assert.ok(w.savedRoute.name.endsWith('.json'));});
el('undoEdit').onclick();await settled();check('GSI terrain application can be undone',()=>assert.deepEqual(snapshot().terrain,baseline.terrain));
el('redoEdit').onclick();await settled();check('redo restores GSI terrain and source metadata',()=>assert.equal(snapshot().terrain_source.type,'GSI_DEM_ZIP'));
const beforeError=snapshot();statuses=[{state:'error',progress:{stage:'sample',total:10,covered:4},error:'ZIP 高程未完整覆蓋路線：6／10 點缺值，首批里程 100 m'}];
await el('gsiPreview').onclick();
check('coverage errors retain the draft and show missing mileages',()=>{assert.deepEqual(snapshot(),beforeError);assert.match(el('processingStatus').textContent,/100 m/);assert.equal(el('processingReview').hidden,true);assert.equal(run('processingBusy'),false);});
statusGate=new Promise(r=>release=r);const stale=el('gsiPreview').onclick();await sleep(10);run('draft.name="edited during GSI import"');release();statusGate=null;await stale;
check('editing the draft during a job invalidates its completed preview',()=>{assert.equal(snapshot().name,'edited during GSI import');assert.equal(el('processingReview').hidden,true);assert.match(el('processingStatus').textContent,/路線已變更/);});
const beforeUpload=snapshot(),file=new w.File(['PK\x03\x04synthetic'],'my_DEM.zip',{type:'application/zip'});
await el('gsiZipFile').onchange({target:{files:[file]}});
check('single ZIP selection uses binary upload and waits for a preview result',()=>{assert.ok(calls.some(c=>c.url.includes('/gsi-upload/')&&c.options.body===file));assert.deepEqual(snapshot(),beforeUpload);assert.equal(el('processingReview').hidden,false);assert.match(el('processingSummary').textContent,/my_DEM.zip/);});
el('cancelProcessing').onclick();check('discarding a preview keeps the existing terrain',()=>{assert.deepEqual(snapshot(),beforeUpload);assert.equal(el('processingReview').hidden,true);});
statusGate=new Promise(r=>release=r);const cancel=el('gsiPreview').onclick();await sleep(10);await el('gsiCancel').onclick();release();statusGate=null;await cancel;
check('cancelling a running import discards its result and restores the UI',()=>{assert.deepEqual(snapshot(),beforeUpload);assert.equal(el('processingReview').hidden,true);assert.equal(el('gsiProgressPanel').hidden,true);assert.equal(run('processingBusy'),false);assert.match(el('processingStatus').textContent,/已取消/);assert.ok(calls.some(c=>c.url.endsWith('/gsi-cancel')));});
check('version and all source cache keys are updated',()=>{const html=fs.readFileSync(root+'index.html','utf8');assert.match(html,/0\.4\.2\.1/);assert.ok(html.includes('processing.js?v=0.4.2.1'));assert.ok(!html.includes('?v=0.3.1.2e'));});
console.log(`${count} v0.3.2 GSI UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();await settled();await w.happyDOM.close();
