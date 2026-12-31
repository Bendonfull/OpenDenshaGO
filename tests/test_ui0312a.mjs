import {Window} from 'happy-dom';
import {fileURLToPath} from 'node:url';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync} from 'node:child_process';
const root=fileURLToPath(new URL('../static/',import.meta.url)),w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})}, {get:(o,k)=>o[k]||(()=>{})});w.HTMLCanvasElement.prototype.getContext=()=>ctx;
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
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
let batch={session_id:'test-service',seq:0,events:[]},missingSample=false;
w.fetch=async(url,options)=>({ok:!missingSample,json:async()=>url.includes('/events?')?structuredClone(batch):url.endsWith('profiles.json')?{metro:{base:90,harmonic:2}}:url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')||url.endsWith('/mode')?structuredClone(fixture.state):{profile:[],length:0},arrayBuffer:async()=>new ArrayBuffer(4)});
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js','event_editor.js','safety.js','environment.js','environment_ranges.js','visibility.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));

run('currentTab="editor";fillEditor()');
const change=(id,value)=>{el(id).value=value;el(id).dispatchEvent(new w.Event('change',{bubbles:true}));};
check('auto visibility ranges are visible and read only',()=>{assert.equal(el('envVisibilityMode').value,'auto');assert.equal(el('envVisibility_fog_min_m').value,'80');assert.equal(el('envVisibility_fog_min_m').disabled,true);});
el('envVisibilityEnabled').checked=true;change('envVisibilityMode','custom');change('envVisibilityPattern','cycle');change('envVisibilityPeriod','10');change('envVisibility_fog_min_m','100');change('envVisibility_fog_max_m','500');el('envVisibilityApply').click();
check('workshop visibility saves custom ranges and cycle',()=>{const c=snapshot().environment.visibility;assert.equal(c.enabled,true);assert.equal(c.ranges.fog.min_m,100);assert.equal(c.ranges.fog.max_m,500);assert.equal(c.period_seconds,10);});
let saved=snapshot();change('envVisibility_fog_min_m','900');el('envVisibilityApply').click();
check('inverted visibility bounds do not mutate the route',()=>assert.deepEqual(snapshot(),saved));
change('envVisibilityMode','auto');el('envVisibilityApply').click();
check('auto mode recovers from invalid custom input and fills presets',()=>{assert.equal(snapshot().environment.visibility.mode,'auto');assert.equal(el('envVisibility_fog_min_m').value,'80');assert.equal(el('envVisibility_fog_min_m').disabled,true);});
const oldFetch=w.fetch;let sent=[];
w.fetch=async(url,options)=>{if(!url.endsWith('/environment'))return oldFetch(url,options);const request=JSON.parse(options.body);sent.push(request);const result=JSON.parse(execFileSync('python',['-c',`import json,sys
sys.path.insert(0,'tests')
from engine import create_game
p=json.load(sys.stdin);g=create_game(p['route']);g.t=2.5;g.environment.set_weather(p['weather'])
g.environment.set_visibility(p['current'])
if p['request']['action']=='visibility':g.environment.set_visibility(p['request']['visibility'])
else:g.environment.set_weather(p['request']['weather'])
print(json.dumps(g.state()))`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8',input:JSON.stringify({route:fixture.route,weather:JSON.parse(run('JSON.stringify(state.environment.weather)')),current:JSON.parse(run('JSON.stringify(state.environment.visibility_config)')),request})}));result.session_id='test-service';return {ok:true,json:async()=>result};};
el('liveVisibilityEnabled').checked=true;change('liveVisibilityMode','custom');change('liveVisibilityPattern','cycle');change('liveVisibilityPeriod','10');change('liveVisibility_fog_min_m','100');change('liveVisibility_fog_max_m','500');await el('liveVisibilityApply').onclick();
check('session visibility sends validated settings without changing the workshop route',()=>{assert.equal(sent.at(-1).action,'visibility');assert.equal(sent.at(-1).visibility.ranges.fog.max_m,500);assert.deepEqual(snapshot().environment.visibility.mode,'auto');assert.match(el('liveVisibilityStatus').textContent,/已套用本班次/);});
change('liveWeather','fog');await el('applyLiveWeather').onclick();
check('weather application keeps visibility settings and shows the current variation',()=>{assert.equal(sent.at(-1).weather,'fog');assert.equal(JSON.parse(run('JSON.stringify(state.environment.visibility_config)')).ranges.fog.max_m,500);assert.match(el('weatherBadge').textContent,/500 m（變化中）/);assert.equal(el('liveVisibility_fog_max_m').value,'500');});
// Polls with an unchanged live config must preserve unsaved input.
change('liveVisibility_fog_max_m','700');run('update()');
check('ordinary updates preserve in-progress visibility edits',()=>assert.equal(el('liveVisibility_fog_max_m').value,'700'));
el('liveVisibilityEnabled').checked=false;await el('liveVisibilityApply').onclick();
check('disabling live variation restores the fixed weather visibility',()=>{assert.equal(JSON.parse(run('JSON.stringify(state.environment)')).visibility_m,180);assert.ok(!el('weatherBadge').textContent.includes('變化中'));});
console.log(`${count} v0.3.1.2a visibility UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
