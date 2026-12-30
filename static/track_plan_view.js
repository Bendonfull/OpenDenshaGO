(function(root){
'use strict';
const $=id=>document.getElementById(id);let actual=false,cache=null,epoch=0;
try{actual=localStorage.getItem('rail-map-mode')==='actual';}catch{}
function update(){if(!$('toggleActualTracks'))return;$('toggleActualTracks').textContent=actual?'切換中心線模式':'實際軌道模式';$('toggleActualTracks').setAttribute('aria-pressed',String(actual));$('actualTracksLegend').hidden=!actual;}
root.invalidateTrackPlan=()=>{epoch++;cache=null;};
root.getEditorTrackPlan=()=>{const id=$('train')?.value,train=trains[id]||Object.values(trains)[0]||{length:141};if(cache&&cache.route===draft&&cache.epoch===epoch&&cache.id===id)return cache.model;const geo=G.geometry(draft),points=G.profile(draft,geo);if(points.length<2)return null;const sample=s=>{let lo=0,hi=geo.pieces.length;while(lo<hi){const m=(lo+hi)>>1;if(geo.pieces[m].s+geo.pieces[m].length<=s)lo=m+1;else hi=m;}const p=geo.pieces[Math.min(geo.pieces.length-1,lo)];return {...G.at(p,Math.max(0,Math.min(p.length,s-p.s))),s,z:G.heightAt(draft,p,s).z};};const model=RailTrackPlan.build(draft,points,train,{sample});cache={route:draft,epoch,id,model};return model;};
root.actualTrackMapEnabled=()=>actual;
root.drawActualTrackPlan=c=>{if(!actual)return;try{const model=root.getEditorTrackPlan();if(!model)return;const rect=$('editOverlay').getBoundingClientRect(),corners=[world({x:0,y:0}),world({x:rect.width,y:rect.height})],bounds={left:Math.min(...corners.map(p=>p.x)),right:Math.max(...corners.map(p=>p.x)),bottom:Math.min(...corners.map(p=>p.y)),top:Math.max(...corners.map(p=>p.y))};return RailTrackPlan.render(c,model,projectMap,{bounds,width:rect.width,height:rect.height});}catch(e){$('actualTracksLegend').textContent='實際軌道預覽待修正：'+e.message;}};
$('toggleActualTracks').onclick=()=>{actual=!actual;try{localStorage.setItem('rail-map-mode',actual?'actual':'center');}catch{}update();drawMap();};
update();
})(window);
