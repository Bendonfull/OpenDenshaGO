/* Optional sample banks. Only JSON and decoded audio cross this boundary.
   The simulation never waits for the catalog, a file or an audio device. */
(function(root){
'use strict';
const ui=id=>document.getElementById(id);
const option=(value,textContent)=>Object.assign(document.createElement('option'),{value,textContent});
const priority=w=>(w.station?500:w.route||w.mission?400:w.train?300:w.operator?200:100)
 +Object.keys(w).length*2+Number(!!w.direction);
const matches=(when,context)=>Object.entries(when).every(([k,v])=>v===context[k]);
function sources(pack,ctx,slot){
 if(!pack)return [];
 const rows=pack.rules.filter(r=>r.clips[slot]&&matches(r.when,ctx))
  .map(r=>({rank:priority(r.when),url:r.clips[slot],kind:r.when.station?'車站':r.when.mission?'任務':r.when.route?'路線':r.when.train?'車型':r.when.operator?'公司':'方向'}));
 if(pack.trains[ctx.train]?.[slot])rows.push({rank:300,url:pack.trains[ctx.train][slot],kind:'車型'});
 if(pack.common[slot])rows.push({rank:0,url:pack.common[slot],kind:'通用'});
 return rows.sort((a,b)=>b.rank-a.rank);
}
class SoundPacks{
 constructor(media){
  this.media=media;this.audio=media.audio;this.music=media.music;this.audio.bank=this;
  this.slots=new Set();this.cache=new Map();this.invalid=[];this.list=[];this.epoch=0;this.scanId=0;
  this.selection='auto';
  try{this.selection=localStorage.getItem('rail-soundpack')||'auto'}catch{}
  ui('soundSource').onchange=e=>{
   this.selection=e.target.value;
   try{localStorage.setItem('rail-soundpack',this.selection)}catch{}
   this.apply();
  };
  ui('soundRefresh').onclick=()=>this.scan();
  this.ready=this.scan();
 }
 async scan(){
  const seq=++this.scanId;
  ui('soundSource').disabled=true;ui('soundRefresh').disabled=true;
  ui('soundInfo').textContent='正在掃描 soundpacks…';
  let data;
  try{
   const r=await fetch('/api/soundpacks',{signal:AbortSignal.timeout(6000),cache:'no-store'});
   if(!r.ok)throw Error();
   data=await r.json();
   if(!Array.isArray(data.packs))throw Error();
  }catch{data={packs:[],invalid:['讀取失敗']}}
  if(seq!==this.scanId)return;
  this.list=data.packs;this.invalid=data.invalid||[];
  const select=ui('soundSource');
  select.replaceChildren(option('auto','自動選用外接包'),option('builtin','僅用內建合成'));
  for(const p of this.list)select.append(option('pack:'+p.id,p.name+' '+p.version));
  if(this.selection.startsWith('pack:')&&!this.list.some(p=>'pack:'+p.id===this.selection))
   select.append(option(this.selection,'指定包未安裝 · 使用內建'));
  select.value=this.selection;select.disabled=false;ui('soundRefresh').disabled=false;
  this.apply();
 }
 apply(){
  this.pack=this.selection==='auto'?this.list[0]:this.list.find(p=>'pack:'+p.id===this.selection);
  this.signature=null;this.epoch++;this.cache.clear();this.audio.buffers.clear();
  this.media.announcer.clear();this.audio.reset();this.music.end=0;
  ui('musicOrigin').textContent='';
  if(this.media.state)this.media.update(this.media.state);
  this.status();
 }
 context(e={},music=true){
  const s=this.media.state||{},train=music?this.music.id():s.train_id;
  const manual=music&&this.music.choice!=='auto';
  return {train,operator:this.pack?.operators[train]||'',route:manual?'':this.media.routeName,
   station:manual?'':e.station||'',direction:e.direction||s.service_direction||'forward',
   mission:manual?'':s.mission?.id||''};
 }
 update(){
  const c=this.context(),key=JSON.stringify([c,this.media.state?.train_id,this.audio.unlocked,this.music.choice]);
  if(this.signature===key)return;
  this.signature=key;this.epoch++;this.cache.clear();this.audio.resetLoops();
  ui('musicOrigin').textContent='';
  this.slots.clear();this.total=0;this.status();this.loading=Promise.resolve();
  if(!this.pack||!this.audio.unlocked)return;
  const urls=new Set(),effect=this.context({},false);
  const collect=(obj,music)=>{for(const [slot,path] of Object.entries(obj||{}))
   if(slot.startsWith('music_')===music){urls.add(path);this.slots.add(slot)}};
  for(const [ctx,isMusic] of [[c,true],[effect,false]]){
   collect(this.pack.common,isMusic);collect(this.pack.trains[ctx.train],isMusic);
   for(const rule of this.pack.rules){
    const {station,...rest}=rule.when;
    if(matches(rest,ctx)&&(!station||!isMusic||this.music.choice==='auto'))collect(rule.clips,isMusic);
   }
  }
  const epoch=this.epoch;
  const queue=[...urls];
  const load=async()=>{
   while(queue.length&&epoch===this.epoch){
    const url=queue.shift(),buf=await this.audio.sample(url);
    if(epoch!==this.epoch)return;
    this.cache.set(url,buf);
   }
  };
  this.total=urls.size;this.status();
  this.loading=Promise.all(Array.from({length:Math.min(4,queue.length)},load)).then(()=>{
   if(epoch===this.epoch)this.status();
  });
 }
 get(slot,e={}){
  if(!this.pack||!this.slots.has(slot))return null;
  for(const row of sources(this.pack,this.context(e,slot.startsWith('music_')),slot)){
   const buffer=this.cache.get(row.url);
   if(buffer)return {...row,buffer};
  }
  return null;
 }
 status(){
  const p=this.pack,c=this.context(),s=ui('soundInfo');
  const errors=this.invalid.length?' · 略過 '+this.invalid.length+' 個無效項目':'';
  if(!p){
   s.textContent=(this.selection==='builtin'?'內建合成':this.list.length?'指定包不存在 · 已切回內建':'未安裝音樂包 · 使用內建合成')+errors;
  }else{
   const failed=[...this.cache.values()].filter(v=>!v).length;
   const stats=this.audio.unlocked&&this.cache.size<this.total?' · 正在載入':'';
   s.textContent=p.name+' '+p.version+' · '+p.count+' 檔'+(p.source?' · '+p.source:'')+stats+
    (p.missing||failed?' · 缺少或無法解碼 '+(p.missing+failed)+' 檔，已啟用備援':'')+errors;
  }
  const train=root.ServiceMusic.themes[c.train]?.[0]?.split(' · ')[0]||c.train;
  ui('soundScope').textContent=[c.operator,train,this.music.choice==='auto'?'自動比對路線與車站':'固定旋律組'].filter(Boolean).join(' · ');
 }
}
root.SoundPacks=Object.assign(SoundPacks,{sources});
})(globalThis);
