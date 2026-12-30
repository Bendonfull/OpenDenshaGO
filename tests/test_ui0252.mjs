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
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
check('timetable and wayside follow weather in the outer sidebar column',()=>{
 const sidebar=w.document.querySelector('.driveSidebar'),assist=el('drivingAssist'),operation=w.document.querySelector('.operationPanel'),wayside=w.document.querySelector('.waysidePanel');
 assert.ok(assist.closest('aside')===sidebar);assert.ok(operation.closest('aside')===sidebar);assert.ok(wayside.closest('aside')===sidebar);
 assert.equal(assist.parentElement.id,'sidebarNear');assert.equal(operation.parentElement.id,'sidebarOuter');assert.equal(wayside.parentElement.id,'sidebarOuter');
 assert.ok(el('environmentPanel').nextElementSibling===operation);assert.ok(operation.nextElementSibling===wayside);
 const css=fs.readFileSync(root+'style.css','utf8');assert.ok(css.includes('.sidebarColumn'));assert.ok(css.includes('grid-template-columns:repeat(2,minmax(0,1fr))'));
});
check('classic mode hides assistance and predictions while retaining timetable and score',()=>{const rows=el('results').children.length,score=el('score').textContent;run('setClassic(true);update()');assert.equal(el('drivingAssist').hidden,true);assert.ok(!w.document.querySelector('.operationPanel').hidden);assert.equal(el('results').children.length,rows);assert.equal(el('score').textContent,score);assert.doesNotMatch(el('serviceSchedule').textContent,/預測/);assert.equal(el('eta').hidden,true);run('setClassic(false)');assert.match(el('serviceSchedule').textContent,/預測/);});
check('all seven lamps have visible consistent definitions',()=>{
 assert.equal(el('signalLegend').children.length,7);
 const meanings=JSON.parse(run('JSON.stringify(RailObjects.aspectMeanings)'));
 const aspects=JSON.parse(run('JSON.stringify(RailObjects.aspects)'));
 for(const key of Object.keys(aspects)){const swatch=el('signalLegend').querySelector(`[data-aspect="${key}"]`);assert.ok(swatch);assert.ok(swatch.closest('div').textContent.includes(meanings[key]));}
 assert.match(meanings.red,/停止/);assert.match(meanings.green,/進行/);assert.match(meanings.off,/無有效指示/);
});
check('manual lamp selection immediately explains selected aspect',()=>{
 el('manualSignalAspect').value='yellow_green';el('manualSignalAspect').dispatchEvent(new w.Event('change'));
 assert.match(el('manualAspectMeaning').textContent,/減速進行/);
 el('manualSignalAspect').value='off';el('manualSignalAspect').dispatchEvent(new w.Event('change'));
 assert.match(el('manualAspectMeaning').textContent,/停車確認/);
});
run("route=clone(draft);state.service_direction='forward';state.wayside=[{id:'wrong',kind:'signal',name:'反向不可讀',s:state.s+20,direction:'backward',aspect:'red'},{id:'ok',kind:'signal',name:'順向可讀',s:state.s+200,direction:'forward',aspect:'yellow'}];updateWayside(state)");
check('forward monitor excludes opposite signal and explains nearest applicable lamp',()=>{assert.match(el('waysideStatus').textContent,/順向可讀/);assert.ok(!el('waysideStatus').textContent.includes('反向不可讀'));assert.match(el('waysideMeaning').textContent,/下一架號誌/);});
run("state.service_direction='backward';state.wayside=[{id:'bad',kind:'signal',name:'順向不適用',s:state.s+5,direction:'forward',aspect:'green'},{id:'reverse',kind:'signal',name:'逆向可讀',s:state.s+100,direction:'backward',aspect:'red'}];updateWayside(state)");
check('reverse monitor uses reverse signal and meaning',()=>{assert.match(el('waysideStatus').textContent,/逆向可讀/);assert.match(el('waysideMeaning').textContent,/停止/);});
run("state.wayside=[];updateWayside(state)");check('no next signal clears old meaning',()=>{assert.match(el('waysideStatus').textContent,/無適用號誌/);assert.equal(el('waysideMeaning').textContent,'');});
check('unique IDs and release version',()=>{const ids=[...w.document.querySelectorAll('[id]')].map(e=>e.id);assert.equal(new Set(ids).size,ids.length);assert.ok(w.document.querySelector('.brand').textContent.includes(JSON.parse(fs.readFileSync(new URL('../package.json',import.meta.url),'utf8')).version));});
console.log(`${count} 0.2.5.2 DOM checks passed`);for(let i=0;i<100;i++)await Promise.resolve();await w.happyDOM.close();
