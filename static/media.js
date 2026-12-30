'use strict';
(function(global){
const subtitleView=new RailSubtitle(document.getElementById('announcementSubtitle'));
const audio=new RailAudio(), subtitle=text=>subtitleView.show(text),announcer=new RailAnnouncer(audio,subtitle);
const music=global.ServiceMusic?new global.ServiceMusic(audio):null;
const names={'weather.changed':'天氣變更','passengers.exchanged':'上下客完成','safety.warning':'保安警告','safety.service_brake':'保安常用制動','safety.emergency':'保安緊急制動','safety.acknowledged':'保安確認','safety.reset':'保安復歸','train.departed':'發車','train.notch_changed':'換檔','train.horn':'鳴笛','train.emergency_brake':'緊急制動','station.approaching':'接近車站','station.arrived':'抵達車站','station.passed':'過站','station.missed':'漏停','doors.opened':'開門','doors.closed':'關門','service.completed':'班次完成','service.failed':'行車中止'};
const el=id=>document.getElementById(id);
const media={music,audio,announcer,subtitleView,session:null,cursor:0,generation:0,connected:true,
 accept(s,routeName=this.routeName){this.routeName=routeName;this.session=s.session_id;this.cursor=s.event_seq||0;this.generation++;this.previewUntil=0;if(music)music.end=0;audio.allowPreview=false;announcer.clear();audio.reset();subtitle('');el('eventLog').replaceChildren();this.update(s)},
 update(s){if(s.session_id!==this.session||!this.connected){this.connected=true;this.accept(s);return}this.state=s;
 if(music&&el('musicNow')){
  const id=music.choice==='auto'?s.train_id:music.choice;
  const title=global.ServiceMusic.themes[id]?.[0]||'自動';
  if(el('musicNow').textContent!==title)el('musicNow').textContent=title;
 }
 if(music&&(s.paused&&!s.done||document.hidden||!audio.enabled))music.end=0;this.bank?.update();audio.allowPreview=Date.now()<(this.previewUntil||0);audio.update(s);announcer.latestElapsed=s.elapsed;if(announcer.active&&!(s.doors&&announcer.active.kind==='arrived')&&s.elapsed-announcer.active.event.elapsed>15){announcer.cancelActive();announcer.pump()}announcer.setPaused((s.paused&&!s.done&&!audio.allowPreview)||document.hidden);this.status()},
 disconnect(){subtitleView.clear();this.connected=false;if(music)music.end=0;audio.update({...this.state,paused:true});audio.stopShots();announcer.clear();this.status('連線中斷，聲音已暫停')},
 status(message){const voiceLanguage=announcer.languageFor(this.state?.announcements||{});const voice=global.speechSynthesis?.getVoices?.().some(v=>v.lang.slice(0,2)===voiceLanguage.slice(0,2));el('audioStatus').textContent=message||(!audio.enabled?audio.unlocked?'已靜音':audio.diagnostic:this.state?.paused?'聲音已啟用 · 模擬暫停':`聲音已啟用 · ${voice?'語音可用':'此語言無語音，保留廣播字幕'}`);el('audioEnable').textContent=audio.enabled?'聲音已啟用':'啟用聲音';el('audioMute').textContent=audio.enabled?'靜音':'取消靜音';el('audioMute').setAttribute('aria-pressed',String(!audio.enabled));},
 async poll(){if(!this.session)return;const generation=this.generation,session=this.session;const r=await fetch('/api/events?session_id='+encodeURIComponent(session)+'&after='+this.cursor);if(!r.ok)throw Error('事件讀取失敗');const batch=await r.json();if(generation!==this.generation||batch.session_id!==this.session)return;if(batch.reset||batch.dropped){this.cursor=batch.seq;announcer.clear();audio.stopShots();return}for(const e of batch.events){if(e.seq<=this.cursor)continue;this.cursor=e.seq;this.log(e);if(this.state.elapsed-e.elapsed>15)continue;if(e.type==='train.emergency_brake'||e.type==='safety.emergency'||e.type==='service.failed'){audio.stopShots();if(music)music.end=0;}
 music?.play(e);audio.event(e);announcer.receive(e,this.state.announcements||{})}this.cursor=Math.max(this.cursor,batch.seq)},
 log(e){const li=document.createElement('li');li.textContent=new Date(Math.max(0,(this.state.service_start_time||0)+e.elapsed)*1000).toISOString().slice(11,19)+' · '+(names[e.type]||e.type)+(e.station?' · '+e.station:'')+(e.message?' · '+e.message:'')+(e.type==='train.notch_changed'?' · '+(e.notch>0?'P'+e.notch:e.notch<0?'B'+-e.notch:'N'):'');li.dataset.seq=e.seq;el('eventLog').prepend(li);while(el('eventLog').children.length>40)el('eventLog').lastElementChild.remove();},
 async enable(){await audio.enable();await this.bank?.ready;this.bank?.update();await this.bank?.loading;if(audio.enabled){el('audioMute').setAttribute('aria-pressed','false');if(this.state)audio.update(this.state)}this.status();this.save()},
 save(){try{localStorage.setItem('rail-audio',JSON.stringify({music:music&&{choice:music.choice,slots:music.slots},levels:audio.levels,language:announcer.language,announcements:announcer.enabled,subtitleHold:subtitleView.holdSeconds,subtitleFade:subtitleView.fadeSeconds}))}catch(e){}},
};
global.railMedia=media;
try{const p=JSON.parse(localStorage.getItem('rail-audio')||'null');if(p){if(music&&p.music){
 if(Object.hasOwn(global.ServiceMusic.themes,p.music.choice))music.choice=p.music.choice;
 for(const key of Object.keys(music.slots))music.slots[key]=p.music.slots?.[key]!==false;
 }for(const [k,v] of Object.entries(p.levels||{}))audio.setLevel(k,v);if(['route','zh-TW','ja-JP','en-US'].includes(p.language))announcer.language=p.language;announcer.enabled=p.announcements!==false;if(Number.isFinite(p.subtitleHold)&&p.subtitleHold>=0&&p.subtitleHold<=600&&Number.isFinite(p.subtitleFade)&&p.subtitleFade>=0&&p.subtitleFade<=60)subtitleView.configure(p.subtitleHold,p.subtitleFade)}}catch(e){}
if(music&&el('musicModel')){
 const select=el('musicModel'),model=global.ServiceMusic;
 const option=(value,textContent)=>Object.assign(document.createElement('option'),{value,textContent});
 for(const [id,[name]] of Object.entries(model.themes))select.append(option(id,name));
 select.value=music.choice;
 select.onchange=()=>{if(audio.allowPreview&&media.state?.paused)audio.stopShots();music.choice=select.value;media.save();if(media.state)media.update(media.state)};
 for(const [key,label] of Object.entries(model.labels)){
  el('customSoundSlot').append(option('music_'+key,label+'音樂'));
  const row=document.createElement('div'),check=document.createElement('input'),title=document.createElement('label'),test=document.createElement('button');
  row.className='row';check.type='checkbox';check.checked=music.slots[key];check.id='music_'+key;
  title.append(check,' '+label);test.textContent='試聽';test.type='button';test.disabled=!check.checked;
  check.onchange=()=>{music.slots[key]=check.checked;test.disabled=!check.checked;media.save()};
  test.onclick=async()=>{
   await media.enable();if(!audio.enabled)return;
   media.previewUntil=Date.now()+9000;audio.allowPreview=true;
   if(media.state?.paused){audio.stopShots();music.end=0;}
   music.play({type:Object.keys(model.eventSlots).find(k=>model.eventSlots[k]===key),
    previewSlot:key,station:key==='terminal'?media.state?.terminal_station:media.state?.target?.name},true);
  };
  row.append(title,test);el('musicSlots').append(row);
 }
}
for(const key of ['master','effects','ambient','announcement','music']){const control=el('volume_'+key);control.value=Math.round(audio.levels[key]*100);el('value_'+key).textContent=control.value+'%';control.oninput=()=>{audio.setLevel(key,+control.value/100);el('value_'+key).textContent=control.value+'%';if(key==='master'||key==='announcement')announcer.clear();media.save()};}
for(const [id,key] of [['subtitleHoldSeconds','holdSeconds'],['subtitleFadeSeconds','fadeSeconds']]){el(id).value=subtitleView[key];el(id).onchange=()=>{try{const a=el('subtitleHoldSeconds').value,b=el('subtitleFadeSeconds').value;if(a===''||b==='')throw Error('字幕時間不可留白');subtitleView.configure(Number(a),Number(b));media.save()}catch(error){el(id).value=subtitleView[key];media.status(error.message)}};}
el('audioEnable').onclick=()=>media.enable();el('audioMute').onclick=async()=>{if(!audio.unlocked){await media.enable();return}audio.mute(audio.enabled);announcer.clear();if(media.state)audio.update(media.state);media.status()};
el('announcementEnabled').checked=announcer.enabled;el('announcementEnabled').onchange=e=>{announcer.enabled=e.target.checked;announcer.clear();media.save()};
el('announcementLanguage').value=announcer.language;el('announcementLanguage').onchange=e=>{announcer.language=e.target.value;announcer.clear();media.save();media.status()};
el('testAnnouncement').onclick=async()=>{await media.enable();if(!audio.enabled)return;media.previewUntil=Date.now()+7000;audio.allowPreview=true;announcer.setPaused(false);announcer.receive({type:'station.arrived',station:'OpenDenshaGO',station_id:'preview',terminal_station:media.state?.terminal_station||'',door_side:'right',elapsed:media.state?.elapsed||0,seq:0},{});audio.tone([370,466],.5,'sawtooth','effects',.025)};
el('customSoundFile').onchange=async e=>{const file=e.target.files[0];if(!file)return;try{await media.enable();await audio.importSample(el('customSoundSlot').value,file);el('customSoundStatus').textContent='已套用：'+file.name+'（本頁有效）'}catch(err){el('customSoundStatus').textContent=err.message}finally{e.target.value=''}};
el('resetCustomSounds').onclick=()=>{audio.overrides.clear();audio.resetLoops();el('customSoundStatus').textContent='已恢復車型預設音效'};
document.addEventListener('visibilitychange',()=>{if(document.hidden){announcer.clear();audio.stopShots();if(media.state)audio.update({...media.state,paused:true})}});
global.addEventListener('pagehide',()=>{announcer.clear();audio.mute(true)});
if(global.speechSynthesis?.addEventListener)global.speechSynthesis.addEventListener('voiceschanged',()=>media.status());
audio.loadProfiles();
if(global.SoundPacks&&music)media.bank=new global.SoundPacks(media);
})(globalThis);
