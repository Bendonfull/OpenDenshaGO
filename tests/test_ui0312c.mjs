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
run('currentTab="editor";fillEditor()');
check('legacy initial percentage fills the fixed mode with passengers enabled',()=>{assert.equal(el('envInitialMode').value,'fixed');assert.equal(el('envInitialUnit').value,'percent');assert.equal(el('envInitialLoad').value,'100');assert.equal(el('envPassengerEnabled').checked,true);});
el('envInitialMode').value='range';el('envInitialMode').dispatchEvent(new w.Event('change'));el('envInitialUnit').value='count';el('envInitialUnit').dispatchEvent(new w.Event('change'));el('envInitialMin').value='50';el('envInitialMax').value='125';el('saveInitialPassengers').click();await settled();
check('range saves integer people and toggles visible bounds',()=>{assert.deepEqual(snapshot().environment.passengers.initial,{mode:'range',unit:'count',min:50,max:125});assert.equal(el('envInitialFixedField').hidden,true);assert.equal(el('envInitialMinField').hidden,false);assert.equal(el('envInitialMax').step,'1');});
const valid=snapshot();el('envInitialMin').value='200';el('envInitialMax').value='125';el('saveInitialPassengers').click();
check('inverted initial bounds leave the draft unchanged and explain the error',()=>{assert.deepEqual(snapshot(),valid);assert.match(el('environmentEditStatus').textContent,/MIN.*MAX/);});
el('envInitialMin').value='1.5';el('envInitialMax').value='125';el('saveInitialPassengers').click();
check('fractional people are rejected',()=>assert.deepEqual(snapshot(),valid));
el('envInitialUnit').value='percent';el('envInitialUnit').dispatchEvent(new w.Event('change'));el('envInitialMin').value='0.001';el('envInitialMax').value='56.78';el('saveInitialPassengers').click();
check('extra percentage decimals are rejected',()=>assert.deepEqual(snapshot(),valid));
el('envInitialMin').value='12.34';el('envInitialMax').value='56.78';el('saveInitialPassengers').click();await settled();
check('initial range retains hundredth-percent precision when saved and refilled',()=>{assert.deepEqual(snapshot().environment.passengers.initial,{mode:'range',unit:'percent',min:12.34,max:56.78});run('fillEditor()');assert.equal(el('envInitialMin').value,'12.34');assert.equal(el('envInitialMax').value,'56.78');});
el('envInitialMode').value='fixed';el('envInitialMode').dispatchEvent(new w.Event('change'));el('envInitialUnit').value='count';el('envInitialUnit').dispatchEvent(new w.Event('change'));el('envInitialLoad').value='250';el('envInitialLoad').dispatchEvent(new w.Event('change'));await settled();
check('fixed people save as the selected unit',()=>assert.deepEqual(snapshot().environment.passengers.initial,{mode:'fixed',unit:'count',value:250}));
el('envPassengerEnabled').checked=false;el('envPassengerEnabled').dispatchEvent(new w.Event('change'));await settled();
check('disabling passenger calculation preserves initial and weather settings',()=>{assert.equal(snapshot().environment.passengers.enabled,false);assert.equal(snapshot().environment.passengers.initial.value,250);assert.equal(snapshot().environment.enabled,true);});
el('undoEdit').click();await settled();check('undo restores the passenger switch',()=>assert.equal(el('envPassengerEnabled').checked,true));el('redoEdit').click();await settled();check('redo restores the disabled setting',()=>assert.equal(el('envPassengerEnabled').checked,false));
const live=structuredClone(fixture.state);live.environment.passengers_enabled=false;live.environment.passengers=0;live.environment.load_percent=0;live.environment.mode='manual';w.updateEnvironment(live);
check('disabled live loading displays zero and blocks manual passenger controls',()=>{assert.equal(el('livePassengers').textContent,'0 人 / 0.00%');assert.equal(el('applyLivePassengers').disabled,true);assert.equal(el('applyLiveWeather').disabled,false);assert.match(el('environmentStatus').textContent,/載客計算已關閉/);});
live.environment.enabled=false;live.environment.capacity=null;live.environment.load_percent=0;w.updateEnvironment(live);
check('disabled compatibility mode also shows zero instead of a blank value',()=>assert.equal(el('livePassengers').textContent,'0 人 / 0.00%'));
live.environment.enabled=true;live.prediction_updating=true;w.updateEnvironment(live);
check('background prediction shows status without holding the screen',()=>{assert.match(el('environmentWarning').textContent,/預測時刻背景更新中/);assert.equal(w.RailLoading.busy,false);assert.equal(el('loadingOverlay').hidden,true);});
live.prediction_updating=false;w.updateEnvironment(live);check('finished background prediction clears its status',()=>assert.doesNotMatch(el('environmentWarning').textContent,/背景更新中/));
check('current version and asset keys are c',()=>{assert.match(w.document.body.textContent,/0\.4\.2\.1/);for(const script of w.document.querySelectorAll('script[src]'))assert.match(script.src,/0\.4\.2\.1$/);});
console.log(`${count} v0.3.1.2c initial passenger UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();await settled();await new Promise(setImmediate);await w.happyDOM.close();
