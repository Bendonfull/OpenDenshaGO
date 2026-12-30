'use strict';
(function(){
const kinds={temporary_limit:'臨時限速',construction:'施工慢行',dense_fog:'特濃霧',extended_dwell:'延長停留',skip_stop:'臨時不停靠',temporary_hold:'臨時停靠待避',signal_change:'號誌臨時切換',signal_fault:'號誌故障顯示',signal_section_fault:'區間號誌全部故障',track_obstruction:'軌道異物阻塞'};
const speedKinds=new Set(['temporary_limit','construction','dense_fog']);
let selected='';
const defaults={random_enabled:false,multi_task:false,task_interval_seconds:180,reaction_seconds:3,obstruction_bonus:10,obstruction_penalty:20,probability_percent:.01,speed_kmh:40,length_m:500,extra_dwell_seconds:30,duration_seconds:60,announce_m:1500};
const fieldNames=['reaction_seconds','name','kind','direction','start_s','end_s','speed_kmh','station_id','extra_dwell_seconds','signal_id','aspect','announce_m','duration_seconds','release','precondition','depends_on'];
const options=(values,current)=>Object.entries(values).map(([v,label])=>`<option value="${escapeHTML(v)}" ${v===current?'selected':''}>${escapeHTML(label)}</option>`).join('');
function config(){return {...defaults,...draft.operational_events,types:draft.operational_events?.types||{}}}
function stations(){return Object.fromEntries([...(draft.start_station?[draft.start_station]:[]),...draft.stations].map(s=>[s.id,s.name]));}
function signalOptions(){return Object.fromEntries((draft.objects||[]).filter(o=>o.kind==='signal').map(o=>[o.id,o.name]));}
function fill(){if(!draft)return;const c=config();for(const [k,v] of Object.entries(defaults)){const control=$('incident_'+k);if(control.type==='checkbox')control.checked=c[k];else control.value=c[k];}
 $('incidentTypes').innerHTML=Object.entries(kinds).map(([kind,label])=>`<div class="incidentType"><label><input type="checkbox" data-incident-type="${kind}" ${(c.types[kind]?.enabled??(kind!=='dense_fog'))?'checked':''}>${label}</label><label>權重<input type="number" min="0" max="10000" step="1" data-incident-weight="${kind}" value="${c.types[kind]?.weight??1}" aria-label="${label}抽選權重"></label></div>`).join('');
 const rows=draft.event_definitions||[];$('incidentList').innerHTML=rows.map(e=>`<tr class="${selected===e.id?'selectedRow':''}"><td><input type="checkbox" data-incident-enabled="${escapeHTML(e.id)}" ${e.enabled!==false?'checked':''} ${!kinds[e.kind]?'disabled':''} aria-label="啟用 ${escapeHTML(e.name||e.id)}"></td><td><button data-incident-select="${escapeHTML(e.id)}">${escapeHTML(e.name||e.id)}</button></td><td>${escapeHTML(kinds[e.kind]||'舊預留（停用）')}</td><td>${escapeHTML(({distance:'里程',time:'模擬時間',station:'車站'})[e.trigger?.type]||'—')}</td></tr>`).join('');
 const e=rows.find(e=>e.id===selected);$('incidentForm').hidden=!e||!kinds[e.kind];if(!e||!kinds[e.kind])return;
 $('incidentId').textContent=e.id;$('ev_kind').innerHTML=options(kinds,e.kind);$('ev_kind').value=e.kind;
 $('ev_station_id').innerHTML=options(stations(),e.station_id);$('ev_trigger_station').innerHTML=options(stations(),e.trigger?.station_id);
 $('ev_signal_id').innerHTML=options(signalOptions(),e.signal_id);$('ev_aspect').innerHTML=options(RailObjects.aspects,e.aspect||'yellow');
 $('ev_depends_on').innerHTML=options({'':'無',...Object.fromEntries(rows.filter(x=>x.id!==e.id&&kinds[x.kind]).map(x=>[x.id,x.name||x.id]))},e.depends_on||'');
 for(const k of fieldNames){if(['kind','station_id','signal_id','aspect','depends_on'].includes(k))continue;$('ev_'+k).value=e[k]??({direction:'both',speed_kmh:40,extra_dwell_seconds:30,announce_m:1500,duration_seconds:60,reaction_seconds:3,release:'rear',precondition:'always'}[k]??0)}
 $('ev_reaction_seconds').value=e.reaction_seconds??c.reaction_seconds;
 $('ev_trigger_type').value=e.trigger?.type||'distance';$('ev_trigger_s').value=e.trigger?.s??0;$('ev_trigger_seconds').value=e.trigger?.seconds??0;
 const speed=speedKinds.has(e.kind),range=speed||e.kind==='signal_section_fault',obstruction=e.kind==='track_obstruction',station=['extended_dwell','skip_stop','temporary_hold'].includes(e.kind),signal=['signal_change','signal_fault'].includes(e.kind);
 for(const group of ['speed','station','signal','obstruction'])$('ev_'+group+'Fields').hidden=!({speed:range,station,signal,obstruction:obstruction||speed}[group]);
 const fog=e.kind==='dense_fog';
 $('ev_fogHint').hidden=!fog;$('ev_speed_kmh').max=fog?'30':'400';
 $('ev_speedLabel').hidden=!speed;$('ev_durationLabel').hidden=!(speed&&!fog||e.kind==='signal_change');$('ev_faultHint').hidden=!['signal_fault','signal_section_fault'].includes(e.kind);$('ev_releaseLabel').hidden=!speed||fog;$('ev_extraLabel').hidden=e.kind!=='extended_dwell';$('ev_aspectLabel').hidden=e.kind!=='signal_change';$('ev_holdHint').hidden=e.kind!=='temporary_hold';
 for(const type of ['distance','time','station'])$('ev_trigger_'+type+'Fields').hidden=$('ev_trigger_type').value!==type;
}
function commit(fn){const before=clone(draft);try{fn();transaction(before,false);fill();$('incidentStatus').textContent='已存入草稿；下載路線 JSON 保存，套用並試駕後生效。'}catch(e){draft=before;fill();$('incidentStatus').textContent=e.message;toast(e.message)}}
function numeric(id,lo,hi){const raw=$(id).value,v=Number(raw);if(raw.trim()===''||!Number.isFinite(v)||v<lo||v>hi)throw Error(`數值必須介於 ${lo}～${hi}`);return v}
for(const k of Object.keys(defaults))$('incident_'+k).onchange=()=>commit(()=>{const c=config();c[k]=typeof defaults[k]==='boolean'?$('incident_'+k).checked:numeric('incident_'+k,...({task_interval_seconds:[180,86400],reaction_seconds:[0,30],obstruction_bonus:[0,1000],obstruction_penalty:[0,1000],probability_percent:[.0001,100],speed_kmh:[5,400],length_m:[10,100000],extra_dwell_seconds:[1,3600],duration_seconds:[1,3600],announce_m:[0,30000]}[k]));draft.operational_events=c});
$('incidentTypes').onchange=e=>commit(()=>{const c=config(),kind=e.target.dataset.incidentType||e.target.dataset.incidentWeight;if(!kind)return;const item={enabled:kind!=='dense_fog',weight:1,...c.types[kind]};if(e.target.dataset.incidentType)item.enabled=e.target.checked;else{const value=Number(e.target.value);if(e.target.value===''||!Number.isFinite(value)||value<0||value>10000)throw Error('權重必須介於 0～10000');item.weight=value}c.types={...c.types,[kind]:item};draft.operational_events=c});
$('incidentList').onclick=e=>{const key=e.target.dataset.incidentSelect;if(key){selected=key;fill()}};
$('incidentList').onchange=e=>{const key=e.target.dataset.incidentEnabled;if(key)commit(()=>draft.event_definitions.find(x=>x.id===key).enabled=e.target.checked)};
$('addIncident').onclick=()=>commit(()=>{const total=G.geometry(draft).length;if(total<1)throw Error('請先繪製路線');const start=Math.round(total*.4);selected=RailObjects.id('event');draft.event_definitions.push({id:selected,name:'臨時限速',kind:'temporary_limit',enabled:true,direction:'both',start_s:start,end_s:Math.min(total,start+500),speed_kmh:40,announce_m:1500,duration_seconds:60,reaction_seconds:config().reaction_seconds,release:'rear',precondition:'always',trigger:{type:'distance',s:Math.max(0,start-1500)}})});
$('deleteIncident').onclick=()=>commit(()=>{draft.event_definitions=draft.event_definitions.filter(e=>e.id!==selected);selected=''});
$('incidentForm').onchange=()=>commit(()=>{
 const e=draft.event_definitions.find(e=>e.id===selected),oldKind=e.kind,total=G.geometry(draft).length;
 e.kind=$('ev_kind').value;e.name=$('ev_name').value.trim()||kinds[e.kind];e.direction=$('ev_direction').value;e.precondition=$('ev_precondition').value;e.depends_on=$('ev_depends_on').value;
 e.announce_m=numeric('ev_announce_m',0,30000);e.duration_seconds=numeric('ev_duration_seconds',1,3600);e.release=$('ev_release').value;
 if(oldKind!==e.kind){e.name=kinds[e.kind];if(e.kind==='dense_fog'){e.speed_kmh=25;e.release='rear';}e.start_s??=Math.round(total*.4);e.end_s??=Math.min(total,e.start_s+500);e.speed_kmh??=40;e.extra_dwell_seconds??=30;e.station_id??=Object.keys(stations())[0];e.signal_id??=Object.keys(signalOptions())[0];e.aspect??='yellow';e.reaction_seconds??=config().reaction_seconds;}
 else if(speedKinds.has(e.kind)||e.kind==='signal_section_fault'){e.start_s=numeric('ev_start_s',0,total);e.end_s=numeric('ev_end_s',0,total);if(e.end_s<=e.start_s)throw Error('事件終點里程必須大於起點');if(e.kind!=='signal_section_fault'){e.speed_kmh=numeric('ev_speed_kmh',5,e.kind==='dense_fog'?30:400);e.reaction_seconds=numeric('ev_reaction_seconds',0,30)}}
 else if(['extended_dwell','skip_stop','temporary_hold'].includes(e.kind)){e.station_id=$('ev_station_id').value;if(e.kind==='extended_dwell')e.extra_dwell_seconds=numeric('ev_extra_dwell_seconds',1,3600)}
 else if(e.kind==='track_obstruction'){e.reaction_seconds=numeric('ev_reaction_seconds',0,30)}
 else{e.signal_id=$('ev_signal_id').value;e.aspect=$('ev_aspect').value;}
 const type=$('ev_trigger_type').value;e.trigger=type==='distance'?{type,s:numeric('ev_trigger_s',0,total)}:type==='time'?{type,seconds:numeric('ev_trigger_seconds',0,86400)}:{type,station_id:$('ev_trigger_station').value};
 delete e.anchors; // Explicit re-positioning repairs anchors; geometry edits are remapped separately.
});
window.fillIncidents=fill;
window.updateIncidents=function(s){const c=s.operational_events,box=$('activeIncidents');if(!c){box.hidden=true;return}box.hidden=false;const rows=c.events.filter(e=>e.status==='active');$('incidentDrivingStatus').textContent=(c.random_enabled?`本班隨機總機率 ${c.probability_percent}%`:'隨機事件未開啟')+(c.multi_task?' · 多任務':'')+' · '+(rows.length?`${rows.length} 件進行中`:'目前無進行中事件');$('activeIncidentList').replaceChildren(...rows.map(e=>{const item=document.createElement('li');item.textContent=(e.message||e.name)+(e.random?'（隨機）':'（劇本）')+(e.remaining_seconds!=null?` · 剩餘 ${Math.ceil(e.remaining_seconds)} 秒`:'')+(e.distance_to_target_m!=null?` · 距${e.target_speed_kmh===0?'停車界點':'慢行起點'} ${Math.ceil(e.distance_to_target_m)} m · 建議 ${e.recommended_brake}`:'');return item}));};
})();
