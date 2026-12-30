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
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js','event_editor.js','safety.js','environment.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));

run('currentTab="editor";fillEditor()');
check('weather panel survives route checks and stays inside editor',()=>{assert.ok(el('environmentEditor').closest('#editor'));assert.equal(el('environmentEditor').closest('#routeIssues'),null);el('routeIssues').textContent='新結果';assert.ok(el('envEnabled').isConnected);});
check('saved weather and passenger selections fill correctly',()=>{assert.equal(el('envEnabled').checked,true);assert.equal(el('envPassengerMode').value,'auto');assert.equal(el('envInitialLoad').value,'100');assert.equal(el('envWeather').value,'clear');});
el('envInitialLoad').value='180';el('envInitialLoad').dispatchEvent(new w.Event('change'));
check('load and mode changes store ratios without dropping route objects',()=>{assert.equal(snapshot().environment.passengers.initial_load_percent,180);assert.deepEqual(snapshot().objects,fixture.route.objects);});
const valid=snapshot();el('envInitialLoad').value='201';el('envInitialLoad').dispatchEvent(new w.Event('change'));
check('invalid numeric edits leave draft unchanged',()=>assert.deepEqual(snapshot(),valid));
el('envPassengerMode').value='manual';el('envPassengerMode').dispatchEvent(new w.Event('change'));
check('manual mode remains a string after filling',()=>{assert.equal(snapshot().environment.passengers.mode,'manual');assert.equal(el('envPassengerMode').value,'manual');});
el('envChangeAt').value='120';el('envChangeWeather').value='heavy_rain';el('addWeatherChange').click();
check('weather timeline is reversible and duplicate times are refused',()=>{assert.deepEqual(snapshot().environment.weather_changes,[{at:120,weather:'heavy_rain'}]);el('addWeatherChange').click();assert.equal(snapshot().environment.weather_changes.length,1);el('undoEdit').click();assert.equal(snapshot().environment.weather_changes.length,0);el('redoEdit').click();assert.equal(snapshot().environment.weather_changes.length,1);});
el('envStation').value='0';el('envStation').dispatchEvent(new w.Event('change'));el('envStationBoarding').value='850';el('envStationAlighting').value='40';el('envStationRatio').value='30';el('saveStationPassengers').click();
check('station demand uses people and fractional ratios with stable IDs',()=>{const st=snapshot().stations[0];assert.equal(st.passengers.boarding,850);assert.equal(st.passengers.alighting,40);assert.equal(st.passengers.alight_ratio,.3);assert.equal(st.id,fixture.route.stations[0].id);});
el('envVehicle').value='metro';el('envVehicle').dispatchEvent(new w.Event('change'));el('envVehicle_empty_mass_t').value='260';el('envVehicle_reference_mass_t').value='335';el('saveVehicleLoad').click();
check('vehicle-specific overrides save and reset without changing defaults',()=>{assert.equal(snapshot().environment.vehicle_overrides.metro.empty_mass_t,260);assert.equal(fixture.trains.metro.empty_mass_t,253.8);el('resetVehicleLoad').click();assert.equal(snapshot().environment.vehicle_overrides.metro,undefined);});
check('runtime displays authoritative load weather and current force limits',()=>{run('updateEnvironment(state)');assert.match(el('livePassengers').textContent,/990 人/);assert.match(el('liveMass').textContent,/0.250/);assert.equal(el('applyLivePassengers').disabled,true);assert.equal(el('applyLiveWeather').disabled,false);assert.match(el('serviceSchedule').textContent,/預估/);});
let sent;const originalFetch=w.fetch;
w.fetch=async(url,opts)=>{if(url.endsWith('/environment')){sent=JSON.parse(opts.body);const next=structuredClone(fixture.state);next.environment.weather=sent.weather;next.environment.weather_name='大雨';next.environment.revision++;return {ok:true,json:async()=>next};}return originalFetch(url,opts);};
el('liveWeather').value='heavy_rain';await el('applyLiveWeather').onclick();
check('live weather uses current session and never rewrites the draft',()=>{assert.equal(sent.session_id,'test-service');assert.equal(sent.action,'weather');assert.equal(sent.weather,'heavy_rain');assert.equal(snapshot().environment.weather,'clear');assert.match(el('environmentStatus').textContent,/大雨/);});
check('manual controls cannot edit passengers while moving',()=>{run('state.environment.mode="manual";state.speed=10;updateEnvironment(state)');assert.equal(el('applyLivePassengers').disabled,true);run('state.speed=0;state.elapsed=0;updateEnvironment(state)');assert.equal(el('applyLivePassengers').disabled,false);});
check('rain overlay is deterministic when paused and absent inside tunnels',()=>{const s=structuredClone(fixture.state);s.environment.rain=1;s.environment.weather='heavy_rain';let strokes=0,points=[];ctx.stroke=()=>strokes++;ctx.moveTo=(...p)=>points.push(p);Object.defineProperty(el('weatherCanvas'),'clientWidth',{value:960});Object.defineProperty(el('weatherCanvas'),'clientHeight',{value:540});w.drawWeather(s,true);assert.equal(strokes,0);w.drawWeather(s,false);assert.equal(strokes,1);const first=points.slice();points=[];w.drawWeather(s,false);assert.deepEqual(points,first);s.environment.enabled=false;strokes=0;w.drawWeather(s,false);assert.equal(strokes,0);});
check('0.3.1 scripts and labels are current',()=>{assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/);assert.ok(w.document.querySelector('script[src="environment.js?v=0.4.2.1"]')===null);assert.ok(fs.readFileSync(root+'index.html','utf8').includes('environment.js?v=0.4.2.1'));});
console.log(`${count} v0.3.1 UI checks passed`);
w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
