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


const {execFileSync}=await import('node:child_process');
const core=JSON.parse(execFileSync('python',['-c',`
import json,sys
sys.path.insert(0,'tests')
from test_v0302a import route
from route_objects import inspect_route
warning=route();error=route(.06)
print(json.dumps(dict(warning=warning,warningResult=inspect_route(warning),error=error,errorResult=inspect_route(error))))
`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8'}));
const oldFetch=w.fetch;let answer=core.warningResult;
w.fetch=async(url,options)=>url.endsWith('/check-route')?{ok:true,json:async()=>answer}:oldFetch(url,options);
run('draft='+JSON.stringify(core.warning)+';RailObjects.ensure(draft);currentTab="editor";fillEditor()');
await el('checkRoute').onclick();
check('small gaps are visible reminders with millimetres and both endpoint heights',()=>{
 assert.match(el('routeIssues').textContent,/未發現阻止試駕的錯誤/);
 assert.match(el('routeIssues').textContent,/提醒.*前段終點.*後段起點.*2\.537 mm/s);
 assert.equal([...el('routeIssues').querySelectorAll('button')].filter(b=>b.textContent==='定位接點').length,2);
});
const issue=core.warningResult.issues.find(x=>x.code==='height_junction_gap');
const before=snapshot(),historyBefore=run('history.undoStack.length');
el('routeIssues').querySelector('[data-issue-grade]').click();
check('junction location selects the following segment at original chainage',()=>{
 assert.equal(run('selectedSegment'),issue.segment_index);assert.equal(run('elevationCursor'),issue.s);
 assert.ok(run('elevationView.start<=elevationCursor&&elevationCursor<=elevationView.start+elevationView.span'));
 assert.deepEqual(snapshot(),before);assert.equal(run('history.undoStack.length'),historyBefore);
});
run('draft='+JSON.stringify(core.error)+';RailObjects.ensure(draft);fillEditor()');answer=core.errorResult;
await el('checkRoute').onclick();
check('excessive gap is an error and remains locatable',()=>{
 assert.match(el('routeIssues').textContent,/請先修正錯誤/);
 assert.match(el('routeIssues').textContent,/錯誤.*超過 50 mm/s);
 const button=el('routeIssues').querySelector('[data-issue-grade]');assert.equal(button.textContent,'定位接點');button.click();
 assert.equal(run('selectedSegment'),1);
});
run('mutate(()=>draft.segments[1].z_start=1.29)');
check('editing a reported endpoint invalidates previous junction locations',()=>assert.match(el('routeIssues').textContent,/重新檢查/));
check('new release identity is visible',()=>assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/));
console.log(`${count} v0.3.0.2a UI checks passed`);
w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
