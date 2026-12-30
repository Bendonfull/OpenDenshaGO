/* Move existing panel nodes so controls, open state and event handlers survive. */
'use strict';
(function(){
const key='rail-sidebar-layout-v1';
const defaults=[['safetyPanel','drivingAssist','drivingMapPanel','activeIncidents'],['environmentPanel','operationPanel','waysidePanel','trainPanel','performancePanel','audioPanel','eventLogPanel']];
const columns=[$('sidebarNear'),$('sidebarOuter')],panels=new Map(defaults.flat().map(id=>[id,$(id)]));
let dragged=null,marker=null;
function normalize(value){const seen=new Set(),out=[[],[]];if(Array.isArray(value)&&value.length===2)for(let i=0;i<2;i++)if(Array.isArray(value[i]))for(const id of value[i])if(panels.has(id)&&!seen.has(id)){out[i].push(id);seen.add(id);}for(let i=0;i<2;i++)for(const id of defaults[i])if(!seen.has(id)){out[i].push(id);seen.add(id);}return out;}
function apply(layout){normalize(layout).forEach((ids,i)=>ids.forEach(id=>columns[i].append(panels.get(id))));}
function snapshot(){return columns.map(c=>[...c.children].filter(n=>n.dataset?.sidePanel).map(n=>n.id));}
function save(){try{localStorage.setItem(key,JSON.stringify({version:1,columns:snapshot()}));}catch{} }
function cleanup(){dragged?.classList.remove('draggingPanel');columns.forEach(c=>c.classList.remove('dragOverColumn'));marker?.remove();marker=null;dragged=null;}
function move(id,column,before=null){const panel=panels.get(id);if(!panel||!columns.includes(column)||before===panel)return;column.insertBefore(panel,before);save();}
for(const [id,panel] of panels){const head=panel.tagName==='DETAILS'?panel.querySelector(':scope > summary'):panel;
 const handle=document.createElement('button');handle.type='button';handle.className='panelDragHandle';handle.draggable=true;handle.textContent='⠿';handle.setAttribute('aria-label','移動'+(panel.querySelector('summary,h3')?.textContent.trim()||id));handle.title='拖曳調整位置；方向鍵可移動面板';handle.dataset.dragPanel=id;head.append(handle);
 handle.onclick=e=>{e.preventDefault();e.stopPropagation();};
 handle.addEventListener('dragstart',e=>{dragged=panel;panel.classList.add('draggingPanel');e.dataTransfer?.setData('text/plain',id);if(e.dataTransfer)e.dataTransfer.effectAllowed='move';e.stopPropagation();});
 handle.addEventListener('dragend',cleanup);
 handle.addEventListener('keydown',e=>{if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();e.stopPropagation();const col=panel.parentElement,index=columns.indexOf(col),siblings=[...col.children].filter(n=>n.dataset?.sidePanel),at=siblings.indexOf(panel);
  if(e.key==='ArrowUp'&&at>0)move(id,col,siblings[at-1]);
  if(e.key==='ArrowDown'&&at<siblings.length-1)move(id,col,siblings[at+2]||null);
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){const target=columns[e.key==='ArrowLeft'?0:1];if(target!==col){const peers=[...target.children].filter(n=>n.dataset?.sidePanel);move(id,target,peers[at]||null);}}
  handle.focus();
 });
}
for(const column of columns){column.addEventListener('dragover',e=>{if(!dragged)return;e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect='move';columns.forEach(c=>c.classList.toggle('dragOverColumn',c===column));
 const peers=[...column.children].filter(n=>n.dataset?.sidePanel&&n!==dragged&&!n.hidden),before=peers.find(n=>e.clientY<n.getBoundingClientRect().top+n.getBoundingClientRect().height/2);
 if(!marker){marker=document.createElement('div');marker.className='panelDropMarker';marker.setAttribute('aria-hidden','true');}column.insertBefore(marker,before||null);
 });
 column.addEventListener('drop',e=>{if(!dragged)return;e.preventDefault();move(dragged.id,column,marker?.parentElement===column?marker:null);cleanup();});
}
$('resetSidebarLayout').onclick=()=>{cleanup();apply(defaults);try{localStorage.removeItem(key);}catch{};};
try{const saved=JSON.parse(localStorage.getItem(key)||'null');if(saved?.version===1)apply(saved.columns);}catch{}
window.RailSidebar={snapshot,reset:()=>$('resetSidebarLayout').click()};
})();
