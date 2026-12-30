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
const visual=(weather,visibility,rain,extra={})=>({session_id:'visual-test',paused:false,environment:{enabled:true,weather,visibility_m:visibility,outdoor_visibility_m:visibility,rain,visual_exposure:1,revision:1,...extra}});
const api=w.RailWeatherVisual;api.reset();const dry=visual('clear',5000,0),wet=visual('heavy_rain',650,1);api.sample(dry,1000);const start=api.sample(wet,2000),middle=api.sample(wet,4500),end=api.sample(wet,7000);
check('weather transition starts continuously and finishes at five seconds',()=>{assert.equal(start.rain,0);assert.equal(start.visibility_m,5000);assert.equal(start.visual_transition,true);assert.equal(end.visual_transition,false);assert.equal(end.rain,1);assert.equal(end.visibility_m,650);});
check('rain visibility and sky vary together at the midpoint',()=>{assert.equal(middle.rain,.5);assert.equal(middle.sky_overcast,.5);assert.ok(middle.visibility_m>650&&middle.visibility_m<5000);assert.equal(middle.fog_strength,0);});
const rainToFog=api.sample(visual('fog',180,0),7100),fogMiddle=api.sample(visual('fog',180,0),9600);
check('rain to fog fades rain out and fog in',()=>{assert.equal(rainToFog.rain,1);assert.equal(fogMiddle.rain,.5);assert.equal(fogMiddle.fog_strength,.5);assert.ok(fogMiddle.visibility_m>180&&fogMiddle.visibility_m<650);});
const interrupted=api.sample(visual('light_rain',1600,.35),9600);
check('a second weather change continues from the current visual state',()=>{assert.equal(interrupted.rain,fogMiddle.rain);assert.equal(interrupted.visibility_m,fogMiddle.visibility_m);assert.equal(interrupted.fog_strength,fogMiddle.fog_strength);});
const source=visual('light_rain',1600,.35),before=JSON.stringify(source);api.sample(source,9700);check('visual sampling never mutates authoritative state',()=>assert.equal(JSON.stringify(source),before));
api.reset();api.sample(dry,0);api.sample(wet,10);const indoor=api.sample({...wet,environment:{...wet.environment,sheltered:true,visual_exposure:0}},2510);
check('deep tunnels suppress rain and fog during the transition',()=>{assert.equal(indoor.rain,0);assert.equal(indoor.visibility_m,5000);});
const outside=api.sample(wet,2510);check('leaving a tunnel resumes the same outdoor transition',()=>{assert.equal(outside.rain,.5);assert.ok(outside.visibility_m<5000);});
const paused=api.sample({...wet,paused:true},5010);check('visual transition can complete while gameplay is paused',()=>{assert.equal(paused.visual_transition,false);assert.equal(paused.rain,1);});
const reset=api.sample({...dry,session_id:'next-service'},5011);check('a new service initializes its own weather without an old-service fade',()=>{assert.equal(reset.rain,0);assert.equal(reset.visibility_m,5000);assert.equal(reset.visual_transition,false);});
api.sample({...wet,session_id:'next-service'},6000);api.sample({...wet,session_id:'next-service',environment:{...wet.environment,revision:9}},8000);const unchanged=api.sample({...wet,session_id:'next-service',environment:{...wet.environment,revision:10}},11000);
check('unrelated environment revisions do not restart the weather fade',()=>assert.equal(unchanged.visual_transition,false));
const disabled=api.sample({environment:{enabled:false,passengers:0}},12000);check('disabled environment retains compatibility behavior',()=>assert.equal(disabled.enabled,false));
run('setClassic(false);update()');const rowCount=el('results').children.length,score=el('score').textContent;
check('simple mode displays prediction column and HUD estimate',()=>{assert.equal(el('serviceSchedule').querySelectorAll('th').length,6);assert.match(el('serviceSchedule').textContent,/預測/);assert.equal(el('eta').hidden,false);assert.match(el('eta').textContent,/預測/);});
const saved=run('JSON.stringify(state)');run('setClassic(true);update()');
check('classic mode removes prediction cells and hides the HUD estimate',()=>{assert.equal(el('serviceSchedule').querySelectorAll('th').length,5);assert.equal(el('serviceSchedule').querySelectorAll('.predictionOnly').length,0);assert.doesNotMatch(el('serviceSchedule').textContent,/預測/);assert.equal(el('eta').hidden,true);assert.equal(el('eta').textContent,'');});
check('classic mode retains original actual scores and state data',()=>{assert.equal(el('results').children.length,rowCount);assert.equal(el('score').textContent,score);assert.match(el('serviceSchedule').textContent,/原定/);assert.match(el('serviceSchedule').textContent,/實際/);assert.equal(run('JSON.stringify(state)'),saved);});
run('setClassic(false);update()');check('returning to simple mode restores predictions immediately',()=>assert.equal(el('serviceSchedule').querySelectorAll('th').length,6));
run('state.game_mode="classic";update()');check('server classic state also hides predictions',()=>{assert.equal(el('eta').hidden,true);assert.equal(el('serviceSchedule').querySelectorAll('th').length,5);});run('state.game_mode="simple";update()');
api.reset();let draws=[];const originalDraw=w.RailScenery.draw;w.RailScenery.draw=(c,ww,hh,scene,state)=>draws.push(state.environment);
run('state.paused=true;state.environment.weather="clear";state.environment.outdoor_visibility_m=5000;state.environment.visibility_m=5000;state.environment.rain=0;state.environment.revision=1;renderSettings.fps=0;render(1000);state.environment={...state.environment,weather:"heavy_rain",outdoor_visibility_m:650,visibility_m:650,rain:1,revision:2};render(1100);render(3600);render(6100);render(6200)');
check('paused render cache draws intermediate weather frames and returns to idle',()=>{assert.equal(draws.length,4);assert.ok(draws[2].rain>0&&draws[2].rain<1);assert.equal(draws[3].rain,1);});w.RailScenery.draw=originalDraw;
const oldFetch=w.fetch;let release;const gate=new Promise(r=>release=r);w.fetch=async(url,options)=>{if(!url.endsWith('/environment'))return oldFetch(url,options);await gate;const next=structuredClone(fixture.state);next.environment.weather='heavy_rain';next.environment.revision=5;return{ok:true,json:async()=>next};};
el('liveWeather').value='heavy_rain';const live=el('applyLiveWeather').onclick();
check('manual weather request leaves the loading overlay and driving controls free',()=>{assert.equal(w.RailLoading.busy,false);assert.equal(el('loadingOverlay').hidden,true);assert.equal(el('applyLiveWeather').disabled,true);});
w.updateEnvironment(fixture.state);check('polling cannot reenable a pending weather button',()=>assert.equal(el('applyLiveWeather').disabled,true));release();await live;check('weather reply reenables its button without waiting for predictions',()=>assert.equal(el('applyLiveWeather').disabled,false));
run('state.environment.revision=10');const stale=structuredClone(fixture.state);stale.environment.revision=2;stale.environment.weather='clear';w.fetch=async()=>({ok:true,json:async()=>stale});await w.poll();check('old polling replies cannot reverse a newer weather revision',()=>assert.equal(run('state.environment.revision'),10));w.fetch=oldFetch;
check('weather transition cache key follows the release version',()=>{
 const version=JSON.parse(fs.readFileSync(root+'../package.json','utf8')).version;
 assert.ok(w.document.body.textContent.includes(version));
 assert.ok(fs.readFileSync(root+'index.html','utf8').includes('weather_transition.js?v='+version));
});
console.log(`${count} v0.3.1.2d weather and classic-mode UI checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();await w.happyDOM.close();
