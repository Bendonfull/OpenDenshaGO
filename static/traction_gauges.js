'use strict';

(() => {
 const get=id=>document.getElementById(id);
 const panel=get('driveGauges'), bands=get('powerBands'), scale=get('powerScale');
 const speedMarker=get('driveSpeedMarker'), temperatureMarker=get('driveTempMarker');
 const colors=['#62dfc5','#74c6ff','#a5b2ff','#c1a3f7','#e2a2db','#f39ea1','#edb47d','#eed581'];
 let limitsKey='', bandElements=[];

 function setNeedle(marker,value,min,max){
  const pct=100*Math.max(0,Math.min(1,(value-min)/(max-min)));
  marker.style.left=pct+'%';
 }

 function setBands(limits){
  const key=limits.join(',');
  if(key===limitsKey)return;
  limitsKey=key;
  const max=limits.at(-1);
  bands.replaceChildren();
  scale.replaceChildren();
  bandElements=limits.map((limit,i)=>{
   const from=limits[i-1]??0, band=document.createElement('span');
   band.style.flexBasis=100*(limit-from)/max+'%';
   band.style.setProperty('--gear-color',colors[i]);
   band.textContent='P'+(i+1);
   band.title='P'+(i+1)+' · '+from+'–'+limit+' km/h';
   bands.append(band);
   return band;
  });
  for(const speed of [0,...limits]){
   const tick=document.createElement('span');
   tick.textContent=speed;
   tick.style.left=100*speed/max+'%';
   scale.append(tick);
  }
 }

 window.updateTractionGauges=function(state){
  const traction=state.traction, limits=state.train?.power_notch_limits_kmh;
  panel.hidden=!traction||!limits?.length;
  if(panel.hidden)return;
  setBands(limits);
  bandElements.forEach((band,i)=>band.classList.toggle('selected',i+1===state.notch));
  const max=limits.at(-1), speed=state.speed;
  setNeedle(speedMarker,speed,0,max);
  get('driveSpeedValue').textContent=speed.toFixed(1);
  const output=state.effective_notch??state.notch;
  const cap=traction.power_notch_max_kmh;
  get('driveGearStatus').textContent=output>0&&speed>cap+.05?
   '高於 P'+output+' 速域 · 切除牽引':
   traction.shift_up?
   '達 P'+output+' 上限 '+cap+' km/h · 加檔至 P'+(output+1):
   traction.gear_slip?'速度低於 P'+output+' 速域 · 請降檔':
   output>0?'P'+output+' 牽引上限 '+cap+' km/h':'理論最高速度 '+max+' km/h';
  get('driveGearStatus').dataset.shift=traction.shift_up||traction.gear_slip?'true':'false';

  const {temperature_c:temp,min_c:min,max_c:maxTemp,warning_c:warning,derate_c:derate}=traction;
  setNeedle(temperatureMarker,temp,min,maxTemp);
  const temperatureTrack=get('driveTempTrack');
  temperatureTrack.style.setProperty('--warn-at',100*(warning-min)/(maxTemp-min)+'%');
  temperatureTrack.style.setProperty('--derate-at',100*(derate-min)/(maxTemp-min)+'%');
  const heat=get('driveHeatGauge');
  heat.dataset.level=traction.overheating?'hot':temp>=warning?'warm':'normal';
  get('driveTempValue').textContent=temp.toFixed(1);
  get('driveBrakeTempValue').textContent=traction.brake_temperature_c?.toFixed(1)??'—';
  for(const [id,value] of [['driveTempMin',min],['driveTempWarn',warning],['driveTempDerate',derate],['driveTempMax',maxTemp]]){
   const tick=get(id);
   tick.textContent=value+'°';
   tick.style.left=100*(value-min)/(maxTemp-min)+'%';
  }
  const conditions=[];
  if(traction.overheating)conditions.push('過熱降載');
  else if(temp>=warning)conditions.push('溫度偏高');
  if(traction.wheel_slip)conditions.push('低黏著空轉');
  if(traction.gear_slip)conditions.push('高檔低速空轉');
  if(output<0&&traction.electric_brake_fraction>0)conditions.push('電制動 '+Math.round(traction.electric_brake_fraction*100)+'%');
  conditions.push('牽引效率 '+Math.round(traction.efficiency*100)+'%');
  get('driveHeatStatus').textContent=conditions.join(' · ');
 };
})();
