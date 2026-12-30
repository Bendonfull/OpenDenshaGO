'use strict';
let selectedObject=null,objectPlacement=null,objectDrag=null,objectPage=0;
let autoObjectPreview=null,autoObjectRequest=0,autoObjectSignature=null,autoSettingsDraft=null;
const objectLayers={signal:true,sign:true};
const objectNames=RailObjects;
function resetObjectEditor(){selectedObject=null;objectPlacement=null;objectPage=0;autoSettingsDraft=null;invalidateAutoObjects();RailObjects.ensure(draft);}
function objectOptions(values,value){return Object.entries(values).map(([k,v])=>`<option value="${k}" ${k===value?'selected':''}>${escapeHTML(v)}</option>`).join('');}
function currentObject(){return draft?.objects?.find(o=>o.id===selectedObject);}
function fillObjects(){
 if(!draft)return;RailObjects.ensure(draft);fillAutoObjectSettings();const obj=currentObject();$('objectForm').hidden=!obj;$('editSelectedObject').disabled=!obj;
 if(obj){$('objectId').textContent=obj.id+(obj.anchor?.orphaned?'（待重新定位）':'');$('objectType').innerHTML=objectOptions(obj.kind==='signal'?objectNames.signals:objectNames.signs,obj.type);
  for(const key of ['name','s','direction','side','height','value','control','aspect'])$('object_'+key).value=obj[key]??'';
  $('signalFields').hidden=obj.kind!=='signal';$('signFields').hidden=obj.kind!=='sign';
  $('signalAutoFields').hidden=obj.kind!=='signal'||obj.control!=='automatic';
  const stations=[...(draft.start_station?[draft.start_station]:[]),...draft.stations];
  $('object_linked_station_id').innerHTML='<option value="">依位置自動配對</option>'+stations.map(st=>`<option value="${escapeHTML(st.id)}">${escapeHTML(st.name)}</option>`).join('');
  if(obj.linked_station_id&&!stations.some(st=>st.id===obj.linked_station_id))$('object_linked_station_id').add(new Option('原關聯車站已刪除（依位置配對）',obj.linked_station_id));
  $('object_linked_station_id').value=obj.linked_station_id||'';
  $('object_linked_station_id').disabled=['block','shunting'].includes(obj.type);}
 const query=$('objectSearch').value.trim().toLowerCase(),kind=$('objectFilter').value;
 const rows=draft.objects.filter(o=>(!kind||o.kind===kind)&&(!query||(o.name+' '+o.id).toLowerCase().includes(query))).sort((a,b)=>a.s-b.s);
 objectPage=Math.min(objectPage,Math.max(0,Math.ceil(rows.length/100)-1));
 $('objectList').innerHTML=rows.slice(objectPage*100,(objectPage+1)*100).map(o=>`<tr class="${o.id===selectedObject?'selectedRow':''}"><td><button data-object-pick="${escapeHTML(o.id)}">${escapeHTML(o.name)}</button></td><td>${escapeHTML((o.kind==='signal'?objectNames.signals:objectNames.signs)[o.type])}</td><td>${Number(o.s).toFixed(2)}</td><td>${({forward:'順向',backward:'逆向',both:'雙向'})[o.direction]}</td><td>${o.anchor?.orphaned?'待定位':o.kind==='signal'?(o.control==='automatic'?'自動・初始 ':'')+objectNames.aspects[o.aspect]:'—'}</td></tr>`).join('');
 $('objectCount').textContent=`${rows.length} 筆・第 ${objectPage+1} / ${Math.max(1,Math.ceil(rows.length/100))} 頁`;
 $('objectPrev').disabled=objectPage===0;$('objectNext').disabled=(objectPage+1)*100>=rows.length;
}
function focusObject(id){selectedObject=id;const o=currentObject();if(!o)return;fillObjects();if(preview.length){const p=pointAt(o.s,preview);if(mapReady)map.panTo(toLL(p));else{ensureView($('editOverlay').clientWidth,$('editOverlay').clientHeight);const q=fromLL(toLL(p),offlineRef);view.cx=q.x;view.cy=q.y;}elevationCursor=o.s;}drawMap();}
function addObject(kind,s){if(!draft.segments.length){toast('請先建立路線');return}if(draft.objects.length>=20000){toast('沿線物件已達 20000 筆');return}
 mutate(()=>{const o={id:RailObjects.id('obj'),kind,type:kind==='signal'?'block':'speed_limit',name:kind==='signal'?'新號誌':'新標誌',s,direction:'forward',side:'left',height:kind==='signal'?3:2};if(kind==='signal')Object.assign(o,{aspect:'red',control:'automatic'});else o.value=60;o.anchor=RailObjects.anchorAt(draft,s);draft.objects.push(o);selectedObject=o.id;});fillObjects();}
for(const kind of ['signal','sign']){
 $('add'+(kind==='signal'?'Signal':'Sign')).onclick=()=>addObject(kind,Math.max(0,Math.min(editGeom.length,elevationCursor??editGeom.length/2)));
 $('place'+(kind==='signal'?'Signal':'Sign')).onclick=()=>activateObjectTool(kind);
 $('layer_'+kind).onchange=e=>{objectLayers[kind]=e.target.checked;drawMap()};
}
for(const key of ['name','s','direction','side','height','value','control','aspect'])$('object_'+key).onchange=e=>{
 const o=currentObject();if(!o)return;const numeric=['s','height','value'].includes(key),raw=e.target.value,value=numeric?Number(raw):raw;
 if(key==='value'&&o.type==='speed_release'&&raw===''){
  if(o.value!=null)mutate(()=>{markObjectEdited(o);delete o.value;});
  return;
 }
 if(numeric&&(raw===''||!Number.isFinite(value))||key==='s'&&(value<0||value>editGeom.length)||key==='height'&&(value<.3||value>15)||key==='value'&&['speed_limit','speed_warning','speed_release'].includes(o.type)&&(value<5||value>400)){toast('請輸入有效範圍內的數值');fillObjects();return}
 mutate(()=>{if(o[key]!==value)markObjectEdited(o);o[key]=value;if(key==='s')o.anchor=RailObjects.anchorAt(draft,value)});
};
$('object_linked_station_id').onchange=e=>mutate(()=>{const o=currentObject();if(!o||o.kind!=='signal')return;markObjectEdited(o);if(e.target.value)o.linked_station_id=e.target.value;else delete o.linked_station_id;});
$('enableAutoSignals').onclick=()=>{const rows=draft.objects.filter(o=>o.kind==='signal'&&o.control==='fixed');if(!rows.length){toast('沒有需要轉換的固定號誌');return;}mutate(()=>{for(const o of rows){o.control='automatic';markObjectEdited(o);}});toast(`已將 ${rows.length} 個固定號誌改為自動；可復原，套用試駕後生效。`);};
$('objectType').onchange=e=>mutate(()=>{const o=currentObject();if(!o)return;markObjectEdited(o);o.type=e.target.value;if(o.kind==='sign'&&o.value==null)o.value=60;});
$('copyObject').onclick=()=>{const o=currentObject();if(!o)return;if(draft.objects.length>=20000){toast('沿線物件已達上限');return}mutate(()=>{const copy=clone(o);copy.id=RailObjects.id('obj');delete copy.generated;copy.name+=' 複製';copy.s=Math.min(editGeom.length,copy.s+10);copy.anchor=RailObjects.anchorAt(draft,copy.s);draft.objects.push(copy);selectedObject=copy.id;});};
function removeObject(){if(!currentObject())return;mutate(()=>{draft.objects=draft.objects.filter(o=>o.id!==selectedObject);selectedObject=null;});}
$('deleteObject').onclick=removeObject;
$('moveObject').onclick=()=>{if(!currentObject())return;setTool('select');objectPlacement='move_position';updateObjectToolButtons();updateMapToolHint();};
$('objectList').onclick=e=>{const id=e.target.closest('[data-object-pick]')?.dataset.objectPick;if(id)focusObject(id);};
$('objectSearch').oninput=$('objectFilter').onchange=()=>{objectPage=0;fillObjects()};
$('objectPrev').onclick=()=>{objectPage--;fillObjects()};$('objectNext').onclick=()=>{objectPage++;fillObjects()};
function objectMapPoint(o){if(!editGeom.pieces.length||o.s<0||o.s>editGeom.length||o.anchor?.orphaned)return null;const p=pointAt(o.s,preview);if(!p)return null;const q=projectMap(p),sign=o.side==='left'?-1:1;return {x:q.x+Math.cos(p.h)*14*sign,y:q.y+Math.sin(p.h)*14*sign};}
function drawObjectMarker(c,o,ghost=false){
 const p=objectMapPoint(o);if(!p)return;
 const selected=o.id===selectedObject;c.save();
 c.fillStyle=ghost?'#ffbd711f':o.kind==='signal'?({red:'#ff6262',green:'#7bec9a',off:'#999'}[o.aspect]||'#ffdf76'):'#eaf7ff';
 c.strokeStyle=ghost?'#ffb56b':selected?'#ff9e44':'#172b37';c.lineWidth=ghost||selected?2.5:1.5;if(ghost)c.setLineDash([3,2]);
 if(o.kind==='signal'){c.beginPath();c.arc(p.x,p.y,6,0,Math.PI*2);c.fill();c.stroke();}else{c.fillRect(p.x-6,p.y-6,12,12);c.strokeRect(p.x-6,p.y-6,12,12);}
 const scale=mapReady?Math.pow(2,map.getZoom()-15):view?.scale;
 if(selected||!o.generated||scale>.35){c.fillStyle=ghost?'#ffc98e':'#eaf7ff';c.font='12px sans-serif';c.strokeStyle='#0c1720';c.lineWidth=3;c.strokeText(o.name,p.x+10,p.y-8);c.fillText(o.name,p.x+10,p.y-8);}c.restore();
}
function drawObjects(c){
 for(const o of draft.objects||[])if(objectLayers[o.kind])drawObjectMarker(c,o);
 for(const o of autoObjectPreview?.route.objects||[])if(autoObjectPreviewIds.has(o.id)&&objectLayers[o.kind])drawObjectMarker(c,o,true);
}
function markObjectEdited(o){if(o?.generated)o.generated={...o.generated,edited:true};}
function updateObjectToolButtons(){
 const active={signal:'toolSignal',sign:'toolSign',move_pick:'toolObjectMove',move_position:'toolObjectMove',delete:'toolObjectDelete'}[objectPlacement];
 for(const id of ['toolSignal','toolSign','toolObjectMove','toolObjectDelete'])$(id).classList.toggle('selected',id===active);
 $('toolSelect').classList.toggle('selected',tool==='select'&&!objectPlacement);
 $('toolObjectDelete').classList.toggle('danger',objectPlacement==='delete');
 $('editOverlay').style.cursor=objectPlacement==='delete'?'not-allowed':objectPlacement?'crosshair':tool==='select'?'default':'crosshair';
}
function updateMapToolHint(){
 const hints={signal:'新增號誌：點選軌道放置；可連續新增，Escape 結束。',sign:'新增標誌：點選軌道放置；可連續新增，Escape 結束。',move_pick:'移動號誌／標誌：先點選要移動的物件。',move_position:'移動號誌／標誌：點選軌道上的新位置；Escape 取消。',delete:'刪除號誌／標誌：點選物件刪除；可按復原還原，Escape 結束。'};
 const tools={select:'選取／拖曳：點選或拖動路線節點、號誌及標誌。',line:'直線：從起點拉到終點，或依序點兩點。',arc:'圓弧：依圓弧半徑與方向繪製。',station:'新增站點：點選路線上的月台中心。',origin:'設定起始站：點選路線上的起始月台中心。',scissors:'剪刀分段：點選軌道的分割位置。',pan:'移動地圖：拖動底圖調整檢視位置。'};
 $('mapToolHint').textContent=hints[objectPlacement]||tools[tool]||'';
}
function cancelObjectTool(){
 if(objectDrag){draft=objectDrag.before;objectDrag=null;}
 objectPlacement=null;updateObjectToolButtons();
}
function activateObjectTool(mode){setTool('select');selectedNode=selectedSegment=-1;selectionUI();objectPlacement=mode;updateObjectToolButtons();updateMapToolHint();}
$('toolSignal').onclick=()=>activateObjectTool('signal');$('toolSign').onclick=()=>activateObjectTool('sign');
$('toolObjectMove').onclick=()=>activateObjectTool('move_pick');$('toolObjectDelete').onclick=()=>activateObjectTool('delete');
$('editSelectedObject').onclick=()=>{
 if(currentObject()&&window.openWorkshopSection?.('wayside')!==false)
  $('objectForm').scrollIntoView?.({behavior:'smooth',block:'start'});
};
function hitObject(p){return (draft.objects||[]).filter(o=>objectLayers[o.kind]).map(o=>({o,p:objectMapPoint(o)})).filter(v=>v.p&&Math.hypot(v.p.x-p.x,v.p.y-p.y)<11).sort((a,b)=>Math.hypot(a.p.x-p.x,a.p.y-p.y)-Math.hypot(b.p.x-p.x,b.p.y-p.y))[0]?.o;}
const objectCanvas=$('editOverlay');
objectCanvas.addEventListener('pointerdown',e=>{
 if(e.button!==0||tool!=='select')return;const p=eventPoint(e);
 if(objectPlacement){
  e.stopImmediatePropagation();e.preventDefault();
  if(objectPlacement==='move_pick'||objectPlacement==='delete'){
   const hit=hitObject(p);if(!hit){toast('請點選可見的號誌或標誌');return;}
   selectedObject=hit.id;selectedNode=selectedSegment=-1;
   if(objectPlacement==='delete')removeObject();else{objectPlacement='move_position';fillObjects();drawMap();}
   updateObjectToolButtons();updateMapToolHint();return;
  }
  const match=G.closest(world(p),editGeom.pieces);
  if(!match||Math.hypot(projectMap(match).x-p.x,projectMap(match).y-p.y)>25){toast('請點選路線 25 像素內');return;}
  const mode=objectPlacement;
  if(mode==='move_position'){
   const o=currentObject();if(!o){objectPlacement='move_pick';updateMapToolHint();return;}
   mutate(()=>{markObjectEdited(o);o.s=match.s;o.anchor=RailObjects.anchorAt(draft,o.s);});objectPlacement='move_pick';
  }else addObject(mode,match.s);
  updateObjectToolButtons();updateMapToolHint();return;
 }
 const hit=hitObject(p);
 if(!hit){selectedObject=null;fillObjects();return;}
 e.stopImmediatePropagation();e.preventDefault();selectedObject=hit.id;selectedNode=selectedSegment=-1;
 objectDrag={before:clone(draft),pointer:e.pointerId};objectCanvas.setPointerCapture(e.pointerId);fillObjects();drawMap();
},true);
objectCanvas.addEventListener('pointermove',e=>{
 if(objectPlacement){e.stopImmediatePropagation();return;}
 if(!objectDrag)return;e.stopImmediatePropagation();const match=G.closest(world(eventPoint(e)),editGeom.pieces),o=currentObject();
 if(match&&o&&Math.abs(match.s-o.s)>.0001){o.s=match.s;o.anchor=RailObjects.anchorAt(draft,o.s);markObjectEdited(o);fillObjects();drawMap();}
},true);
objectCanvas.addEventListener('pointerup',e=>{if(!objectDrag)return;e.stopImmediatePropagation();if(objectCanvas.hasPointerCapture(e.pointerId))objectCanvas.releasePointerCapture(e.pointerId);const before=objectDrag.before;objectDrag=null;transaction(before);},true);
objectCanvas.addEventListener('pointercancel',e=>{if(!objectDrag)return;e.stopImmediatePropagation();draft=objectDrag.before;objectDrag=null;fillObjects();drawMap();},true);
document.addEventListener('keydown',e=>{
 if(currentTab!=='editor'||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return;
 if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();cancelObjectTool();pendingStart=null;if(drag)draft=drag.base;drag=null;fillEditor();updateMapToolHint();}
 if(e.key==='Delete'&&currentObject()){e.preventDefault();e.stopImmediatePropagation();removeObject();}
},true);
$('applyBatchLimit').onclick=()=>{if(!selectedSegments.size){toast('請先選取區段');return}const value=$('batchLimit').value;if(value===''||!Number.isFinite(+value)||+value<5||+value>400||+value%5!==0){toast('限速需為 5～400 km/h，間隔 5');return}mutate(()=>{for(const i of selectedSegments)draft.segments[i].limit=+value;});toast('已套用選取區段限速；請視需要重算時刻');};
$('clearBatchLimit').onclick=()=>{if(!selectedSegments.size){toast('請先選取區段');return}mutate(()=>{for(const i of selectedSegments)draft.segments[i].limit=null;});toast('已取消選取區段手動限速，恢復自動計算');};
let routeCheckSerial=0,routeIssueSignature=null,routeIssueResults=[];
function routeCheckSignature(){return JSON.stringify([draft,workshopTrainId()]);}
function invalidateRouteCheck(){++routeCheckSerial;routeIssueSignature=null;routeIssueResults=[];$('routeIssues').textContent='路線或車型已變更，請重新檢查';}
window.invalidateRouteCheck=invalidateRouteCheck;
$('train').addEventListener('change',invalidateRouteCheck);
$('checkRoute').onclick=async()=>{
 if(window.flushAnnouncementEdits&&!flushAnnouncementEdits())return;
 const signature=routeCheckSignature(),serial=++routeCheckSerial;
 routeIssueSignature=null;routeIssueResults=[];$('routeIssues').textContent='檢查中…';
 try{
  const result=await api('check-route',{route:clone(draft),train:workshopTrainId()});
  if(serial!==routeCheckSerial)return;
  if(signature!==routeCheckSignature()){invalidateRouteCheck();return;}
  routeIssueSignature=signature;routeIssueResults=result.issues;
  const scope=result.stats?.grade_train?`<p>坡度檢查車型：${escapeHTML(result.stats.grade_train)}｜${result.stats.grade_directions.includes('backward')?'順向＋逆向':'順向'}（原路線里程）</p>`:'';
  $('routeIssues').innerHTML=`<p>${result.ok?'未發現阻止試駕的錯誤':'請先修正錯誤'}・${result.issues.length} 項</p>`+scope+result.issues.map((i,index)=>`<p><strong>${i.severity==='error'?'錯誤':'提醒'}</strong> ${escapeHTML(i.message)} ${i.object_id?`<button data-issue-object="${escapeHTML(i.object_id)}">定位物件</button>`:Number.isInteger(i.segment_index)?`<button data-issue-grade="${index}">${i.code==='height_junction_gap'?'定位接點':'定位坡段'}</button>`:''}</p>`).join('');
 }catch(e){if(serial===routeCheckSerial)$('routeIssues').textContent=e.message;}
};
$('routeIssues').onclick=e=>{
 const button=e.target.closest('button');if(!button)return;
 if(routeIssueSignature!==routeCheckSignature()){invalidateRouteCheck();return;}
 const id=button.dataset.issueObject;if(id){if(window.openWorkshopSection?.('wayside')!==false)focusObject(id);return;}
 const index=button.dataset.issueGrade;if(index==null)return;
 const issue=routeIssueResults[+index];if(!issue||!draft.segments[issue.segment_index]
  ||window.openWorkshopSection?.('segments')===false)return;
 selectedSegment=issue.segment_index;selectedNode=-1;segmentPage=Math.floor(selectedSegment/PAGE_SIZE);
 selectedObject=null;elevationCursor=issue.s;
 const span=Math.min(editGeom.length,Math.max(100,(issue.end_s-issue.start_s)*1.3));
 elevationView={start:Math.max(0,issue.s-span/2),span,zScale:1};
 if(preview.length){const p=pointAt(issue.s,preview);if(mapReady)map.panTo(toLL(p));else{ensureView($('editOverlay').clientWidth,$('editOverlay').clientHeight);const q=fromLL(toLL(p),offlineRef);view.cx=q.x;view.cy=q.y;}}
 renderTables();selectionUI();drawMap();$('elevation').focus();
};
$('manualSignalAspect').innerHTML=objectOptions(objectNames.aspects,'red');
$('signalLegend').innerHTML=Object.entries(objectNames.aspects).map(([aspect,label])=>`<div><dt><span class="signalSwatch" data-aspect="${aspect}" aria-hidden="true"></span>${escapeHTML(label)}</dt><dd>${escapeHTML(objectNames.aspectMeanings[aspect])}</dd></div>`).join('');
function describeManualAspect(){const aspect=$('manualSignalAspect').value;$('manualAspectMeaning').textContent=objectNames.aspectMeanings[aspect]||'請選擇燈號';}
$('manualSignalAspect').addEventListener('change',describeManualAspect);describeManualAspect();
function updateSignalOverrideSelection(){
 const selected=(route?.objects||[]).find(o=>o.id===$('manualSignal').value),automatic=selected?.control==='automatic';
 $('signalDurationLabel').hidden=!automatic;$('setManualSignal').textContent=automatic?'臨時覆寫燈號':'設定本班次燈號';
 const runtime=(state?.wayside||[]).find(o=>o.id===selected?.id),override=selected&&state?.signal_overrides?.[selected.id];
 const expires=selected&&state?.signal_override_until?.[selected.id],remaining=expires!=null?Math.max(0,expires-(state.elapsed||0)):runtime?.override_remaining;
 $('signalOverrideStatus').textContent=override?`目前覆寫：${objectNames.aspects[override]}`+(remaining!=null?`・剩餘 ${Math.ceil(remaining)} 模擬秒`:'・本班次有效'):selected?(automatic?'自動控制中；覆寫秒數採模擬時間，暫停時不倒數。':'手動控制中；設定僅在本班次有效。'):'沒有可臨時設定的適用號誌';
 $('resetManualSignal').disabled=!selected||!override;
}
$('manualSignal').addEventListener('change',updateSignalOverrideSelection);
function updateWayside(s){
 const all=route?.objects||[],direction=s.service_direction||'forward';
 const rows=all.filter(o=>o.kind==='signal'&&['manual','automatic'].includes(o.control)&&[direction,'both'].includes(o.direction));
 const selected=$('manualSignal').value,signature=JSON.stringify(rows.map(o=>[o.id,o.name,o.control]));
 if($('manualSignal').dataset.signature!==signature){$('manualSignal').innerHTML=rows.map(o=>`<option value="${escapeHTML(o.id)}">${escapeHTML(o.name)}${o.control==='automatic'?'（自動）':''}</option>`).join('');if(rows.some(o=>o.id===selected))$('manualSignal').value=selected;$('manualSignal').dataset.signature=signature;}
 $('setManualSignal').disabled=!rows.length;
 const next=(s.wayside||[]).filter(o=>o.kind==='signal'&&o.on_path!==false&&!o.reserved_for&&o.s>=s.s&&[direction,'both'].includes(o.direction||'forward')).sort((a,b)=>a.s-b.s)[0];
 $('waysideStatus').textContent=next?`前方 ${Math.round(next.s-s.s)} m：${next.track_id&&!next.name.startsWith(next.track_id)?next.track_id+' ':''}${next.name}・${objectNames.aspects[next.aspect]}`:'前方 5 km 內無適用號誌';
 $('waysideMeaning').textContent=next?(objectNames.aspectMeanings[next.aspect]||'無有效燈號，請確認設定。')+(next.aspect_reason?'\n原因：'+next.aspect_reason:''):'';
 const neighbors=$('parallelSignals');
 if(neighbors){
  const facing=(s.wayside||[]).filter(o=>o.kind==='signal'&&o.track_id&&o.on_path===false&&o.s>=s.s&&[direction,'both'].includes(o.direction));
  const first=facing.reduce((a,b)=>!a||b.s<a.s?b:a,null);
  neighbors.hidden=!first;
  neighbors.textContent=first?'同向鄰軌 · '+Math.round(first.s-s.s)+' m  '+facing.filter(o=>Math.abs(o.s-first.s)<.1).map(o=>o.track_label+' '+objectNames.aspects[o.aspect]).join(' ／ '):'';
  neighbors.title=first?facing.filter(o=>Math.abs(o.s-first.s)<.1).map(o=>o.track_label+' · '+o.aspect_reason).join('\n'):'';
 }
 updateSignalOverrideSelection();
}
async function changeSessionSignal(reset=false){
 const selected=(route?.objects||[]).find(o=>o.id===$('manualSignal').value),seconds=Number($('signalDuration').value);
 if(!selected)return;
 if(!reset&&selected.control==='automatic'&&(!Number.isFinite(seconds)||seconds<1||seconds>600)){toast('自動號誌覆寫時間需為 1～600 秒');return;}
 const revision=serviceRevision;
 try{const next=await api('signal',{id:selected.id,aspect:$('manualSignalAspect').value,seconds,reset,session_id:state.session_id});if(revision===serviceRevision){state=next;update();}}catch(e){toast(e.message);}
}
$('setManualSignal').onclick=()=>changeSessionSignal(false);$('resetManualSignal').onclick=()=>changeSessionSignal(true);
window.resetObjectEditor=resetObjectEditor;window.fillObjects=fillObjects;window.drawObjects=drawObjects;window.updateWayside=updateWayside;

// Generation is a reviewable draft operation; the active driving session is untouched.
let autoObjectPreviewIds=new Set();
function fillAutoObjectSettings(){
 const signature=Object.keys(trains).join('|');
 if($('autoObjectTrain').dataset.trains!==signature){$('autoObjectTrain').innerHTML=Object.entries(trains).map(([id,t])=>`<option value="${escapeHTML(id)}">${escapeHTML(t.name)}</option>`).join('');$('autoObjectTrain').dataset.trains=signature;}
 const settings=draft.auto_object_settings||null;
 const saved=JSON.stringify(settings);
 if(autoSettingsDraft===saved&&$('autoObjectTrain').value)return;
 autoSettingsDraft=saved;
 $('autoObjectTrain').value=settings?.train_id&&trains[settings.train_id]?settings.train_id:workshopTrainId();
 $('autoObjectDirection').value=settings?.direction||'both';$('autoObjectSide').value=settings?.side||'left';$('autoObjectMode').value=settings?.mode||'refresh';$('autoBlockSpacing').value=settings?.block_spacing_m??'';
 for(const [id,key] of [['autoSignals','signals'],['autoSpeedSigns','speed_signs'],['autoStationSigns','station_signs'],['autoKilometers','kilometers']])$(id).checked=settings?.[key]!==false;
}
function autoObjectOptions(){return {direction:$('autoObjectDirection').value,side:$('autoObjectSide').value,mode:$('autoObjectMode').value,block_spacing_m:$('autoBlockSpacing').value===''?null:Number($('autoBlockSpacing').value),signals:$('autoSignals').checked,speed_signs:$('autoSpeedSigns').checked,station_signs:$('autoStationSigns').checked,kilometers:$('autoKilometers').checked};}
function autoSignature(){return JSON.stringify([draft,$('autoObjectTrain').value,autoObjectOptions()]);}
function invalidateAutoObjects(message){
 const had=autoObjectPreview||autoObjectSignature;autoObjectPreview=null;autoObjectSignature=null;autoObjectPreviewIds=new Set();++autoObjectRequest;
 $('applyAutoObjects').hidden=$('cancelAutoObjects').hidden=true;$('previewAutoObjects').disabled=false;
 if(message||had)$('autoObjectStatus').textContent=message||'路線或設定已變更，請重新預覽配置。';
}
for(const id of ['autoObjectTrain','autoObjectDirection','autoObjectSide','autoObjectMode','autoBlockSpacing','autoSignals','autoSpeedSigns','autoStationSigns','autoKilometers'])$(id).addEventListener('change',()=>{invalidateAutoObjects('設定已變更，請重新預覽配置。');drawMap();});
$('previewAutoObjects').onclick=async()=>{
 if(window.flushAnnouncementEdits&&!flushAnnouncementEdits())return;
 invalidateAutoObjects();const serial=++autoObjectRequest,signature=autoSignature(),options=autoObjectOptions();
 if(!draft.segments.length){$('autoObjectStatus').textContent='請先建立路線再產生配置。';return;}
 const spacing=options.block_spacing_m;
 if(spacing!==null&&(!Number.isFinite(spacing)||spacing<100||spacing>100000)){$('autoObjectStatus').textContent='閉塞間距需為 100～100000 m，或留白自動。';return;}
 autoObjectSignature=signature;$('previewAutoObjects').disabled=true;$('autoObjectStatus').textContent='計算配置中…';
 try{
  const result=await api('generate-objects',{route:clone(draft),train:$('autoObjectTrain').value,options});
  if(serial!==autoObjectRequest)return;
  if(signature!==autoSignature()){invalidateAutoObjects('路線或設定已變更，請重新預覽配置。');drawMap();return;}
  if(!Array.isArray(result.route?.objects)||!result.stats)throw Error('配置回傳格式無效');
  autoObjectPreview=result;
  const old=new Map((draft.objects||[]).map(o=>[o.id,JSON.stringify(o)]));
  autoObjectPreviewIds=new Set(result.route.objects.filter(o=>JSON.stringify(o)!==old.get(o.id)).map(o=>o.id));
  const t=result.stats;
  const plans=t.station_approaches||[];
  const approach=plans.length?'\n進站分級：新增 '+t.progressive_signals+' 個減速號誌，合併 '+t.merged_approach_stages+' 個級別。\n'+plans.slice(0,8).map(p=>`${p.direction==='backward'?'逆向':'順向'} ${p.station}｜站間 ${Math.round(p.available_m)} m｜估計最高 ${Math.round(p.peak_kmh)} km/h｜`+p.stages.map(s=>`${objectNames.aspects[s.aspect]} ${s.speed_kmh}：停車前 ${Math.round(p.stop_s-s.s)} m`).join(' → ')).join('\n')+(plans.length>8?'\n其餘車站請在地圖預覽配置。':''):'';
  $('autoObjectStatus').textContent=`${t.train_name}・車長 ${t.train_length_m} m\n將產生 ${t.signals} 個號誌、${t.signs} 個標誌；保留 ${t.preserved} 個，更新 ${t.removed} 個原自動物件。\n閉塞間距 ${Math.round(t.block_spacing_m)} m（車型建議 ${Math.round(t.recommended_spacing_m)} m）。橘色空心圖示為預覽。`+approach+(result.warnings?.length?'\n'+result.warnings.join('\n'):'');
  $('applyAutoObjects').hidden=$('cancelAutoObjects').hidden=false;drawMap();
 }catch(e){if(serial===autoObjectRequest)invalidateAutoObjects('配置失敗：'+e.message);}
 finally{if(serial===autoObjectRequest)$('previewAutoObjects').disabled=false;}
};
$('applyAutoObjects').onclick=()=>{
 if(!autoObjectPreview||autoObjectSignature!==autoSignature()){invalidateAutoObjects('路線或設定已變更，請重新預覽配置。');drawMap();return;}
 const result=autoObjectPreview;setTool('select');selectedObject=null;
 mutate(()=>{draft.objects=clone(result.route.objects);draft.auto_object_settings=clone(result.route.auto_object_settings);});
 $('autoObjectStatus').textContent=`已套用 ${result.stats.generated} 個配置物件。可選取編輯或復原；請下載路線 JSON 保存。`;drawMap();
};
$('cancelAutoObjects').onclick=()=>{invalidateAutoObjects('已取消預覽，路線物件未變更。');drawMap();};
window.cancelObjectTool=cancelObjectTool;window.updateMapToolHint=updateMapToolHint;window.invalidateAutoObjects=invalidateAutoObjects;
