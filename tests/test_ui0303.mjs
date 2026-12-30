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
from test_v0303 import route
from wayside_generator import generate_objects
print(json.dumps(generate_objects(route(),'metro')))
`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8'}));
const fetchBefore=w.fetch;let sent;
w.fetch=async(url,options)=>{
 if(url.endsWith('/generate-objects')){sent=JSON.parse(options.body);return {ok:true,json:async()=>structuredClone(core)}}
 return fetchBefore(url,options);
};
run('currentTab="editor";fillEditor()');const before=snapshot();
await el('previewAutoObjects').onclick();
check('preview explains station distance peak speed and stage locations',()=>{
 assert.match(el('autoObjectStatus').textContent,/進站分級/);assert.match(el('autoObjectStatus').textContent,/站間.*m.*估計最高.*km\/h/);
 assert.match(el('autoObjectStatus').textContent,/停車前.*m/);assert.deepEqual(snapshot(),before);
 assert.equal(el('applyAutoObjects').hidden,false);
});
el('applyAutoObjects').click();
check('applying stage heads is reversible and keeps station links',()=>{
 assert.ok(snapshot().objects.some(o=>o.generated?.key.includes(':approach_')));
 assert.ok(snapshot().objects.filter(o=>o.generated?.key.includes(':approach_')).every(o=>o.linked_station_id));
});
el('undoEdit').click();check('undo restores the draft before staged placement',()=>assert.deepEqual(snapshot().objects,before.objects));
check('release label is 0.3.1',()=>assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/));
console.log(`${count} v0.3.0.3 UI checks passed`);
w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
