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
const settled=async()=>{for(let i=0;i<200&&w.RailLoading.busy;i++)await sleep(10);assert.equal(w.RailLoading.busy,false,'loading must settle');};
run('currentTab="editor";fillEditor()');
el('incident_reaction_seconds').value='10';el('incident_reaction_seconds').dispatchEvent(new w.Event('change'));await settled();el('addIncident').click();await settled();
check('new slow events inherit global reaction allowance',()=>{assert.equal(snapshot().event_definitions.at(-1).reaction_seconds,10);assert.equal(el('ev_reaction_seconds').value,'10');assert.equal(el('ev_obstructionFields').hidden,false);});
el('ev_reaction_seconds').value='4.5';el('ev_reaction_seconds').dispatchEvent(new w.Event('change',{bubbles:true}));await settled();
check('slow event reaction allowance saves independently',()=>assert.equal(snapshot().event_definitions.at(-1).reaction_seconds,4.5));
el('ev_kind').value='construction';el('ev_kind').dispatchEvent(new w.Event('change',{bubbles:true}));await settled();
check('construction exposes the same braking allowance and preserves it',()=>{assert.equal(el('ev_obstructionFields').hidden,false);assert.equal(snapshot().event_definitions.at(-1).kind,'construction');assert.equal(snapshot().event_definitions.at(-1).reaction_seconds,4.5);});
const valid=snapshot();el('ev_reaction_seconds').value='31';el('ev_reaction_seconds').dispatchEvent(new w.Event('change',{bubbles:true}));await settled();
check('invalid reaction allowance leaves the draft unchanged',()=>{assert.deepEqual(snapshot(),valid);assert.match(el('incidentStatus').textContent,/30/);});
el('ev_kind').value='track_obstruction';el('ev_kind').dispatchEvent(new w.Event('change',{bubbles:true}));await settled();el('ev_reaction_seconds').value='0';el('ev_reaction_seconds').dispatchEvent(new w.Event('change',{bubbles:true}));await settled();
check('legacy zero reaction remains readable with the minimum reaction rule explained',()=>{assert.equal(snapshot().event_definitions.at(-1).reaction_seconds,0);assert.match(el('ev_obstructionFields').textContent,/至少 3 秒/);});
const live=structuredClone(fixture.state);live.operational_events={random_enabled:false,multi_task:false,events:[{id:'slow',kind:'temporary_limit',status:'active',name:'慢行',message:'前方慢行，預留反應 3 秒',random:false,distance_to_target_m:6800,target_speed_kmh:60,recommended_brake:'B7～B8'}]};w.updateIncidents(live);
check('active slow card shows current distance and B7 B8 guidance',()=>{assert.match(el('activeIncidentList').textContent,/距慢行起點 6800 m/);assert.match(el('activeIncidentList').textContent,/建議 B7～B8/);assert.match(el('activeIncidentList').textContent,/反應 3 秒/);});
live.operational_events.events[0].distance_to_target_m=4200;w.updateIncidents(live);check('active distance changes with later core replies',()=>assert.match(el('activeIncidentList').textContent,/4200 m/));
live.operational_events.events[0]={id:'stop',kind:'track_obstruction',status:'active',message:'異物前完全停車',distance_to_target_m:7000,target_speed_kmh:0,recommended_brake:'EB'};w.updateIncidents(live);
check('emergency stop card distinguishes the stop endpoint and EB',()=>{assert.match(el('activeIncidentList').textContent,/距停車界點 7000 m/);assert.match(el('activeIncidentList').textContent,/建議 EB/);});
live.operational_events.events.push({id:'private',status:'pending',message:'future-private'});w.updateIncidents(live);check('unpublished choices are not displayed',()=>assert.doesNotMatch(el('activeIncidentList').textContent,/future-private/));
live.operational_events.events[0].status='completed';w.updateIncidents(live);check('completed event removes its live guidance',()=>assert.equal(el('activeIncidentList').children.length,0));
check('current version and source cache keys use e',()=>{const html=fs.readFileSync(root+'index.html','utf8');assert.match(html,/0\.4\.2\.1/);assert.ok(html.includes('event_editor.js?v=0.4.2.1'));});
console.log(`${count} v0.3.1.2e incident UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();await settled();await new Promise(setImmediate);await w.happyDOM.close();
