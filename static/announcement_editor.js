'use strict';
// Keep each owner's event templates in the canonical route draft and its history.
let announcementContext=null;
let announcementCommitInProgress=false;
function resetAnnouncementEditor(){announcementContext=null;}
function announcementOwner(id=$('announcementStation').value){
 return id==='route'?draft:id==='-1'?draft.start_station:draft.stations[Number(id)];
}
function announcementStatus(text,error=false){
 const status=$('announcementSaveStatus');status.textContent=text;status.dataset.error=String(error);
}
function fillAnnouncements(){
 if(!draft)return;
 const config=draft.announcements||{};
 $('routeAnnouncementEnabled').checked=config.enabled!==false;
 $('routeAnnouncementLanguage').value=config.language||'zh-TW';
 $('routeApproachDistance').value=config.approach_distance_m??'';
 const selector=$('announcementStation'),previous=selector.value;
 selector.innerHTML='<option value="route">整條路線預設</option>'+((draft.start_station?[[-1,draft.start_station]]:[]).concat(draft.stations.map((st,i)=>[i,st]))).map(([i,st])=>`<option value="${i}">${i===-1?'起始站：':''}${escapeHTML(st.name)}</option>`).join('');
 selector.value=[...selector.options].some(o=>o.value===previous)?previous:'route';
 const owner=announcementOwner(),selected=$('announcementEvent').value||'departed';
 $('announcementEvent').innerHTML=Object.entries(RailAnnouncer.states).map(([key,label])=>`<option value="${key}">${label}${owner?.announcements?.messages?.[key]?' · 已自訂':''}</option>`).join('');
 $('announcementEvent').value=selected in RailAnnouncer.states?selected:'departed';
 fillAnnouncementMessage();
}
function fillAnnouncementMessage(){
 const ownerId=$('announcementStation').value,owner=announcementOwner(ownerId),key=$('announcementEvent').value;
 if(!owner)return;
 const config=draft.announcements||{},own=owner.announcements?.messages?.[key]||{};
 const inherited=RailAnnouncer.template(key,ownerId==='route'?{language:config.language}:config);
 const effective=ownerId==='route'?RailAnnouncer.template(key,config):RailAnnouncer.template(key,config,owner.announcements);
 $('announcementText').value=effective.text;
 $('announcementAudio').value=own.audio||'';
 $('announcementAudio').placeholder=ownerId!=='route'&&inherited.audio?`留白沿用：${inherited.audio}`:'audio/my_station.wav';
 const source=own.text?'此對象已自訂':ownerId!=='route'&&config.messages?.[key]?.text?'沿用整條路線台詞':'使用系統預設台詞';
 $('announcementSource').textContent=`${RailAnnouncer.states[key]} · ${source}`;
 $('resetAnnouncement').textContent=ownerId==='route'?'還原此狀態預設':'此狀態沿用整條路線';
 announcementContext={ownerId,key,text:effective.text,audio:own.audio||''};
 announcementStatus('台詞已載入；切換狀態或編輯對象時，自動存入草稿。');
}
function flushAnnouncementEdits(force=false){
 if(!announcementContext||announcementCommitInProgress)return true;
 const context=announcementContext,text=$('announcementText').value.trim(),path=$('announcementAudio').value.trim();
 if(!force&&text===context.text&&path===context.audio)return true;
 if([...text].length>500){announcementStatus('廣播文字最多 500 字，尚未儲存。',true);return false;}
 if(path&&!railMedia.audio.safePath(path)){announcementStatus('音檔請使用 audio/ 內的 WAV、MP3 或 OGG 相對路徑；尚未儲存。',true);return false;}
 const owner=announcementOwner(context.ownerId);
 if(!owner){announcementStatus('編輯的站點已不存在，尚未儲存。',true);return false;}
 const item={...(text?{text}:{}),...(path?{audio:path}:{})};
 const previous=owner.announcements?.messages?.[context.key];
 // A blank text inherits; a visible default is saved only when explicitly committed.
 if(JSON.stringify(previous||{})===JSON.stringify(item))return true;
 announcementCommitInProgress=true;
 try{
  mutate(()=>{
   if(!text&&!path){
    if(owner.announcements?.messages)delete owner.announcements.messages[context.key];
   }else{
    owner.announcements??={};owner.announcements.messages??={};owner.announcements.messages[context.key]=item;
   }
  });
 }finally{announcementCommitInProgress=false;}
 announcementStatus(`${RailAnnouncer.states[context.key]}台詞已存入草稿；下載路線 JSON 可永久保存。`);
 return true;
}
for(const id of ['announcementText','announcementAudio']){
 $(id).addEventListener('input',()=>announcementStatus('台詞已修改；切換狀態、儲存或套用時會自動存入草稿。'));
 $(id).addEventListener('change',()=>flushAnnouncementEdits());
}
for(const id of ['announcementStation','announcementEvent'])$(id).onchange=()=>{
 const previous=announcementContext;
 if(!flushAnnouncementEdits()){
  if(previous)$(id).value=id==='announcementStation'?previous.ownerId:previous.key;
  return;
 }
 fillAnnouncements();
};
for(const id of ['routeAnnouncementEnabled','routeAnnouncementLanguage','routeApproachDistance'])$(id).onchange=()=>{
 const enabled=$('routeAnnouncementEnabled').checked,language=$('routeAnnouncementLanguage').value,rawDistance=$('routeApproachDistance').value;
 if(!flushAnnouncementEdits())return;
 mutate(()=>{
  const distance=rawDistance===''?null:Number(rawDistance);
  if(distance!==null&&(!Number.isFinite(distance)||distance<50||distance>5000))throw Error('進站廣播距離需介於 50～5000 m');
  draft.announcements={...draft.announcements,enabled,language};
  if(distance===null)delete draft.announcements.approach_distance_m;else draft.announcements.approach_distance_m=distance;
 });
 fillAnnouncements();
};
$('saveAnnouncement').onclick=()=>{
 if(flushAnnouncementEdits(true)){
  announcementStatus('此狀態台詞已存入草稿；可繼續修改其他狀態，或儲存全部台詞並下載 JSON。');
  toast('此狀態台詞已儲存到草稿');
 }
};
$('resetAnnouncement').onclick=()=>{
 const owner=announcementOwner(),key=$('announcementEvent').value;
 if(!owner)return;
 // Reset explicitly discards the current field and removes both text and recording overrides.
 resetAnnouncementEditor();
 announcementCommitInProgress=true;
 try{mutate(()=>{if(owner.announcements?.messages)delete owner.announcements.messages[key];});}
 finally{announcementCommitInProgress=false;}
 fillAnnouncements();announcementStatus('已還原此狀態，其他狀態保留。');
};
for(const id of ['save','apply']){
 const action=$(id).onclick;
 $(id).onclick=async event=>{if(flushAnnouncementEdits())return action.call($(id),event);};
}
$('saveAllAnnouncements').onclick=async()=>{
 if(!flushAnnouncementEdits())return;
 await $('save').onclick();
 announcementStatus('已下載包含全部台詞設定的路線 JSON；下次匯入此檔即可還原。');
};
