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
const change=(id,value)=>{el(id).value=String(value);el(id).dispatchEvent(new w.Event('change',{bubbles:true}));};
run("currentTab='editor';fillEditor()");
check('drawing tools sit after map and before elevation with sidebar controls preserved',()=>{
 const map=el('mapWrap'),tools=el('mapDrawingTools'),elevation=el('elevation');
 assert.ok(map.compareDocumentPosition(tools)&w.Node.DOCUMENT_POSITION_FOLLOWING);
 assert.ok(tools.compareDocumentPosition(elevation)&w.Node.DOCUMENT_POSITION_FOLLOWING);
 for(const id of ['toolSelect','toolArc','toolSignal','toolSign','toolObjectMove','toolObjectDelete'])assert.ok(tools.contains(el(id)));
 for(const id of ['drawRadius','arcSide','dtmFile'])assert.ok(!tools.contains(el(id)));
});
run("draft=RailObjects.ensure({name:'UI測試',lat:25,lon:121,heading:0,segments:[{id:'a',length:2000,radius:0,mode:'ground'}],stations:[],terrain:[[0,0],[2000,0]]});fillEditor();ensureView(900,500)");
const canvas=el('editOverlay');canvas.getBoundingClientRect=()=>({left:0,top:0});
canvas.setPointerCapture=()=>{};canvas.hasPointerCapture=()=>false;canvas.releasePointerCapture=()=>{};
function pointer(kind,x,y){canvas.dispatchEvent(new w.PointerEvent(kind,{button:0,pointerId:1,clientX:x,clientY:y,bubbles:true}));}
function trackPoint(s){return JSON.parse(run(`JSON.stringify(projectMap(pointAt(${s},preview)))`));}
function mapObject(){return JSON.parse(run('JSON.stringify(objectMapPoint(currentObject()))'));}
el('toolSignal').click();let pos=trackPoint(700);pointer('pointerdown',pos.x,pos.y);
check('map new signal tool snaps onto track without editing geometry',()=>{const d=snapshot();assert.equal(d.objects.length,1);assert.equal(d.objects[0].kind,'signal');assert.ok(Math.abs(d.objects[0].s-700)<.1);assert.equal(d.segments[0].length,2000);assert.equal(run('objectPlacement'),'signal');assert.ok(el('toolSignal').classList.contains('selected'));});
el('toolSign').click();pos=trackPoint(1000);pointer('pointerdown',pos.x,pos.y);
check('map new sign tool creates editable anchored object',()=>{const d=snapshot();assert.equal(d.objects.length,2);assert.equal(d.objects[1].kind,'sign');assert.equal(d.objects[1].anchor.segment_id,'a');});
el('toolObjectMove').click();pos=mapObject();pointer('pointerdown',pos.x,pos.y);pos=trackPoint(1400);pointer('pointerdown',pos.x,pos.y);
check('move tool selects object then relocates with anchor',()=>{assert.ok(Math.abs(snapshot().objects[1].s-1400)<.1);assert.equal(run('objectPlacement'),'move_pick');});
el('toolObjectDelete').click();pos=mapObject();pointer('pointerdown',pos.x,pos.y);
check('delete tool removes object and supports undo redo',()=>{assert.equal(snapshot().objects.length,1);el('undoEdit').click();assert.equal(snapshot().objects.length,2);el('redoEdit').click();assert.equal(snapshot().objects.length,1);});
el('toolSignal').click();el('toolLine').click();check('switching geometry tool cancels pending object placement',()=>{assert.equal(run('objectPlacement'),null);assert.equal(run('tool'),'line');assert.ok(!el('toolSignal').classList.contains('selected'));});
el('toolObjectMove').click();w.document.body.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
check('Escape exits map object mode without changing geometry',()=>{assert.equal(run('objectPlacement'),null);assert.equal(snapshot().segments[0].length,2000);});
let calls=0,delayResolve=null;
const realFetch=w.fetch;
w.fetch=async(url,options)=>{
 if(!url.endsWith('/generate-objects'))return realFetch(url,options);
 calls++;const data=JSON.parse(options.body);
 const generated={id:'auto_o',kind:'sign',type:'stop_position',name:'自動停車標',s:900,direction:'forward',side:'left',height:2,value:6,anchor:{segment_id:'a',offset_m:900},generated:{generator:'wayside-v1',key:'forward:station:a:stop',train_id:'metro',edited:false}};
 const result={route:{...data.route,objects:[...data.route.objects,generated],auto_object_settings:{train_id:data.train,...data.options}},stats:{generated:1,preserved:data.route.objects.length,removed:0,signals:0,signs:1,block_spacing_m:600,recommended_spacing_m:600,train_name:'捷運 C381',train_length_m:141},warnings:[]};
 if(delayResolve)await new Promise(resolve=>{delayResolve=resolve});
 return {ok:true,json:async()=>structuredClone(result)};
};
const before=snapshot();await el('previewAutoObjects').onclick();
check('automatic preview never changes draft until applied',()=>{assert.deepEqual(snapshot(),before);assert.equal(run('autoObjectPreview.route.objects.length'),2);assert.equal(el('applyAutoObjects').hidden,false);assert.equal(run('autoObjectPreviewIds.size'),1);});
el('cancelAutoObjects').click();check('cancel removes ghost preview and preserves route',()=>{assert.deepEqual(snapshot(),before);assert.equal(run('autoObjectPreview'),null);assert.equal(el('applyAutoObjects').hidden,true);});
await el('previewAutoObjects').onclick();el('applyAutoObjects').click();
check('apply stores objects settings and a single undoable transaction',()=>{assert.equal(snapshot().objects.length,2);assert.equal(snapshot().auto_object_settings.train_id,'metro');el('undoEdit').click();assert.equal(snapshot().objects.length,1);el('redoEdit').click();assert.equal(snapshot().objects.length,2);});
run("focusObject('auto_o')");change('object_name','我改的名稱');
check('manual field edit protects generated object from regeneration',()=>assert.equal(snapshot().objects.find(o=>o.id==='auto_o').generated.edited,true));
el('copyObject').click();check('copied generated object becomes independent manual object',()=>{const o=snapshot().objects.at(-1);assert.equal(o.generated,undefined);assert.notEqual(o.id,'auto_o');});
await el('previewAutoObjects').onclick();change('autoObjectDirection','forward');
check('setting change invalidates preview before apply',()=>{assert.equal(run('autoObjectPreview'),null);assert.equal(el('applyAutoObjects').hidden,true);});
delayResolve=true;const request=el('previewAutoObjects').onclick();await Promise.resolve();run("mutate(()=>draft.name='changed')");delayResolve();await request;delayResolve=null;
check('late asynchronous result cannot overwrite newer edits',()=>{assert.equal(run('autoObjectPreview'),null);assert.equal(snapshot().name,'changed');assert.equal(el('previewAutoObjects').disabled,false);});
change('autoBlockSpacing',99);const priorCalls=calls;await el('previewAutoObjects').onclick();
check('invalid spacing rejected before API request',()=>{assert.equal(calls,priorCalls);assert.match(el('autoObjectStatus').textContent,/100～100000/);});
change('autoBlockSpacing','');let downloaded;w.captureDownload=(name,text)=>{downloaded={name,text}};run('download=window.captureDownload');el('save').click();
check('download preserves generated metadata and settings for later editing',()=>{const d=JSON.parse(downloaded.text);assert.equal(d.version,JSON.parse(fs.readFileSync(new URL('../package.json',import.meta.url),'utf8')).version);assert.equal(d.objects.find(o=>o.id==='auto_o').generated.edited,true);assert.equal(d.auto_object_settings.train_id,'metro');});
check('all DOM ids are unique',()=>{const ids=[...w.document.querySelectorAll('[id]')].map(e=>e.id);assert.equal(new Set(ids).size,ids.length);});
console.log(`${count} 0.2.5.1 DOM checks passed`);for(let i=0;i<100;i++)await Promise.resolve();await w.happyDOM.close();
