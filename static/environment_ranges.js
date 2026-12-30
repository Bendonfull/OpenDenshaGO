/* Range and random-weather editors; actual random draws are server-side only. */
'use strict';
(function(){
const periods={normal:'普通',peak:'尖峰',offpeak:'離峰'},actions={boarding:'上車',alighting:'下車'};
const weather={clear:'晴天',cloudy:'陰天',light_rain:'小雨',heavy_rain:'大雨',fog:'濃霧'};
function station(){return $('envStation').value==='origin'?draft.start_station:draft.stations[Number($('envStation').value)];}
function fallback(period,action){const p=draft.environment?.passengers||{},value=Number(((action==='boarding'?(p.boarding_ratio??.15)*({normal:1,peak:1.6,offpeak:.6}[period]):p.alight_ratio??.25)*100).toFixed(2)),clamped=Math.min(action==='boarding'?200:100,value);return {unit:'percent',min:clamped,max:clamped};}
function render(target,ranges,local=false){
 const global=draft.environment?.passengers?.ranges||{};
 $(target).innerHTML='<table><thead><tr>'+(local?'<th>覆寫</th>':'')+'<th>時段</th><th>需求</th><th>單位</th><th>MIN</th><th>MAX</th></tr></thead><tbody>'+Object.entries(periods).flatMap(([period,label])=>Object.entries(actions).map(([action,name])=>{
  const own=ranges?.[period]?.[action],value=own||global[period]?.[action]||fallback(period,action),id=target+'_'+period+'_'+action;
  return `<tr data-period="${period}" data-action="${action}">${local?`<td><input type="checkbox" data-range="override" aria-label="${label}${name}覆寫" ${own?'checked':''}></td>`:''}<td>${label}</td><td>${name}</td><td><select id="${id}_unit" data-range="unit" aria-label="${label}${name}單位"><option value="count" ${value.unit==='count'?'selected':''}>人數</option><option value="percent" ${value.unit==='percent'?'selected':''}>${action==='boarding'?'額定容量':'車內人數'} %</option></select></td><td><input id="${id}_min" data-range="min" type="number" min="0" value="${escapeHTML(value.min)}" aria-label="${label}${name} MIN"></td><td><input id="${id}_max" data-range="max" type="number" min="0" value="${escapeHTML(value.max)}" aria-label="${label}${name} MAX"></td></tr>`;
 })).join('')+'</tbody></table>';
 for(const row of $(target).querySelectorAll('tbody tr')){
  const unit=row.querySelector('[data-range="unit"]');
  const update=()=>{const percent=unit.value==='percent',limit=percent?(row.dataset.action==='boarding'?200:100):40000;for(const bound of ['min','max']){const input=row.querySelector(`[data-range="${bound}"]`);input.max=limit;input.step=percent?'.01':'1';}};
  unit.onchange=update;update();
 }
}
function read(target,local=false){const result={};for(const row of $(target).querySelectorAll('tbody tr')){
 if(local&&!row.querySelector('[data-range="override"]').checked)continue;
 const unit=row.querySelector('[data-range="unit"]').value,values=['min','max'].map(bound=>{const el=row.querySelector(`[data-range="${bound}"]`),v=Number(el.value);if(!el.value.trim()||!Number.isFinite(v)||v<0||v>Number(el.max)||unit==='count'&&!Number.isInteger(v)||unit==='percent'&&Math.abs(v*100-Math.round(v*100))>1e-6)throw Error('請輸入有效人數或最多兩位小數的比例');return v;});
 if(values[0]>values[1])throw Error('MIN 不得大於 MAX');
 (result[row.dataset.period]??={})[row.dataset.action]={unit,min:values[0],max:values[1]};
}return result;}
function report(fn){try{fn();$('environmentEditStatus').textContent='設定已存入草稿，下載 JSON 保存或套用試駕。';}catch(e){$('environmentEditStatus').textContent=e.message;toast(e.message);}}
window.fillGlobalRanges=function(){if(!draft)return;const ranges=draft.environment?.passengers?.ranges;$('envRangeEnabled').checked=!!ranges;render('globalPassengerRanges',ranges);};
window.fillStationRanges=function(){render('stationPassengerRanges',station()?.passengers?.ranges,true);};
window.readStationRanges=()=>read('stationPassengerRanges',true);
$('savePassengerRanges').onclick=()=>report(()=>{const c=clone(draft.environment||{});c.passengers??={};if($('envRangeEnabled').checked)c.passengers.ranges=read('globalPassengerRanges');else delete c.passengers.ranges;mutate(()=>draft.environment=c);});
window.fillRandomWeather=function(){if(!draft)return;const c=draft.environment?.weather_random||{};$('envRandomWeather').checked=!!c.enabled;$('envRandomMin').value=c.min_seconds??180;$('envRandomMax').value=c.max_seconds??600;
 $('randomWeatherWeights').innerHTML=Object.entries(weather).map(([key,label])=>`<label>${label} 權重<input id="envWeatherWeight_${key}" type="number" min="0" max="10000" step="0.01" value="${escapeHTML(c.weights?.[key]??1)}"></label>`).join('');};
$('saveRandomWeather').onclick=()=>report(()=>{const min=Number($('envRandomMin').value),max=Number($('envRandomMax').value),weights={};if(!Number.isFinite(min)||!Number.isFinite(max)||min<1||max>86400||min>max)throw Error('天氣間隔需介於 1～86400 秒，MIN 不得大於 MAX');for(const key of Object.keys(weather)){const input=$('envWeatherWeight_'+key),v=Number(input.value);if(!input.value.trim()||!Number.isFinite(v)||v<0||v>10000)throw Error('天氣權重需介於 0～10000');weights[key]=v;}if($('envRandomWeather').checked&&!Object.values(weights).some(v=>v>0))throw Error('至少啟用一種天氣');const c=clone(draft.environment||{});c.weather_random={enabled:$('envRandomWeather').checked,min_seconds:min,max_seconds:max,weights};mutate(()=>draft.environment=c);});
if(draft){fillGlobalRanges();fillStationRanges();fillRandomWeather();}
})();
