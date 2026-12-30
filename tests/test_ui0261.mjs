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
const change=(id,value)=>{el(id).value=String(value);el(id).dispatchEvent(new w.Event('change',{bubbles:true}));};

run("currentTab='editor';fillEditor()");
check('ten incident kinds and opt-in dense fog',()=>{assert.equal(el('incidentTypes').querySelectorAll('input[type=checkbox]').length,10);assert.equal(w.document.querySelector('[data-incident-type=dense_fog]').checked,false);assert.equal(el('incident_task_interval_seconds').value,'180');assert.equal(el('incident_reaction_seconds').value,'3');assert.equal(el('incident_obstruction_bonus').value,'10');assert.equal(el('incident_obstruction_penalty').value,'20')});
el('incident_multi_task').checked=true;el('incident_multi_task').dispatchEvent(new w.Event('change',{bubbles:true}));change('incident_task_interval_seconds',240);
check('multi task and interval saved',()=>{assert.equal(snapshot().operational_events.multi_task,true);assert.equal(snapshot().operational_events.task_interval_seconds,240)});
change('incident_task_interval_seconds',179);check('interval under three minutes rejected',()=>assert.equal(snapshot().operational_events.task_interval_seconds,240));
el('addIncident').click();change('ev_kind','signal_section_fault');change('ev_start_s',500);change('ev_end_s',1234);
check('section fault edits interval without target signal',()=>{assert.equal(el('ev_speedFields').hidden,false);assert.equal(el('ev_speedLabel').hidden,true);assert.equal(el('ev_signalFields').hidden,true);assert.equal(el('ev_durationLabel').hidden,true);assert.equal(el('ev_faultHint').hidden,false);assert.equal(snapshot().event_definitions[0].kind,'signal_section_fault');assert.equal(snapshot().event_definitions[0].end_s,1234)});
change('ev_kind','track_obstruction');change('ev_reaction_seconds',2.5);
check('obstruction reaction is editable and persisted',()=>{assert.equal(el('ev_obstructionFields').hidden,false);assert.equal(el('ev_speedFields').hidden,true);assert.equal(snapshot().event_definitions[0].reaction_seconds,2.5)});
run("state.operational_events={random_enabled:true,probability_percent:.01,multi_task:true,events:[]};state.restrictions=[];state.elapsed=0;update()");
check('no pre-start incident text or restriction',()=>{assert.equal(el('activeIncidentList').children.length,0);assert.doesNotMatch(el('radar').textContent,/臨時限速/)});
run("state.restrictions=[{distance:400,limit:40,temporary:true,release:false},{distance:1200,limit:80,temporary:true,release:true}];updateRadar(state)");
check('pink temporary restriction and fluorescent green release',()=>{assert.ok(el('radar').querySelector('rect[fill="#ff78c8"]'));assert.ok(el('radar').querySelector('rect[fill="#39ff14"]'));assert.match(el('radar').textContent,/臨時限速/);assert.match(el('radar').textContent,/臨時解限/)});
run("state.operational_events.obstruction={s:1200,distance:250};state.can_resume_obstruction=true;state.incident_score=-20;update()");
check('obstacle ruler, retry button and penalty visible',()=>{assert.match(el('radar').textContent,/軌道異物/);assert.equal(el('resumeObstruction').hidden,false);assert.match(el('penalties').textContent,/事件 -20 分/)});
run("state.can_resume_obstruction=false;update()");check('resume hidden after retry',()=>assert.equal(el('resumeObstruction').hidden,true));
const before=snapshot();run('draft=RailGeometry.prepend(draft,500,0);transaction('+JSON.stringify(before)+')');
check('new event trigger anchors remap on prepend',()=>assert.equal(snapshot().event_definitions[0].trigger.s,before.event_definitions[0].trigger.s+500));
const ids=[...w.document.querySelectorAll('[id]')].map(e=>e.id);check('DOM IDs unique',()=>assert.equal(new Set(ids).size,ids.length));
console.log(`${count} v0.2.6.1 DOM checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
