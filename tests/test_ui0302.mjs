import {Window} from 'happy-dom';
import {fileURLToPath} from 'node:url';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../static/',import.meta.url)),w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})}, {get:(o,k)=>o[k]||(()=>{})});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
class Param{constructor(v=0){this.value=v}setValueAtTime(v){this.value=v}setTargetAtTime(v){assert.ok(Number.isFinite(v));this.value=v}exponentialRampToValueAtTime(v){this.value=v}}
class AudioNode{constructor(){this.gain=new Param(1);this.frequency=new Param(440);this.playbackRate=new Param(1);this.started=false;this.stopped=false}connect(n){return n}disconnect(){}start(){this.started=true}stop(time){if(time!=null){this.endAt=time;return}this.stopped=true;this.onended?.()}}
class Context{constructor(){this.sampleRate=100;this.currentTime=0;this.state='suspended';this.destination=new AudioNode()}createGain(){return new AudioNode()}createOscillator(){return new AudioNode()}createBiquadFilter(){return new AudioNode()}createBufferSource(){return new AudioNode()}createBuffer(channels,length){return {getChannelData:()=>new Float32Array(length)}}resume(){this.state='running';return Promise.resolve()}decodeAudioData(){return Promise.resolve({sample:true})}}
w.AudioContext=Context;let speech=[],cancelled=0;w.SpeechSynthesisUtterance=function(text){this.text=text};w.speechSynthesis={getVoices:()=>[{lang:'zh-TW'},{lang:'ja-JP'},{lang:'en-US'}],speak:s=>speech.push(s),cancel:()=>cancelled++};
const fixture=JSON.parse(fs.readFileSync(new URL('ui_fixture.json',import.meta.url)));fixture.state.session_id='test-service';fixture.state.event_seq=0;fixture.state.announcements={};
let batch={session_id:'test-service',seq:0,events:[]},missingSample=false;
w.fetch=async(url,options)=>({ok:!missingSample,json:async()=>url.includes('/events?')?structuredClone(batch):url.endsWith('profiles.json')?{metro:{base:90,harmonic:2}}:url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')||url.endsWith('/mode')?structuredClone(fixture.state):{profile:[],length:0},arrayBuffer:async()=>new ArrayBuffer(4)});
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js','event_editor.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));

// Use actual Python diagnostics, including canonical locations and train limits.
const {execFileSync}=await import('node:child_process');
const core=JSON.parse(execFileSync('python',['-c',`
import copy,json,sys
sys.path.insert(0,'tests')
from test_v0302 import route
from route_objects import inspect_route
bad=route();good=copy.deepcopy(bad);good['terrain']=[[0,0],[4000,0]]
print(json.dumps(dict(bad=bad,good=good,badResult=inspect_route(bad),goodResult=inspect_route(good))))
`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8'}));
run('draft='+JSON.stringify(core.bad)+';RailObjects.ensure(draft);currentTab="editor";fillEditor()');
let sent=[],answer=core.badResult,queued=null;
const oldFetch=w.fetch;
w.fetch=async(url,options)=>{
 if(url.endsWith('/check-route')){
  sent.push(JSON.parse(options.body));
  if(queued)return new Promise(resolve=>queued.push(value=>resolve({ok:true,json:async()=>value})));
  return {ok:true,json:async()=>answer};
 }
 return oldFetch(url,options);
};
await el('checkRoute').onclick();
check('current train is sent and actual downhill result renders',()=>{
 assert.equal(sent.at(-1).train,'metro');assert.match(el('routeIssues').textContent,/請先修正錯誤/);
 assert.match(el('routeIssues').textContent,/下坡超過常用制動能力/);
 assert.match(el('routeIssues').textContent,/坡度檢查車型/);
 assert.match(el('routeIssues').textContent,/順向＋逆向/);
 assert.equal(el('routeIssues').querySelectorAll('[data-issue-grade]').length,1);
});
const issue=core.badResult.issues.find(x=>x.code==='downhill_brake_capacity');
const before=snapshot(),historyLength=run('history.undoStack.length');
el('routeIssues').querySelector('[data-issue-grade]').click();
check('locating a grade selects its segment and elevation without editing data',()=>{
 assert.equal(run('selectedSegment'),issue.segment_index);assert.equal(run('elevationCursor'),issue.s);
 assert.ok(run('elevationView.start<=elevationCursor&&elevationView.start+elevationView.span>=elevationCursor'));
 assert.deepEqual(snapshot(),before);assert.equal(run('history.undoStack.length'),historyLength);
});
run('mutate(()=>draft.name="edited")');
check('editing clears the previous verdict',()=>assert.match(el('routeIssues').textContent,/已變更.*重新檢查/));
run('draft='+JSON.stringify(core.good)+';RailObjects.ensure(draft);fillEditor()');answer=core.goodResult;
await el('checkRoute').onclick();
check('fixed gentle route clears grade errors on recheck',()=>{
 assert.match(el('routeIssues').textContent,/未發現阻止試駕的錯誤/);
 assert.equal(el('routeIssues').querySelectorAll('[data-issue-grade]').length,0);
});
el('train').onchange=null;el('train').dispatchEvent(new w.Event('change'));
check('changing train invalidates the old verdict',()=>assert.match(el('routeIssues').textContent,/車型已變更/));
queued=[];const pending=el('checkRoute').onclick();
run('mutate(()=>draft.name="changed while checking")');queued[0](core.goodResult);await pending;
check('pending reply cannot restore a verdict for an edited route',()=>assert.match(el('routeIssues').textContent,/已變更.*重新檢查/));
queued=[];const first=el('checkRoute').onclick(),second=el('checkRoute').onclick();
queued[1](core.badResult);await second;queued[0](core.goodResult);await first;
check('older request cannot overwrite the latest result',()=>assert.match(el('routeIssues').textContent,/請先修正錯誤/));
run('draft.name="direct edit after checking"');el('routeIssues').querySelector('[data-issue-grade]').click();
check('stale location button requests a recheck instead of selecting an obsolete segment',()=>assert.match(el('routeIssues').textContent,/重新檢查/));
queued=null;answer=core.badResult;const pendingTrain=el('checkRoute').onclick();
el('train').dispatchEvent(new w.Event('change'));await pendingTrain;
check('train change while checking discards reply',()=>assert.match(el('routeIssues').textContent,/車型已變更/));
check('release label and cache keys show 0.3.0.2a',()=>{
 assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/);
 assert.match(fs.readFileSync(root+'index.html','utf8'),/object_editor\.js\?v=0\.4\.2\.1/);
});
console.log(`${count} v0.3.0.2 UI checks passed`);
w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
