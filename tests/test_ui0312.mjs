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
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js','event_editor.js','safety.js','environment.js','environment_ranges.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));

run('currentTab="editor";fillEditor()');
const change=(id,value)=>{el(id).value=value;el(id).dispatchEvent(new w.Event('change',{bubbles:true}));};
const global='globalPassengerRanges_normal_boarding';
el('envRangeEnabled').checked=true;change(global+'_unit','percent');change(global+'_min','12.34');change(global+'_max','56.78');el('savePassengerRanges').click();
check('global normal peak and offpeak ranges save 0.01 percent precision',()=>{const p=snapshot().environment.passengers.ranges;assert.equal(p.normal.boarding.min,12.34);assert.equal(p.normal.boarding.max,56.78);assert.equal(p.peak.boarding.min,24);assert.equal(el(global+'_min').step,'.01');});
change('envStation','0');const local='stationPassengerRanges_peak_boarding',tr=el(local+'_unit').closest('tr');tr.querySelector('[data-range="override"]').checked=true;change(local+'_unit','count');change(local+'_min','100');change(local+'_max','200');el('saveStationPassengers').click();
check('station overrides one action while inheriting the other periods',()=>{const p=snapshot().stations[0].passengers.ranges;assert.deepEqual(p,{peak:{boarding:{unit:'count',min:100,max:200}}});assert.equal(el(local+'_min').step,'1');});
let saved=snapshot();change(global+'_min','60');change(global+'_max','10');el('savePassengerRanges').click();
check('invalid inverted bounds leave the saved route intact',()=>assert.deepEqual(snapshot(),saved));
run('fillEnvironment()');el('envRandomWeather').checked=true;change('envRandomMin','2');change('envRandomMax','3');for(const key of ['clear','cloudy','light_rain','heavy_rain','fog'])change('envWeatherWeight_'+key,key==='heavy_rain'?'1':'0');el('saveRandomWeather').click();
check('random weather intervals and weather weights save',()=>{const c=snapshot().environment.weather_random;assert.equal(c.min_seconds,2);assert.equal(c.max_seconds,3);assert.equal(c.enabled,true);assert.equal(c.weights.heavy_rain,1);});
saved=snapshot();change('envWeatherWeight_heavy_rain','0');el('saveRandomWeather').click();
check('all-zero random weather weights are rejected atomically',()=>assert.deepEqual(snapshot(),saved));
el('undoEdit').click();check('new range and weather edits participate in undo',()=>assert.equal(snapshot().environment.weather_random,undefined));el('redoEdit').click();
run('fillEnvironment()');check('saved values refill and old station selection is preserved',()=>{assert.equal(el('envRandomWeather').checked,true);assert.equal(el(global+'_min').value,'12.34');assert.equal(el(local+'_max').value,'200');});
run('state.service_stations[1].scheduled_arrival=250;state.service_stations[1].arrival=250;state.service_stations[1].predicted_arrival=370;state.results=[{station:state.service_stations[1].name,scheduled_arrival:250,predicted_arrival:370,actual_arrival:370,arrival:370,time_delta:120,score:50,ontime:false,error_cm:0}];state.service_index=1;state.service_station_updates=[];renderServiceSchedule()');
check('timetable renders original predicted actual and original-based lateness separately',()=>{const heads=[...el('serviceSchedule').querySelectorAll('th')].map(e=>e.textContent);assert.deepEqual(heads,['站名','類型','原定','預測','實際／誤差','分數']);const row=el('results').children[1];assert.match(row.children[2].textContent,/08:04:10/);assert.match(row.children[3].textContent,/08:06:10/);assert.match(row.children[4].textContent,/晚點.*120.0 s/);});
check('release and assets use 0.3.1.2',()=>{assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/);assert.ok(fs.readFileSync(root+'index.html','utf8').includes('environment_ranges.js?v=0.4.2.1'));});
console.log(`${count} v0.3.1.2 UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
