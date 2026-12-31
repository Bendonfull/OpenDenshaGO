/* Route settings and session-only visibility controls; the simulation owns time. */
'use strict';
(function(){
const names={light_rain:'小雨',heavy_rain:'大雨',fog:'濃霧'};
const fallback={light_rain:{min_m:1000,max_m:2200},heavy_rain:{min_m:350,max_m:1000},fog:{min_m:80,max_m:300}};
const fogMinimum=()=>state?.environment?.dense_fog_visibility_m??50;
const presets=()=>state?.environment?.visibility_presets||fallback;
function config(raw={}){return {enabled:false,mode:'auto',pattern:'mixed',period_seconds:120,...clone(raw),ranges:{...clone(presets()),...clone(raw.ranges||{})}};}
function fill(prefix,raw){const c=config(raw);$(prefix+'Enabled').checked=c.enabled;$(prefix+'Mode').value=c.mode;$(prefix+'Pattern').value=c.pattern;$(prefix+'Period').disabled=c.pattern==='fixed';$(prefix+'Period').value=c.period_seconds;
 const ranges=c.mode==='auto'?presets():c.ranges;
 $(prefix+'Ranges').innerHTML='<table><thead><tr><th>天氣</th><th>MIN 公尺</th><th>MAX 公尺</th></tr></thead><tbody>'+Object.entries(names).map(([key,label])=>`<tr><td>${label}</td>${['min_m','max_m'].map(bound=>`<td><input id="${prefix}_${key}_${bound}" aria-label="${label}能見度 ${bound==='min_m'?'MIN':'MAX'}" type="number" min="${key==='fog'?fogMinimum():1}" max="20000" step="1" value="${escapeHTML(ranges[key][bound])}" ${c.mode==='auto'?'disabled':''}></td>`).join('')}</tr>`).join('')+'</tbody></table>';
}
function read(prefix){const c=config();c.enabled=$(prefix+'Enabled').checked;c.mode=$(prefix+'Mode').value;c.pattern=$(prefix+'Pattern').value;c.period_seconds=Number($(prefix+'Period').value);
 if(!$(prefix+'Period').value.trim()||!Number.isFinite(c.period_seconds)||c.period_seconds<1||c.period_seconds>86400)throw Error('能見度週期需介於 1～86400 秒');
 for(const key of Object.keys(names)){const values=['min_m','max_m'].map(bound=>{const input=$(prefix+'_'+key+'_'+bound),v=Number(input.value);if(!input.value.trim()||!Number.isFinite(v)||v<1||v>20000)throw Error('能見度需介於 1～20000 公尺');return v;});if(key==='fog'&&values[0]<fogMinimum())throw Error('濃霧最低能見度不得低於 '+fogMinimum()+' 公尺');if(values[0]>values[1])throw Error('能見度 MIN 不得大於 MAX');c.ranges[key]={min_m:values[0],max_m:values[1]};}
 return c;
}
function modeChanged(prefix){const c=$(prefix+'Mode').value==='auto'?config({enabled:$(prefix+'Enabled').checked,pattern:$(prefix+'Pattern').value,period_seconds:Number($(prefix+'Period').value)||120}):read(prefix);fill(prefix,c);}
for(const prefix of ['envVisibility','liveVisibility'])$(prefix+'Mode').onchange=()=>{try{modeChanged(prefix);}catch(e){$(prefix+'Status').textContent=e.message;}};
for(const prefix of ['envVisibility','liveVisibility'])$(prefix+'Pattern').onchange=()=>{$(prefix+'Period').disabled=$(prefix+'Pattern').value==='fixed'};
window.fillVisibility=function(){if(draft)fill('envVisibility',draft.environment?.visibility||{});};
$('envVisibilityApply').onclick=()=>{try{const c=clone(draft.environment||{});c.visibility=read('envVisibility');mutate(()=>draft.environment=c);$('envVisibilityStatus').textContent='能見度設定已存入草稿，下載 JSON 保存。';}catch(e){$('envVisibilityStatus').textContent=e.message;toast(e.message);}};
let lastKey='';
window.updateVisibility=function(s){const c=s.environment?.visibility_config||{},key=s.session_id+':'+JSON.stringify(c);
 if(key!==lastKey){fill('liveVisibility',c);lastKey=key;}
 const disabled=!s.environment?.enabled||s.done;
 $('liveVisibilityEnabled').disabled=disabled;$('liveVisibilityMode').disabled=disabled;$('liveVisibilityPattern').disabled=disabled;$('liveVisibilityPeriod').disabled=disabled||$('liveVisibilityPattern').value==='fixed';$('liveVisibilityApply').disabled=disabled;
 const e=s.environment,style=e?.visibility_pattern;
 const names={fixed:'本段固定',steps:'定時換值',drift:'平滑變化',cycle:'週期往返',incident:'特濃霧事件'};
 $('liveVisibilityNow').textContent=e?.enabled&&names[style]?names[style]+' · 室外 '+Math.round(e.outdoor_visibility_m)+' m'+(style==='drift'?' · 抽選區間 '+e.visibility_band.map(Math.round).join('～')+' m':''):'';
 for(const input of $('liveVisibilityRanges').querySelectorAll('input'))input.disabled=disabled||$('liveVisibilityMode').value==='auto';
};
$('liveVisibilityApply').onclick=async()=>{const revision=serviceRevision;try{const visibility=read('liveVisibility'),session_id=state.session_id;const result=await api('environment',{session_id,action:'visibility',visibility});if(revision!==serviceRevision)return;state=result;window.update();$('liveVisibilityStatus').textContent='已套用本班次；路線原始設定保留。';}catch(e){$('liveVisibilityStatus').textContent=e.message;toast(e.message);}};
if(draft)fillVisibility();if(state)updateVisibility(state);
})();
