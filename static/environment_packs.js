// The Python host owns the downloads. Reloading a tab never starts a new batch.
'use strict';
(() => {
 const panel=$('packPanel'),check=$('packCheck'),start=$('packStart'),pause=$('packPause'),
       save=$('packExport'),file=$('packImport'),layer=$('packLayer'),bar=$('packBar'),
       summary=$('packSummary'),notice=$('packNotice'),label=$('packRoute'),state=$('packState');
 let info=null,signature='',busy=false,timer,sequence=0;

 function geometry(){
  if(!draft?.segments?.length)throw Error('請先載入路線 JSON 或建立線段。');
  const {name,lat,lon,projection_lat,heading,segments}=draft;
  return {name,lat,lon,projection_lat,heading,segments:segments.map(({length,radius,heading})=>({length,radius,heading}))};
 }
 const ongoing=p=>['running','pausing','importing'].includes(p?.state);
 const amount=n=>n<1000000?Math.ceil(n/1000)+' KB':(n/1000000).toFixed(2)+' MB';
 function sameRoute(){
  try{return signature===JSON.stringify(geometry());}catch{return false;}
 }
 function render(){
  const p=info,active=ongoing(p),complete=!!p&&p.done===p.total;
  const have=p&&(layer.value==='terrain'?p.heights:layer.value==='map'?p.vectors:p.done);
  const need=p&&(layer.value==='terrain'?p.dem:layer.value==='map'?p.maps:p.total);
  check.disabled=busy||active;
  pause.hidden=!active||p.state==='importing';
  pause.disabled=busy||p?.state!=='running';
  const enableOnly=p&&have===need&&!draft?.landscape?.enabled;
  start.disabled=busy||active||!!p&&have===need&&!enableOnly;
  file.disabled=busy||active;
  file.parentElement.classList.toggle('unavailable',file.disabled);
  save.disabled=busy||active||!p?.done;
  layer.disabled=busy||active;
  bar.max=p?.total||1;bar.value=p?.done||0;
  const percent=p?Math.floor(100*p.done/p.total):0;
  const tag={running:'下載中',pausing:'正在暫停',importing:'匯入中',paused:'已暫停',batch:'可下載下一批',
             error:'作業中止',incomplete:'有缺圖'};
  state.textContent=complete?'全線備妥':(tag[p?.state]||(p?'待補齊':'尚未檢查'));
  state.dataset.complete=String(complete);
  start.textContent=active?'處理中…':enableOnly?'啟用本機環境':p&&have===need?'所選項目已備妥':p?.state==='batch'?'下載下一批':
   have?'續傳／補齊':'下載全線';
  save.textContent=p?.done&&!complete?'匯出已完成部分':'匯出環境包 ZIP';
  label.textContent=p?p.name+' · '+(p.length/1000).toFixed(1)+' km':draft?.name||'尚未載入路線';
  summary.textContent=p?percent+'%　'+p.done+' / '+p.total+' 張　·　地形 '+p.heights+'/'+p.dem+
   '　·　地圖 '+p.vectors+'/'+p.maps+'　·　已存 '+amount(p.size):'檢查範圍只讀取本機資料，不會連網。';
  notice.textContent=p?[
   active&&!sameRoute()?'目前顯示原路線進度，下載不會跟著草稿切換。':'',
   p.message,p.current?'目前圖磚 '+p.current:'',p.received?'本批新增 '+amount(p.received):'',
   p.errors?'失敗 '+p.errors+' 張':'',
   complete?'駕駛時可選「僅用本機資料」。':!active&&p.done?'已保留進度，可續傳缺少的部分。':''
  ].filter(Boolean).join('　'):'';
 }
 function reset(){
  clearTimeout(timer);sequence++;info=null;signature='';render();
 }
 function changed(){
  if(busy||ongoing(info))return;
  if(!info||!sameRoute())reset();
 }
 window.packDraftChanged=changed;
 function show(p){
  clearTimeout(timer);
  const previous=info;
  info=p;
  if(!ongoing(p)&&!sameRoute()){
   reset();notice.textContent='路線已變更，請重新檢查目前的路線。';return;
  }
  if(!ongoing(p)&&(!previous||ongoing(previous)||p.done!==previous.done))
   window.RailLandscape?.refreshPacks();
  render();
  if(ongoing(p)){
   const id=++sequence;
   timer=setTimeout(async()=>{
    if(id!==sequence)return;
    try{
     const next=await api('packs/status/'+p.token);
     if(id===sequence)show(next);
    }catch(e){
     if(id!==sequence)return;
     reset();notice.textContent='與程式失去連線，請按「檢查全線」重新取得進度。';
    }
   },750);
  }
 }
 async function run(fn){
  if(busy)return;
  busy=true;sequence++;clearTimeout(timer);render();
  let error;
  try{await fn();}
  catch(e){error=e.message||'無法讀取環境資料';if(ongoing(info))reset();}
  finally{
   busy=false;render();
   if(error){notice.textContent=error;toast(error);}
  }
 }
 async function plan(){
  const route=geometry(),key=JSON.stringify(route);
  const p=await api('packs/plan',{route});
  if(key!==JSON.stringify(geometry()))throw Error('路線已變更，請重新檢查。');
  signature=key;show(p);
  return p;
 }
 // Only enable mapped scenery for an unconfigured custom route on user action.
 function enable(){
  if(!sameRoute()||draft.landscape?.enabled)return;
  if(mutate(()=>{draft.landscape={...draft.landscape,enabled:true,corridor_m:400};})){
   void window.saveWorkshopDraft?.();
   toast('已在草稿啟用沿線環境，另存路線 JSON 可保留設定。');
  }
 }
 check.onclick=()=>run(async()=>{
  const p=await plan();
  if(p.done)window.RailLandscape?.refreshPacks();
 });
 start.onclick=()=>run(async()=>{
  const p=await plan();
  if(ongoing(p))return;
  enable();
  if(p.done===p.total||(layer.value==='map'&&p.vectors===p.maps)||(layer.value==='terrain'&&p.heights===p.dem))return;
  show(await api('packs/start',{token:p.token,layer:layer.value}));
 });
 pause.onclick=()=>run(async()=>show(await api('packs/pause',{token:info.token})));
 layer.onchange=render;
 save.onclick=()=>run(async()=>{
  if(!sameRoute()){reset();throw Error('已切換路線，請重新檢查全線。');}
  const p=await plan();
  if(!p.done||ongoing(p))return;
  const a=document.createElement('a');
  a.href='/api/packs/export/'+p.token;
  a.download=(p.name||'route').replace(/[\\/:*?"<>|]/g,'_')+'_環境包.zip';
  document.body.append(a);a.click();a.remove();
 });
 file.onchange=()=>run(async()=>{
  const zip=file.files?.[0];file.value='';
  if(!zip)return;
  if(zip.size>2*1024**3)throw Error('環境包上限為 2 GiB。');
  const p=await plan();
  if(ongoing(p))return;
  notice.textContent='正在驗證並匯入環境包，請稍候…';
  const response=await fetch('/api/packs/import/'+p.token,{method:'POST',headers:{'Content-Type':'application/zip'},body:zip});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'無法匯入環境包');
  show(result);enable();
  window.RailLandscape?.refreshPacks();
 });
 panel.addEventListener('toggle',()=>{if(panel.open)changed();});
 render();
})();
