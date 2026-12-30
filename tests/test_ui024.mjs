import readFleet from './read_fleet.cjs';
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
const context=vm.createContext(w),run=code=>vm.runInContext(code,context);for(const file of ['geometry.js','scenery.js','audio.js','announcer.js','app.js','elevation.js','editor.js','processing.js','subtitle.js','media.js','announcement_editor.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});w.removeEventListener('DOMContentLoaded',w.init);await w.init();
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};const drain=async()=>{for(let i=0;i<20;i++)await Promise.resolve()};
check('audio never autoplays before user enables',()=>assert.equal(w.railMedia.audio.ctx,undefined));
await w.document.querySelector('#audioEnable').onclick();check('explicit enable opens a running audio context',()=>{assert.equal(w.railMedia.audio.unlocked,true);assert.equal(w.railMedia.audio.ctx.state,'running')});
run('state.paused=false;state.speed=50;state.notch=3;state.done=false;update()');
check('power and speed drive motor and rolling levels',()=>{assert.ok(w.railMedia.audio.traction.gain.value>0);assert.ok(w.railMedia.audio.rolling.gain.gain.value>0);assert.ok(w.railMedia.audio.motors[0].frequency.value>90)});
run('state.notch=-4;update()');check('braking replaces traction',()=>{assert.equal(w.railMedia.audio.traction.gain.value,0);assert.ok(w.railMedia.audio.braking.gain.gain.value>0)});
run('state.point.tunnel=true;update()');check('tunnel changes rolling filter',()=>assert.equal(w.railMedia.audio.rolling.filter.frequency.value,1200));
run('state.paused=true;update()');check('pause silences loops',()=>{assert.equal(w.railMedia.audio.rolling.gain.gain.value,0);assert.equal(w.railMedia.announcer.paused,true)});
run('state.paused=false;update()');
const event=(type,seq,extra={})=>({session_id:'test-service',type,seq,elapsed:w.railMedia.state.elapsed,s:500,station:'測試站',station_id:0,door_side:'left',...extra});
batch={session_id:'test-service',seq:1,events:[event('train.horn',1)]};await w.railMedia.poll();await drain();const shotCount=w.railMedia.audio.shots.size;check('horn uses event consumer',()=>assert.equal(shotCount,2));await w.railMedia.poll();check('duplicate poll does not replay horn',()=>assert.equal(w.railMedia.audio.shots.size,shotCount));
run('state.paused=true;update()');check('pause stops one shots too',()=>assert.equal(w.railMedia.audio.shots.size,0));run('state.paused=false;update()');
const announcer=w.railMedia.announcer,audio=w.railMedia.audio;announcer.receive(event('station.approaching',2),{});check('arrival text includes actual door side',()=>{assert.match(speech.at(-1).text,/左側/);assert.match(w.document.querySelector('#announcementSubtitle').textContent,/測試站/)});
announcer.receive(event('doors.closed',3),{});check('speech queue prevents overlap and ducks train sound',()=>{assert.equal(announcer.queue.length,1);assert.equal(audio.ducked,true)});
announcer.receive(event('train.emergency_brake',4),{});check('urgent event interrupts lower priority speech',()=>{assert.ok(cancelled>0);assert.equal(announcer.active.kind,'emergency');assert.equal(announcer.queue.length,0)});
announcer.clear();audio.mute(true);announcer.receive(event('station.arrived',5),{});check('muting still shows subtitle without voice',()=>{assert.match(w.document.querySelector('#announcementSubtitle').textContent,/測試站/);assert.equal(audio.master.gain.value,0);assert.equal(announcer.active,null)});
await audio.enable();announcer.enabled=false;const previous=speech.length;announcer.receive(event('station.arrived',6),{});check('voice toggle keeps text',()=>assert.equal(speech.length,previous));announcer.enabled=true;
announcer.language='ja-JP';announcer.receive(event('station.arrived',7),{});check('Japanese voice and directional wording selected',()=>{assert.equal(speech.at(-1).lang,'ja-JP');assert.match(speech.at(-1).text,/左側/)});announcer.clear();announcer.language='route';
announcer.receive(event('station.approaching',8,{stop_enabled:false}),{});check('passing announcement never tells passengers to open doors',()=>{assert.match(speech.at(-1).text,/不停車/);assert.doesNotMatch(speech.at(-1).text,/開門/)});announcer.clear();
missingSample=true;announcer.receive(event('station.arrived',9,{station_announcements:{messages:{arrived:{audio:'audio/missing.wav',text:'錄音失敗，{station}。'}}}}),{});await drain();check('missing recording falls back to TTS',()=>assert.match(speech.at(-1).text,/錄音失敗，測試站/));missingSample=false;announcer.clear();
w.speechSynthesis.getVoices=()=>[];announcer.receive(event('station.arrived',10),{});check('no system voice falls back to subtitle',()=>{assert.equal(announcer.active,null);assert.match(w.document.querySelector('#announcementSubtitle').textContent,/測試站/)});
const before=w.document.querySelectorAll('#eventLog li').length;batch={session_id:'test-service',seq:200,reset:false,dropped:true,events:[]};await w.railMedia.poll();check('buffer gaps rebase cursor without replay',()=>{assert.equal(w.railMedia.cursor,200);assert.equal(w.document.querySelectorAll('#eventLog li').length,before)});
const pending=w.railMedia.poll();w.railMedia.accept({...w.railMedia.state,session_id:'new-service',event_seq:0});await pending;check('old in flight request cannot change new session cursor',()=>{assert.equal(w.railMedia.cursor,0);assert.equal(w.document.querySelectorAll('#eventLog li').length,0)});
for(let i=0;i<60;i++)w.railMedia.log(event('train.notch_changed',i,{notch:1}));check('UI event log is bounded',()=>assert.equal(w.document.querySelectorAll('#eventLog li').length,40));
run('fillEditor()');w.document.querySelector('#announcementText').value='下一站 {next_station}';w.document.querySelector('#saveAnnouncement').click();check('workshop saves template in canonical route draft',()=>assert.equal(run('draft.announcements.messages.departed.text'),'下一站 {next_station}'));
w.document.querySelector('#undoEdit').click();check('announcement edit supports undo',()=>assert.equal(run('draft.announcements'),undefined));w.document.querySelector('#redoEdit').click();check('announcement edit supports redo',()=>assert.equal(run('draft.announcements.messages.departed.text'),'下一站 {next_station}'));
w.document.querySelector('#announcementStation').value='0';w.document.querySelector('#announcementStation').onchange();w.document.querySelector('#announcementEvent').value='arrived';w.document.querySelector('#announcementEvent').onchange();w.document.querySelector('#announcementText').value='歡迎抵達 {station}';w.document.querySelector('#announcementAudio').value='audio/custom.wav';w.document.querySelector('#saveAnnouncement').click();check('per station text and clip stored together',()=>assert.equal(run('draft.stations[0].announcements.messages.arrived.audio'),'audio/custom.wav'));
w.document.querySelector('#announcementAudio').value='../private.mp3';w.document.querySelector('#saveAnnouncement').click();check('Unicode clip filename accepted',()=>assert.equal(audio.safePath('audio/高雄車站.wav'),true));
check('invalid clip path is rejected',()=>assert.equal(run('draft.stations[0].announcements.messages.arrived.audio'),'audio/custom.wav'));
run('state.game_mode="classic";setClassic(true);update()');check('classic mode has audio while brake assistance remains hidden',()=>{assert.equal(w.document.querySelector('#drivingAssist').hidden,true);assert.equal(w.document.querySelector('.audioPanel').hidden,false)});
const ids=[...w.document.querySelectorAll('[id]')].map(e=>e.id);check('no duplicate ids',()=>assert.equal(new Set(ids).size,ids.length));
const vehicleCatalog=readFleet();
const vehicleProfiles=[...new Set(Object.values(vehicleCatalog).map(t=>t.sound_profile))];
assert.equal(vehicleCatalog.e5_10.sound_profile,vehicleCatalog.h5.sound_profile);
assert.equal(vehicleProfiles.length,Object.keys(vehicleCatalog).length-1);
const synth=new w.RailAudio();synth.profiles=JSON.parse(fs.readFileSync(root+'audio/profiles.json','utf8'));
await synth.enable();const starts=new Set(),running=new Set(),stops=new Set();
for(const id of vehicleProfiles){
 const drive=(speed,notch,paused=false)=>synth.update({train:{sound_profile:id},speed,notch,paused});
 drive(2,2);starts.add([synth.carrierVoice.osc.frequency.value,synth.carrierVoice.gain.gain.value].join('/'));
 drive(36,5);running.add([synth.motorVoice.osc.frequency.value,synth.gearVoice.osc.frequency.value,synth.carrierVoice.gain.gain.value].join('/'));
 drive(22,-4);assert.ok(synth.regen.gain.value>0);assert.equal(synth.traction.gain.value,0);
 drive(4,-6);stops.add([synth.braking.filter.frequency.value,synth.carrierVoice.osc.frequency.value].join('/'));
 drive(0,0,true);for(const bus of [synth.regen,synth.air.gain,synth.traction,synth.frictionVoice.gain])assert.equal(bus.gain.value,0);
}
check('each drive sound has distinct startup, running and brake spectra',()=>assert.deepEqual(
 [starts.size,running.size,stops.size],Array(3).fill(vehicleProfiles.length)));
check('E353 chopper becomes audible through the braking bus',()=>{
 synth.update({train:vehicleCatalog.e353,speed:36,notch:-4,paused:false});
 assert.ok(synth.brakeChopper.gain.gain.value>0);
 assert.ok(synth.regen.gain.value>0);
 synth.update({train:vehicleCatalog.e353,speed:36,notch:2,paused:false});
 assert.equal(synth.regen.gain.value,0);
 synth.update({train:vehicleCatalog.e233_1000,speed:36,notch:-4,paused:false});
 assert.equal(synth.brakeChopper.gain.gain.value,0);
});
synth.update({train:{sound_profile:'krtc'},speed:70,notch:0,paused:false});
check('KRTC gear tone remains audible when coasting',()=>assert.ok(synth.coastGear.gain.value>0));
synth.update({train:{sound_profile:'c381'},speed:70,notch:0,paused:false});
check('switching from KRTC clears its coasting tone',()=>assert.equal(synth.coastGear.gain.value,0));
console.log(`${count} 0.2.4 audio / announcement / DOM checks passed`);announcer.clear();audio.reset();await drain();await w.happyDOM.close();
