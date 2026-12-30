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
w.localStorage.setItem('rail-render',JSON.stringify({quality:'performance',fps:30}));
Object.defineProperty(w,'devicePixelRatio',{value:2});
const sceneCanvas=w.document.getElementById('scene');Object.defineProperty(sceneCanvas,'clientWidth',{value:960});Object.defineProperty(sceneCanvas,'clientHeight',{value:540});
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','objects.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js','object_editor.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
const change=(id,value)=>{el(id).value=String(value);el(id).dispatchEvent(new w.Event('change',{bubbles:true}));};

check('saved quality and FPS load into the controls',()=>{assert.equal(el('renderQuality').value,'performance');assert.equal(el('renderFps').value,'30');});
run(`profile=[{s:0,x:0,y:0,z:0,ground:0,h:0,mode:'ground'},{s:2000,x:0,y:2000,z:0,ground:0,h:0,mode:'ground'}];state={...state,s:100,paused:true,done:false,wayside:[]};window.drawCalls=0;window.originalDraw=RailScenery.draw;RailScenery.draw=(...args)=>{window.drawCalls++;return window.originalDraw(...args)};render(1000)`);
check('performance caps scene pixel density on a high DPI display',()=>assert.equal(sceneCanvas.width,960));
run('render(1010);render(1040)');
check('unchanged paused scenery is not redrawn',()=>{assert.equal(w.drawCalls,1);assert.match(el('frameStats').textContent,/暫停.*ms/);});
run("state.wayside=[{id:'s',kind:'signal',name:'號誌',s:120,side:'left',height:3,direction:'forward',aspect:'red'}];render(1080)");
check('a changed paused signal invalidates the idle image',()=>assert.equal(w.drawCalls,2));
change('renderQuality','high');run('render(1120)');
check('quality changes redraw immediately and persist locally',()=>{assert.equal(w.drawCalls,3);assert.equal(sceneCanvas.width,1920);assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).quality,'high');});
check('workshop canvases keep their existing pixel density',()=>{const canvas=el('elevation');Object.defineProperty(canvas,'clientWidth',{value:500});Object.defineProperty(canvas,'clientHeight',{value:200});run("fitCanvas($('elevation'))");assert.equal(canvas.width,1000);});
check('visual interpolation is bounded by authoritative snapshots',()=>{
 run("scenePosition(1800);state={...state,s:108,paused:false};scenePosition(2000)");assert.equal(run('scenePosition(2040)'),104);assert.equal(run('scenePosition(2080)'),108);assert.equal(run('state.s'),108);
 run("state={...state,session_id:'another-run',s:110}");assert.equal(run('scenePosition(2100)'),110);
 run('state={...state,s:105,paused:true}');assert.equal(run('scenePosition(2200)'),105);
});
change('renderFps',30);const before=w.drawCalls;
run('state={...state,paused:false};render(3000);render(3010);render(3040)');
check('the frame cap limits drawing without changing simulation state',()=>{assert.equal(w.drawCalls-before,2);assert.equal(run('state.s'),105);assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).fps,30);});
run('render(4100)');check('running FPS display counts completed scene frames',()=>assert.match(el('frameStats').textContent,/FPS.*ms/));
change('renderFps',0);check('native refresh can be selected and saved',()=>assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).fps,0));
console.log(`${count} 0.2.5.3a DOM/render checks passed`);for(let i=0;i<100;i++)await Promise.resolve();await w.happyDOM.close();
