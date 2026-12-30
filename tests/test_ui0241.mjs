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
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
const el=id=>w.document.getElementById(id),snapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
const switchEvent=key=>{el('announcementEvent').value=key;el('announcementEvent').onchange()};
const switchOwner=id=>{el('announcementStation').value=String(id);el('announcementStation').onchange()};
const edit=(text,id='announcementText')=>{el(id).value=text;el(id).dispatchEvent(new w.Event('input',{bubbles:true}))};
run('fillEditor()');
check('default actual departure text is editable, not a shared placeholder',()=>{assert.equal(el('announcementText').value,'下一站，{next_station}。');assert.match(el('announcementSource').textContent,/預設/)});
const keys=Object.keys(w.RailAnnouncer.states);
check('every spoken state is available including pass approach and emergency',()=>{assert.equal(keys.length,10);assert.ok(keys.includes('approaching_pass'));assert.ok(keys.includes('emergency'))});
for(const key of keys){switchEvent(key);edit('自訂 '+key+'：{station}／{next_station}');}
switchEvent('departed');
check('switching events automatically saves all ten independent templates',()=>{const saved=snapshot().announcements.messages;for(const key of keys)assert.equal(saved[key].text,'自訂 '+key+'：{station}／{next_station}');assert.equal(el('announcementText').value,saved.departed.text)});
check('custom state is marked in selector',()=>assert.match(el('announcementEvent').selectedOptions[0].textContent,/已自訂/));
switchEvent('arrived');switchOwner(0);
check('station initially displays inherited route text',()=>{assert.equal(el('announcementText').value,'自訂 arrived：{station}／{next_station}');assert.match(el('announcementSource').textContent,/沿用/)});
edit('本站 {station} 到站，{door_side}。');switchOwner('route');
check('switching owner preserves station override and route template',()=>{assert.equal(snapshot().stations[0].announcements.messages.arrived.text,'本站 {station} 到站，{door_side}。');assert.equal(el('announcementText').value,'自訂 arrived：{station}／{next_station}')});
switchOwner(0);el('resetAnnouncement').click();
check('reset only current station and event, restoring inheritance',()=>{assert.equal(snapshot().stations[0].announcements.messages.arrived,undefined);assert.equal(el('announcementText').value,snapshot().announcements.messages.arrived.text);assert.ok(snapshot().announcements.messages.closed)});
switchOwner('route');el('resetAnnouncement').click();
check('route reset restores system text without clearing other states',()=>{assert.equal(el('announcementText').value,'{station}到了。{door_side}開門。');assert.ok(snapshot().announcements.messages.departed)});
// JSON download must flush the focused field, even without blur or the per-event Save button.
let downloaded=null;w.captureDownload=(name,text)=>{downloaded={name,text}};run('download=window.captureDownload');
switchEvent('closed');edit('關門新台詞');await el('saveAllAnnouncements').onclick();
check('save all downloads current field and all earlier states in one route JSON',()=>{const saved=JSON.parse(downloaded.text);assert.equal(saved.version,JSON.parse(fs.readFileSync(new URL('../package.json',import.meta.url))).version);assert.equal(saved.announcements.messages.closed.text,'關門新台詞');assert.equal(saved.announcements.messages.emergency.text,'自訂 emergency：{station}／{next_station}');assert.ok(saved.segments.length)});
const exported=downloaded.text;
run('draft=JSON.parse('+JSON.stringify(exported)+');fillEditor()');
switchEvent('closed');
check('reimported JSON restores saved event text',()=>assert.equal(el('announcementText').value,'關門新台詞'));
edit('直接主選單下載');await el('save').onclick();
check('main route download also saves unblurred text',()=>assert.equal(JSON.parse(downloaded.text).announcements.messages.closed.text,'直接主選單下載'));
let loadedRoute=null;const originalFetch=w.fetch;
w.fetch=async(url,options)=>{if(url.endsWith('/load')){loadedRoute=JSON.parse(options.body).route;const payload=structuredClone(fixture);payload.route=loadedRoute;payload.state.announcements=loadedRoute.announcements;payload.state.session_id='applied';return {ok:true,json:async()=>payload};}return originalFetch(url,options)};
edit('直接套用試駕');await el('apply').onclick();
check('apply sends latest edited template to simulation',()=>assert.equal(loadedRoute.announcements.messages.closed.text,'直接套用試駕'));
run('fillEditor()');switchEvent('closed');
edit('下一次關門');el('announcementText').dispatchEvent(new w.Event('change',{bubbles:true}));el('undoEdit').click();
check('saved template edit supports undo',()=>assert.equal(el('announcementText').value,'直接套用試駕'));
el('redoEdit').click();check('saved template edit supports redo',()=>assert.equal(el('announcementText').value,'下一次關門'));
edit('../invalid.mp3','announcementAudio');switchEvent('departed');
check('invalid audio blocks state switch without losing the current text',()=>{assert.equal(el('announcementEvent').value,'closed');assert.equal(el('announcementText').value,'下一次關門');assert.equal(el('announcementSaveStatus').dataset.error,'true')});
downloaded=null;await el('saveAllAnnouncements').onclick();check('invalid audio blocks JSON export',()=>assert.equal(downloaded,null));
edit('audio/關門.wav','announcementAudio');switchEvent('departed');check('valid recording is saved to its original state',()=>assert.equal(snapshot().announcements.messages.closed.audio,'audio/關門.wav'));
// Different approach states must never accidentally share a custom door-opening phrase.
const announcer=w.railMedia.announcer,config={messages:{approaching:{text:'停站台詞 {door_side}'},approaching_pass:{text:'通過台詞 {station}'},emergency:{text:'自訂緊急 {station}'}}};
const event={type:'station.approaching',station:'A',station_id:0,door_side:'left',stop_enabled:false};
check('passing approach uses its own customized template at runtime',()=>{const line=announcer.text(event,config);assert.equal(line.kind,'approaching_pass');assert.equal(line.text,'通過台詞 A')});
check('stopping approach still uses the stopping template',()=>assert.equal(announcer.text({...event,stop_enabled:true},config).text,'停站台詞 左側'));
check('legacy stopping template does not override default pass message',()=>assert.match(announcer.text(event,{messages:{approaching:{text:'停站專用'}}}).text,/不停車/));
check('emergency template is customizable globally and per station',()=>{assert.equal(announcer.text({...event,type:'train.emergency_brake'},config).text,'自訂緊急 A');assert.equal(announcer.text({...event,type:'train.emergency_brake',station_announcements:{messages:{emergency:{text:'本站緊急'}}}},config).text,'本站緊急')});
check('empty station override inherits route template',()=>assert.equal(announcer.text({...event,stop_enabled:true,station_announcements:{messages:{approaching:{text:''}}}},config).text,'停站台詞 左側'));
// New routes can show every language's actual defaults without copying them into a custom override.
run('delete draft.announcements;fillEditor()');switchEvent('departed');el('routeAnnouncementLanguage').value='ja-JP';el('routeAnnouncementLanguage').onchange();
check('language switch changes visible default and saved route language',()=>{assert.equal(el('announcementText').value,'次は、{next_station}です。');assert.equal(snapshot().announcements.language,'ja-JP')});
edit('修改未失焦');el('routeAnnouncementLanguage').value='en-US';el('routeAnnouncementLanguage').onchange();
check('language selection does not discard unsaved text or selected language',()=>{assert.equal(snapshot().announcements.messages.departed.text,'修改未失焦');assert.equal(snapshot().announcements.language,'en-US')});
switchOwner('route');switchEvent('departed');edit('本列車開往 {terminal_station}，下一站 {next_station}。');await el('saveAllAnnouncements').onclick();
const terminalExport=JSON.parse(downloaded.text);
check('terminal parameter survives JSON download and reimport',()=>{assert.equal(terminalExport.announcements.messages.departed.text,'本列車開往 {terminal_station}，下一站 {next_station}。');run('draft=JSON.parse('+JSON.stringify(downloaded.text)+');fillEditor()');assert.equal(el('announcementText').value,'本列車開往 {terminal_station}，下一站 {next_station}。')});
check('saved terminal template expands to actual service destination',()=>{const line=announcer.text({type:'train.departed',terminal_station:'終站 B',next_station:'下一站 A'},terminalExport.announcements);assert.equal(line.text,'本列車開往 終站 B，下一站 下一站 A。');assert.ok(w.document.querySelector('.announcementEditor').textContent.includes('{terminal_station} 終點站'))});
const ids=[...w.document.querySelectorAll('[id]')].map(e=>e.id);check('page ids stay unique',()=>assert.equal(new Set(ids).size,ids.length));
console.log(`${count} 0.2.4.1 template editor checks passed`);w.railMedia.announcer.clear();w.railMedia.audio.reset();for(let i=0;i<100;i++)await Promise.resolve();await w.happyDOM.close();
