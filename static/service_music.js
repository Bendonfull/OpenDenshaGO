/* Original station phrases. Scale degrees are independent of the traction profile.
   All notes are scheduled on the local Web Audio clock, never the physics clock. */
(function(root){
'use strict';
const themes=root.RailDefaultThemes;
const eventSlots={'doors.opened':'open','doors.closed':'close','station.approaching':'approach','train.departed':'broadcast','station.arrived':'arrival'};
const labels={open:'開門',close:'關門',approach:'即將到站',departure:'車站發車',broadcast:'廣播前奏',arrival:'抵達車站',terminal:'終點站'};
const harmonics={glass:[1,.32,.06],bell:[1,.19,.24],piano:[1,.39,.17],reed:[1,.09,.33]};
function score(id,slot,terminal=false,express=false){
 if(slot==='terminal'){slot='arrival';terminal=true}
 const [,base,tempo,timbre,line]=themes[id]||themes.metro;
 const motif=Array.from(line,Number),scale=[0,2,4,5,7,9,11,12],beat=30/tempo*(express ? .92 : 1);
 const pitches={departure:[motif[1],motif[3],7],open:[motif[0],motif[2]],close:[5,5,2],broadcast:[motif[0],motif[1],motif[2]],
  approach:motif.slice(0,5),arrival:[...motif.slice(3),...(terminal?[2,4,7]:[])]}[slot];
 const notes=[];
 let time=0;
 for(const [j,k] of pitches.entries()){
  const last=j===pitches.length-1,dt=beat*(slot==='close'?1.14:j===2&&slot==='arrival'?1.5:1);
  const hz=440*2**((base+scale[k]-69)/12),life=dt*(last?2.4:1.65);
  const partials=harmonics[timbre];
  for(let i=0;i<3;i++)notes.push([time,hz*(i===2&&timbre==='bell'?3.015:i+1),life/(1+i*.44),.069*partials[i]]);
  if((slot==='arrival'||slot==='approach')&&j%2===0)
   notes.push([time,440*2**((base-12+(last?0:j===2?7:0)-69)/12),life*1.15,.035]);
  time+=dt;
 }
 return notes;
}
class ServiceMusic{
 constructor(audio){this.audio=audio;this.choice='auto';this.slots={...Object.fromEntries(Object.keys(labels).map(k=>[k,true]))};this.end=0;}
 id(){return this.choice==='auto'?this.audio.state?.train_id||'metro':this.choice}
 resolve(slot,e){
  const audio=this.audio,custom=audio.overrides.get('music_'+slot);
  if(custom)return {buffer:custom,kind:'本頁替換'};
  return audio.bank?.get('music_'+slot,e)||{kind:'內建合成'};
 }
 schedule(slot,e,delay,preview){
  const audio=this.audio,ctx=audio.ctx;
  const {buffer,kind}=this.resolve(slot,e);
  const express=!preview&&audio.state?.target?.stop_enabled===false;
  let duration=0;
  if(buffer){
   const src=ctx.createBufferSource();src.buffer=buffer;src.connect(audio.buses.music);
   audio.shots.add(src);src.onended=()=>{audio.shots.delete(src);src.disconnect()};
   const rate=express&&kind!=='本頁替換'?1.035:1;
   src.playbackRate.value=rate;
   duration=Math.min(8,buffer.duration/rate);
   src.start(ctx.currentTime+delay,0,duration*rate);
  }else{
   for(const [t,hz,life,gain] of score(this.id(),slot,slot==='terminal',express)){
    audio.tone([hz],life,'sine','music',gain,delay+t);
    duration=Math.max(duration,t+life);
   }
  }
  const status=root.document?.getElementById?.('musicOrigin');
  if(status)status.textContent=labels[slot]+' · '+kind;
  return delay+duration;
 }
 play(e,preview=false){
  const audio=this.audio,s=audio.state||{},ctx=audio.ctx;
  const event=eventSlots[e.type],key=preview?e.previewSlot||event:event;
  if(!key||!ctx||!audio.enabled||!audio.unlocked||!audio.levels.music||root.document?.hidden)return;
  if(!preview&&((s.paused&&!s.done)||s.elapsed-e.elapsed>5))return;
  if(key==='approach'&&e.stop_enabled===false)return;
  const terminal=!preview&&key==='arrival'&&(s.done||e.station&&e.station===e.terminal_station);
  const slot=terminal?'terminal':key;
  const at=ctx.currentTime;
  let end=0;
  // Departure and the announcement have a shared trigger, separate controls.
  if(!preview&&key==='broadcast'){
   end=Math.min(8,Math.max(0,this.end-at));
   if(this.slots.departure)end=this.schedule('departure',e,end,false);
   if(this.slots.broadcast)end=this.schedule('broadcast',e,end,false);
   if(!this.slots.departure&&!this.slots.broadcast)return;
  }else{
   if(!this.slots[slot])return;
   // station.arrived precedes doors.opened in a journal batch.
   if(!preview&&key==='arrival'&&this.slots.open){
    const open=this.resolve('open',e).buffer;
    end=open?Math.min(8,open.duration):.56;
   }
   end=this.schedule(slot,e,end,preview);
  }
  this.end=Math.max(this.end,at+end);
  e.musicUntil=Date.now()+end*1000;
  return slot;
 }
}
root.ServiceMusic=Object.assign(ServiceMusic,{themes,labels,score,eventSlots});
})(globalThis);
