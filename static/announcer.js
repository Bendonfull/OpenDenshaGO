'use strict';
(function(global){
const TEXT={
 'zh-TW':{departed:'下一站，{next_station}。',approaching:'即將抵達，{station}。{door_side}開門。',approaching_pass:'即將通過，{station}。本站不停車。',arrived:'{station}到了。{door_side}開門。',passed:'通過，{station}。',missed:'{station}漏停。',closed:'車門關閉，請注意。',completed:'本班次已抵達終點。謝謝搭乘。',failed:'行車中止。{message}。',emergency:'緊急制動。'},
 'ja-JP':{departed:'次は、{next_station}です。',approaching:'まもなく、{station}です。ドアは{door_side}です。',approaching_pass:'まもなく、{station}を通過します。',arrived:'{station}です。ドアは{door_side}です。',passed:'{station}を通過しました。',missed:'{station}に停車できませんでした。',closed:'ドアが閉まります。ご注意ください。',completed:'終点に到着しました。ご乗車ありがとうございました。',failed:'運転を中止しました。',emergency:'非常ブレーキ。'},
 'en-US':{departed:'The next station is {next_station}.',approaching:'We are approaching {station}. Doors on {door_side}.',approaching_pass:'We are passing {station}. This train will not stop.',arrived:'This is {station}. Doors on {door_side}.',passed:'Passed {station}.',missed:'Missed stop at {station}.',closed:'The doors are closing. Please stand clear.',completed:'This service has arrived at its destination. Thank you.',failed:'Service stopped. {message}.',emergency:'Emergency brake.'}
};
const KINDS={'train.departed':'departed','station.approaching':'approaching','station.arrived':'arrived','station.passed':'passed','station.missed':'missed','doors.closed':'closed','service.completed':'completed','service.failed':'failed','train.emergency_brake':'emergency'};
const PRIORITY={failed:100,emergency:90,missed:70,arrived:60,completed:55,closed:45,passed:35,approaching:30,approaching_pass:30,departed:20};
class RailAnnouncer {
 constructor(audio,subtitle){this.audio=audio;this.subtitle=subtitle;this.queue=[];this.enabled=true;this.language='route';this.token=0;this.active=null;this.latestElapsed=0;}
 languageFor(config){return this.language==='route'?(config.language||'zh-TW'):this.language}
 text(event,config={}){if(event.type?.startsWith('incident.'))return {kind:'incident',text:event.message||event.name||'臨時營運通知',lang:'zh-TW',audio:'',priority:80,event};const mapped=KINDS[event.type];if(!mapped)return null;const kind=mapped==='approaching'&&event.stop_enabled===false?'approaching_pass':mapped,lang=this.languageFor(config);
  const custom=RailAnnouncer.template(kind,{...config,language:lang},event.station_announcements);
  let text=custom.text;
  const side={ 'zh-TW':{left:'左側',right:'右側',both:'兩側'},'ja-JP':{left:'左側',right:'右側',both:'両側'},'en-US':{left:'the left',right:'the right',both:'both sides'}}[lang]||{};
  const vars={...event,door_side:side[event.door_side]||'',station:event.station||'',next_station:event.next_station||'',terminal_station:event.terminal_station||''};
  text=String(text||'').replace(/\{(station|next_station|terminal_station|door_side|message)\}/g,(_,key)=>vars[key]||'');
  return {kind,text,lang,audio:custom.audio,priority:PRIORITY[kind],event};
 }
 receive(event,config={}){const item=this.text(event,config);if(!item||config.enabled===false)return;this.latestElapsed=Math.max(this.latestElapsed,event.elapsed);
  // A completed/passed/missed stop invalidates its queued approach cue.
  if(['arrived','passed','missed'].includes(item.kind)){this.queue=this.queue.filter(q=>q.event.station_id!==event.station_id||!['approaching','approaching_pass','departed'].includes(q.kind));if(['approaching','approaching_pass'].includes(this.active?.kind)&&this.active.event.station_id===event.station_id)this.cancelActive();}
  if(item.priority>=90){this.clear();}
  if(!this.enabled||!this.audio.enabled||!this.audio.unlocked||this.paused){this.subtitle(item.text);return;}
  if(event.elapsed<this.latestElapsed-15)return;
  this.queue.push(item);this.queue.sort((a,b)=>b.priority-a.priority||a.event.seq-b.event.seq);this.queue=this.queue.slice(0,8);this.pump();
 }
 cancelActive(){this.token++;if(this.source){try{this.source.stop()}catch(e){}this.source=null}if(global.speechSynthesis)global.speechSynthesis.cancel();clearTimeout(this.timeout);this.active=null;this.audio.duck(false);}
 clear(){this.queue=[];this.cancelActive();}
 setPaused(value){if(value&&!this.paused)this.clear();this.paused=value;}
 async pump(){if(this.active||this.paused||!this.queue.length)return;const item=this.queue.shift();if(item.event.elapsed<this.latestElapsed-15){this.pump();return}this.active=item;const token=++this.token;this.subtitle(item.text);this.audio.duck(true);
  const finish=()=>{if(this.token!==token)return;clearTimeout(this.timeout);this.active=null;this.source=null;this.audio.duck(false);this.pump()};
  this.timeout=setTimeout(finish,25000);
  if(item.event.musicUntil>Date.now()){
   await new Promise(resolve=>setTimeout(resolve,item.event.musicUntil-Date.now()));
   if(token!==this.token)return;
  }
  if(item.audio){const buffer=await this.audio.sample(item.audio);if(token!==this.token)return;if(item.event.elapsed<this.latestElapsed-15){finish();return}if(buffer){this.source=this.audio.playBuffer(buffer,'announcement');if(this.source){const source=this.source;const cleanup=source.onended;source.onended=()=>{cleanup?.();finish()};return}}}
  if(!this.enabled||!this.audio.enabled||this.paused){finish();return}
  const voices=global.speechSynthesis?.getVoices?.()||[],voice=voices.find(v=>v.lang.toLowerCase()===item.lang.toLowerCase())||voices.find(v=>v.lang.slice(0,2)===item.lang.slice(0,2));
  if(!voice||!global.SpeechSynthesisUtterance){finish();return}
  if(!item.event.musicUntil)this.audio.chime();const speech=new global.SpeechSynthesisUtterance(item.text);speech.lang=item.lang;speech.voice=voice;speech.rate=1;speech.volume=this.audio.levels.master*this.audio.levels.announcement;speech.onend=finish;speech.onerror=finish;try{global.speechSynthesis.speak(speech)}catch(e){finish()}
 }
}
RailAnnouncer.states=Object.freeze({departed:'發車／下一站',approaching:'即將到站',approaching_pass:'即將通過',arrived:'抵達站點',passed:'過站',missed:'漏停',closed:'關門',completed:'班次完成',failed:'行車中止',emergency:'緊急制動'});
RailAnnouncer.template=function(kind,config={},station={}){
 const routeMessage=config.messages?.[kind]||{},stationMessage=station?.messages?.[kind]||{};
 const dictionary=TEXT[config.language]||TEXT['zh-TW'];
 return {text:stationMessage.text||routeMessage.text||dictionary[kind]||'',audio:stationMessage.audio||routeMessage.audio||''};
};
global.RailAnnouncer=RailAnnouncer;
})(globalThis);
