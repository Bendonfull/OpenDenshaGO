'use strict';
(() => {
 const definitions={
  power:['加速','w','ArrowUp'],brake:['減速','s','ArrowDown'],coast:['惰行','a'],
  emergency:['緊急制動','Delete'],release:['解除緊急制動','x'],horn:['鳴笛','h'],
  doors:['開／關門','Enter'],reverse:['前進／倒車','r'],skip_dwell:['跳過停站','t'],
  safety_confirm:['保安確認／復歸','k'],pause:['開始／暫停','p'],rewind:['回到上一站','PageUp']
 };
 const defaults=()=>Object.fromEntries(Object.entries(definitions).map(([cmd,[,a,b]])=>[cmd,[a,b||'']]));
 const store='rail-driver-keys-v1',bindings=$('bindingDialog'),slots=$('progressDialog'),back=$('backDialog');
 let keys=defaults(),edit,waiting=null,busy=false,origin=null;
 const format=k=>({ArrowUp:'↑',ArrowDown:'↓',ArrowLeft:'←',ArrowRight:'→',' ':'Space'}[k]|| (k.length===1?k.toUpperCase():k));
 const label=cmd=>keys[cmd].filter(Boolean).map(format).join(' / ');
 const hints=s=>typeof s==='string'?s.replace(/按 ([PKXTHRWAS])(?=[^0-9a-zA-Z]|$)/g,(_,letter)=>{
  const cmd=Object.keys(definitions).find(id=>definitions[id][1]===letter.toLowerCase());
  return cmd?'按 '+label(cmd):_;
 }).replace('W 加速、S 減速',label('power')+' 加速、'+label('brake')+' 減速'):s;
 function valid(obj){
  const all=Object.keys(definitions).flatMap(id=>obj[id]);
  const used=all.filter(Boolean);
  return Object.keys(definitions).every(id=>Array.isArray(obj[id])&&obj[id].length===2&&obj[id][0])&&
    all.every(k=>typeof k==='string'&&k.length<30)&&new Set(used).size===used.length;
 }
 try{const stored=JSON.parse(localStorage.getItem(store));if(stored&&valid(stored))keys=Object.fromEntries(Object.keys(definitions).map(id=>[id,stored[id]]));}catch{}
 function apply(){
  for(const btn of document.querySelectorAll('[data-cmd]')){
   const kbd=btn.querySelector('kbd'),cmd=btn.dataset.cmd;
   if(kbd&&definitions[cmd])kbd.textContent=label(cmd);
   if(cmd==='emergency')btn.querySelector('span').textContent='停妥按 '+label('release')+' 解除';
  }
  $('safetyConfirm').textContent=label('safety_confirm')+' · 保安確認／復歸';
  $('backDrive').querySelector('kbd').textContent=label('rewind');
  if(state)update();
 }
 function drawKeys(notice=''){
  const list=$('bindingList');list.replaceChildren();$('bindingNotice').textContent=notice;
  for(const [id,[name]] of Object.entries(definitions)){
   const row=document.createElement('div'),title=document.createElement('span');
   row.className='bindingRow';title.textContent=name;row.append(title);
   edit[id].forEach((k,n)=>{
    const button=document.createElement('button');
    button.textContent=k?format(k):'＋';button.setAttribute('aria-label',name+(n?'替代鍵':'主按鍵'));
    button.onclick=()=>{waiting={id,n};drawKeys('請按下新按鍵，Esc 取消');};
    if(waiting?.id===id&&waiting.n===n){button.className='waiting';button.textContent='按鍵…';}
    row.append(button);
   });
   const clear=document.createElement('button');clear.className='removeAlt';clear.textContent='×';
   clear.disabled=!edit[id][1];clear.title='清除替代鍵';clear.onclick=()=>{waiting=null;edit[id][1]='';drawKeys();};
   row.append(clear);list.append(row);
  }
 }
 $('keySetup').onclick=async()=>{
  if(!state||busy)return;
  if(!state.paused&&!state.done)await command('pause');
  edit=clone(keys);waiting=null;drawKeys();bindings.showModal();
 };
 $('keyReset').onclick=()=>{waiting=null;edit=defaults();drawKeys('按儲存設定套用預設按鍵');};
 $('keyCancel').onclick=()=>bindings.close();
 $('keyApply').onclick=()=>{
  if(waiting)return;
  try{localStorage.setItem(store,JSON.stringify(edit));}catch{$('bindingNotice').textContent='瀏覽器禁止儲存，請開啟本機儲存權限';return;}
  keys=edit;bindings.close();apply();toast('已儲存駕駛按鍵');
 };
 let seconds=60,loadedInterval=false;
 $('saveApply').onclick=()=>run(async()=>{
  const value=Number($('saveSeconds').value);
  if(!Number.isInteger(value)||value<1||value>3600){toast('請輸入 1～3600 的整數秒');return;}
  seconds=(await api('save-interval',{seconds:value})).seconds;
  loadedInterval=true;$('saveSeconds').value=seconds;
  toast('已設定每 '+seconds+' 秒自動存檔');
 });
 function status(s){
  if(!loadedInterval&&s.save_interval){
   seconds=s.save_interval;loadedInterval=true;$('saveSeconds').value=seconds;
  }
  $('saveDrive').disabled=s.done;
  $('saveStatus').classList.toggle('error',!!s.save_error);
  $('saveStatus').textContent=s.save_error|| (s.done?'本班次已結束':s.paused?'讀取後按 '+label('pause')+' 續駕':'行駛中每 '+seconds+' 秒自動存檔');
 }
 window.DriveControls={label,hints,status};
 apply();
 async function run(fn){
  if(busy||!state)return;
  busy=true;
  try{await fn();}catch(e){toast(e.message);}finally{busy=false;}
 }
 const session=()=>({session_id:state.session_id});
 $('saveDrive').onclick=()=>run(async()=>{
  state=await api('save',session());update();toast('已暫停並儲存，可從「讀取進度」續駕');
 });
 async function restore(data){
  const loaded=await RailLoading.run('還原班次與列車狀態',()=>api('restore',data,{quiet:true}),{key:'restore'});
  setClassic(loaded.state.game_mode==='classic',false);
  accept(loaded,false);toast(state.message);
 }
 $('resumeDrive').onclick=()=>run(async()=>{
  if(!state.paused&&!state.done)await command('pause');
  const parent=session(),result=await api('progress');
  const list=$('driveSlots');list.replaceChildren();
  if(!result.slots.length)list.textContent='尚無存檔。開始駕駛後會自動儲存。';
  result.slots.forEach((item,i)=>{
   const row=document.createElement('div'),text=document.createElement('div'),info=document.createElement('small'),button=document.createElement('button');
   row.className='driveSlot';text.textContent=(item.mission?item.mission+' · ':'')+item.route;
   info.textContent=[item.auto_used?'自動駕駛 · 不計分':'手動駕駛',item.kind||"存檔",new Date(item.updated*1000).toLocaleString('zh-TW',{hour12:false}),item.train,
    item.direction==='backward'?'逆向':'順向',clock(item.clock),item.speed.toFixed(1)+' km/h','往 '+item.next].join(' · ');
   button.textContent=i===0?'繼續上次':'讀取';
   button.onclick=()=>run(async()=>{slots.close();await restore({...parent,slot:item.slot,recent_id:item.recent_id});});
   text.append(info);row.append(text,button);list.append(row);
  });
  slots.showModal();
 });
 $('closeSlots').onclick=()=>slots.close();
 const rewind=()=>run(async()=>{
  const parent=session(),res=await api('previous',parent);
  if(!res.mark){toast('尚無更早的存檔點');return;}
  origin={...parent,...res};
  $('backDescription').textContent=res.mark.name+'　'+clock(res.mark.clock);
  back.showModal();
 });
 $('backDrive').onclick=rewind;
 $('backYes').onclick=()=>run(async()=>{
  const {session_id,mark}=origin;origin=null;back.close();
  await restore({session_id,point:mark.point});
 });
 $('backNo').onclick=()=>back.close();
 back.addEventListener('close',()=>{
  const previous=origin;origin=null;
  if(previous?.running&&!document.hidden&&previous.session_id===state.session_id)command('pause');
 });
 document.addEventListener('keydown',e=>{
  if(!e.key)return;
  const k=e.key.length===1?e.key.toLowerCase():e.key;
  if(bindings.open&&waiting){
   e.preventDefault();e.stopImmediatePropagation();
   if(e.repeat)return;
   if(k==='Escape'){waiting=null;drawKeys();return;}
   if(e.ctrlKey||e.metaKey||e.altKey||e.isComposing||['Shift','Tab','Dead','Unidentified','CapsLock','Process'].includes(k)||/^F(5|11|12)$/.test(k)){
    $('bindingNotice').textContent='請選擇單一按鍵，避開系統快捷鍵';return;
   }
   const {id,n}=waiting;
   const conflict=Object.keys(edit).find(cmd=>edit[cmd].some((v,i)=>v===k&&(cmd!==id||i!==n)));
   if(conflict){$('bindingNotice').textContent='此鍵已用於「'+definitions[conflict][0]+'」，請換一鍵';return;}
   edit[id][n]=k;waiting=null;drawKeys();return;
  }
  if(!state||currentTab!=='drive'||document.querySelector('dialog[open]')||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||
    /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)||e.target.isContentEditable)return;
  if(e.target.id==='autoDrive'&&(k===' '||k==='Enter'))e.preventDefault();
  const cmd=Object.keys(keys).find(id=>keys[id].includes(k)&&k);
  // Space must not click an emergency button that retained focus.
  if(!cmd){if((k===' '||k==='Enter')&&e.target.closest?.('[data-cmd]'))e.preventDefault();return;}
  e.preventDefault();
  if(e.repeat||busy||window.RailLoading?.busy)return;
  if(cmd==='rewind')rewind();else command(cmd);
 });
 function suspend(){
  if(!state||state.done||!state.elapsed&&state.paused)return;
  const body=JSON.stringify(session());
  if(!navigator.sendBeacon?.('/api/suspend',body))
    fetch('/api/suspend',{method:'POST',body,keepalive:true}).catch(()=>{});
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();});
 window.addEventListener('pagehide',suspend);
})();
