/* OpenDenshaGO 0.3.2.2a: centered platforms and independent T-to-L endpoint paths.
 * Signed offsets are relative to the original FORWARD track: left < 0, right > 0.
 * Optional stopping rails align the scene and synchronize directional door sides.
 */
(function(root){
'use strict';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const copy=o=>JSON.parse(JSON.stringify(o));
function deck(id,offset,width=5,length=null,shift=0,level=0,roof=true){return {id,offset_m:offset,width_m:width,length_m:length,center_shift_m:shift,level_m:level,roof};}
function track(offset,level=0){return {offset_m:offset,level_m:level};}
function preset(type='side',side='right',style='canopy'){
 const sign=side==='left'?-1:1;
 let platforms=[],tracks=[];
 switch(type){
 case 'side':platforms=[deck('P1',sign*5.2)];break;
 case 'both_sides':platforms=[deck('P1',-5.2),deck('P2',5.2)];break;
 case 'island':platforms=[deck('P1',sign*5.4,5.4)];tracks=[track(sign*10.8)];break;
 case 'double_island':platforms=[deck('P1',-5.4,5.4),deck('P2',5.4,5.4)];tracks=[track(-10.8),track(10.8)];break;
 case 'stacked_side':platforms=[deck('P1',sign*5.2,5),deck('P2',sign*5.2,5,null,0,6)];tracks=[track(0,6)];break;
 case 'custom':platforms=[deck('P1',sign*5.2)];break;
 default:throw Error('未知月台配置');
 }
 if(style==='open')platforms.forEach(p=>p.roof=false);
 return centerPlatforms({type,style,platforms,tracks});
}
function centerPlatforms(cfg){const left=Math.min(...cfg.platforms.map(p=>p.offset_m-p.width_m/2)),right=Math.max(...cfg.platforms.map(p=>p.offset_m+p.width_m/2)),shift=(left+right)/2;cfg.main_track={offset_m:(cfg.main_track?.offset_m||0)-shift,level_m:cfg.main_track?.level_m||0};cfg.platforms.forEach(p=>p.offset_m-=shift);(cfg.tracks||[]).forEach(t=>t.offset_m-=shift);return cfg;}
function stationSurfaces(st,direction='forward'){
 const cfg=st?.station_scene;if(!cfg||!Array.isArray(cfg.platforms)||!cfg.platforms.length)return [];
 const flipped=direction==='backward'?-1:1;
 const active=activeTrack(cfg,direction,st.stop_enabled!==false);
 const baseLength=Number(st.platform)||160;
 return cfg.platforms.map(p=>{
  const width=clamp(+p.width_m||5,1.5,24),offset=((+p.offset_m||0)-active.offset_m)*flipped;
  const length=clamp(+(p.length_m??baseLength)||baseLength,10,1000);
  const shift=(+p.center_shift_m||0)*flipped;
  return {id:p.id,station:st,center:st.center+shift,start:st.center+shift-length/2,end:st.center+shift+length/2,
   left:offset-width/2,right:offset+width/2,level:(+p.level_m||0)-active.level_m,roof:p.roof===true,
   style:cfg.style||'canopy',appearance:p.appearance};
 });
}
function extraTracks(st,direction='forward'){
 const cfg=st?.station_scene;if(!cfg||!Array.isArray(cfg.tracks))return [];
 const mult=direction==='backward'?-1:1;
 const active=activeTrack(cfg,direction,st.stop_enabled!==false);
 const rows=cfg.stopping_tracks?allTracks(cfg).filter(t=>t.id!==active.id):cfg.tracks;
 return rows.map(t=>({offset:((+t.offset_m||0)-(active.offset_m||0))*mult,level:(+t.level_m||0)-(active.level_m||0)}));
}
function allTracks(cfg){return [{id:'T0',offset_m:0,level_m:0,...cfg.main_track},...(cfg.tracks||[]).map((t,i)=>({...t,id:t.id||'T'+(i+1)}))];}
function ensure(cfg){
 cfg.platforms.forEach(p=>{for(const [k,v] of Object.entries({offset_m:5.2,width_m:5,length_m:null,center_shift_m:0,level_m:0,roof:true}))if(p[k]===undefined)p[k]=v;});
 const used=new Set(['T0']);(cfg.tracks||[]).forEach((t,i)=>{let id=t.id;if(!id||used.has(id)){let n=1;while(used.has('T'+n))n++;id='T'+n;}t.id=id;if(t.level_m===undefined)t.level_m=0;used.add(id);});
 cfg.main_track=cfg.main_track||{offset_m:0,level_m:0};
 cfg.stopping_tracks=cfg.stopping_tracks||{forward:['T0'],backward:['T0']};
 cfg.active_tracks=cfg.active_tracks||{};
 for(const dir of ['forward','backward']){let list=cfg.stopping_tracks[dir];list=Array.isArray(list)?list.filter((v,i,a)=>used.has(v)&&a.indexOf(v)===i):[];if(!list.length)list=['T0'];cfg.stopping_tracks[dir]=list;if(cfg.active_tracks[dir]!=='random'&&!list.includes(cfg.active_tracks[dir]))cfg.active_tracks[dir]=list[0];}
 const links=cfg.mainline_connections=cfg.mainline_connections||{enabled:true,start_track:'T0',end_track:'T0',branch_tracks:[],transition_m:160};
 for(const k of ['start_track','end_track'])if(!used.has(links[k]))links[k]='T0';
 links.branch_tracks=(links.branch_tracks||[]).filter((id,i,a)=>used.has(id)&&a.indexOf(id)===i);
 if(links.track_links){for(const id of Object.keys(links.track_links))if(!used.has(id))delete links.track_links[id];for(const id of used)links.track_links[id]??={start:'auto',end:'auto'};}
 if(Object.values(cfg.active_tracks).includes('random'))links.enabled=true;
 delete cfg.resolved_tracks;
 return cfg;
}
function activeTrack(cfg,dir='forward',stopEnabled=null){
 if(!cfg?.stopping_tracks)return {id:'T0',offset_m:0,level_m:0,...cfg?.main_track};
 const rows=allTracks(cfg),resolved=cfg.resolved_tracks?.[dir],selected=cfg.active_tracks?.[dir];
 let id=resolved||(selected==='random'?cfg.stopping_tracks[dir]?.[0]:selected)||cfg.stopping_tracks[dir]?.[0]||'T0';
 if(!resolved&&stopEnabled!=null){const usage=stopEnabled?'platform':'pass',allowed=rows.filter(t=>cfg.stopping_tracks[dir]?.includes(t.id)&&['both',usage].includes(t.usage??'both'));if(!allowed.some(t=>t.id===id)&&allowed.length)id=allowed[0].id;}
 return rows.find(t=>t.id===id)||rows[0];
}

function sideForTrack(cfg,id,dir='forward'){
 const t=allTracks(cfg).find(t=>t.id===id);if(!t)return null;
 let left=false,right=false;
 for(const p of cfg.platforms||[]){if(Math.abs((+p.level_m||0)-t.level_m)>.6)continue;
  const l=p.offset_m-p.width_m/2-t.offset_m,r=p.offset_m+p.width_m/2-t.offset_m;
  if(r<=-2.1+1e-6&&r>=-4.5)left=true;if(l>=2.1-1e-6&&l<=4.5)right=true;
 }
 if(dir==='backward')[left,right]=[right,left];
 return left&&right?'both':left?'left':right?'right':null;
}
function syncSides(st){const cfg=st.station_scene;if(!cfg?.stopping_tracks||cfg.link_sides===false)return;for(const dir of ['forward','backward']){if(cfg.active_tracks?.[dir]==='random'){st['platform_side_'+dir]='random';continue;}const side=sideForTrack(cfg,activeTrack(cfg,dir).id,dir);if(side)st['platform_side_'+dir]=side;}}
function fromLegacy(st,dir,value){
 const cfg=st.station_scene;if(!cfg?.stopping_tracks)return;
 if(value==='random'){ensure(cfg);cfg.active_tracks[dir]='random';cfg.link_sides=true;return;}
 ensure(cfg);const match=cfg.stopping_tracks[dir].map(id=>allTracks(cfg).find(t=>t.id===id)).find(t=>sideForTrack(cfg,t.id,dir)===value)||allTracks(cfg).find(t=>sideForTrack(cfg,t.id,dir)===value);
 if(match){if(!cfg.stopping_tracks[dir].includes(match.id))cfg.stopping_tracks[dir].push(match.id);cfg.active_tracks[dir]=match.id;cfg.link_sides=true;return;}
 // Keep the legacy choice: pause side synchronization and preserve the rail selections.
 cfg.link_sides=false;
}
function issues(cfg){
 const errors=[],rails=allTracks(cfg);
 for(const t of rails)if(!['both','platform','pass'].includes(t.usage??'both'))errors.push('軌道用途必須為預設、月台軌道或過站軌道');
 for(let i=0;i<rails.length;i++)for(let j=i+1;j<rails.length;j++)if(Math.abs(rails[i].offset_m-rails[j].offset_m)<1.5&&Math.abs(rails[i].level_m-rails[j].level_m)<1.5)errors.push('軌道 '+rails[i].id+' 與 '+rails[j].id+' 重疊');
 for(const p of cfg.platforms||[])for(const t of rails)if(Math.abs(p.offset_m-t.offset_m)-p.width_m/2<2.1-1e-6&&Math.abs((p.level_m||0)-t.level_m)<3)errors.push('月台 '+p.id+' 與 '+t.id+' 重疊');
 return errors;
}
function connectionSettings(cfg){return {enabled:Object.values(cfg?.active_tracks||{}).includes('random'),start_track:'T0',end_track:'T0',branch_tracks:[],transition_m:160,...cfg?.mainline_connections};}
function disconnectedAt(st,id,s,dir='forward',frame=connectionFrame(st,dir)){if(s>=frame.start&&s<=frame.end)return false;const start=(s<frame.start)===(dir!=='backward');return frame.connections.track_links?.[id]?.[start?'start':'end']==='none';}
function connectedTrackIds(cfg){const c=connectionSettings(cfg);return [...new Set([c.start_track,c.end_track,...c.branch_tracks,...Object.values(cfg.stopping_tracks||{}).flat(),...(c.track_links?allTracks(cfg).map(t=>t.id):[])])].filter(id=>c.track_links?.[id]?.start!=='none'||c.track_links?.[id]?.end!=='none');}
// A vertical pair needs separate approach lanes when the mainline has room.
// Resolve in canonical order so forward/backward views use the same L identity.
function endpointLinks(rails,rows,requested={},sign=1){
 const result={},ordered=[...rails].sort((a,b)=>a.offset_m-b.offset_m||a.level_m-b.level_m||a.id.localeCompare(b.id));
 for(const t of ordered)if(requested[t.id]&&requested[t.id]!=='auto')result[t.id]=requested[t.id];
 for(const t of ordered){if(result[t.id])continue;
  const used=new Set(ordered.filter(u=>u.id!==t.id&&Math.abs(u.offset_m-t.offset_m)<4.2&&Math.abs(u.level_m-t.level_m)>=3).map(u=>result[u.id]));
  const available=rows.filter(r=>!used.has(r.id)),candidates=available.length?available:rows;
  result[t.id]=candidates.reduce((a,b)=>Math.abs(b.offset-t.offset_m*sign)<Math.abs(a.offset-t.offset_m*sign)?b:a,candidates[0]).id;
 }
 return result;
}
function nearestLinks(cfg,model,center,platform=160){const f=connectionFrame({center,platform,station_scene:cfg}),links=Object.fromEntries(f.rails.map(t=>[t.id,{}]));for(const [key,s] of [['start',f.start-f.before],['end',f.end+f.after]]){const rows=model.railsAt(s).filter(r=>+r.id.slice(1)<=model.at(s).count),requested=Object.fromEntries(f.rails.map(t=>[t.id,cfg.mainline_connections?.track_links?.[t.id]?.[key]==='none'?'none':'auto'])),targets=endpointLinks(f.rails,rows,requested);for(const t of f.rails){links[t.id][key]=targets[t.id];const side=cfg.mainline_connections?.track_links?.[t.id]?.[key+'_side'];if(side)links[t.id][key+'_side']=side;}}return links;}
function setFrameLinks(st,frame,model,dir='forward'){
 if(!frame.connections.track_links&&!frame.stackedIds.size)return;
 frame.linkTargets={before:{},after:{}};
 for(const [side,s] of [['before',frame.start-frame.before],['after',frame.end+frame.after]]){
  const key=(side==='before')===(dir!=='backward')?'start':'end';
  const rows=model.railsAt(s).filter(r=>+r.id.slice(1)<=model.at(s).count),sign=dir==='backward'?-1:1,requested=Object.fromEntries(frame.rails.map(t=>[t.id,frame.connections.track_links?.[t.id]?.[key]||'auto'])),targets=endpointLinks(frame.rails,rows,requested,sign);
  for(const t of frame.rails){const id=targets[t.id];frame.linkTargets[side][t.id]=id==='none'?null:{id,offset:model.railOffset(id,s),level:0};}
 }
 setRampTargets(frame,dir,model.at(st.center).spacing_m);
}
function setRampTargets(frame,dir='forward',spacing=4.5){
 const sign=dir==='backward'?-1:1;spacing=Math.max(4.5,spacing);frame.rampTargets={before:{},after:{}};frame.orderedIds={before:new Set(),after:new Set()};
 for(const side of ['before','after']){
  const groups=new Map();
  for(const t of frame.rails){const endKey=(side==='before')===(dir!=='backward')?'start':'end';if(!frame.stackedIds.has(t.id)||frame.connections.track_links?.[t.id]?.[endKey]==='none')continue;const target=frame.linkTargets?.[side]?.[t.id]||(side==='before'?frame.mainBefore:frame.mainAfter)||{offset:0,level:0},key=target.id||target.offset+':'+target.level;if(!groups.has(key))groups.set(key,[]);groups.get(key).push({rail:t,target});}
  for(const group of groups.values()){
   group.sort((a,b)=>a.rail.level_m-b.rail.level_m||a.rail.id.localeCompare(b.rail.id));
   const away=Math.sign(group[0].target.offset*sign)||Math.sign(group[0].rail.offset_m)||1;
   const endKey=(side==='before')===(dir!=='backward')?'start':'end';
   const ordered=(frame.connections[endKey+'_order']||'legacy')!=='legacy'||group.some(({rail})=>['left','right'].includes(frame.connections.track_links?.[rail.id]?.[endKey+'_side']));
   if(ordered){
    group.sort((a,b)=>a.rail.offset_m-b.rail.offset_m||a.rail.level_m-b.rail.level_m||a.rail.id.localeCompare(b.rail.id));
    const preference=({rail,target})=>{const value=frame.connections.track_links?.[rail.id]?.[endKey+'_side'];return value&&value!=='auto'?value:rail.offset_m<target.offset*sign?'left':'right';};
    const ranks={left:group.filter(row=>preference(row)==='left').length,right:0};
    for(const row of group){const key=preference(row),rank=key==='left'?ranks.left--:++ranks.right;frame.rampTargets[side][row.rail.id]={offset:row.target.offset+sign*(key==='left'?-1:1)*rank*spacing,level:row.target.level};frame.orderedIds[side].add(row.rail.id);}continue;
   }
   const ranks={left:0,right:0};
   group.forEach(({rail,target},i)=>{const preference=frame.connections.track_links?.[rail.id]?.[endKey+'_side']||'auto';const offset=preference==='auto'?target.offset+sign*away*i*spacing:target.offset+sign*(preference==='left'?-1:1)*(++ranks[preference])*spacing;frame.rampTargets[side][rail.id]={offset,level:target.level};});
  }
 }
}
function connectionFrame(st,dir='forward'){
 const surfaces=stationSurfaces(st,dir),base=Number(st.platform)||160,connections=connectionSettings(st.station_scene),rails=allTracks(st.station_scene);
 const configured=connections.start_order&&connections.start_order!=='legacy'||connections.end_order&&connections.end_order!=='legacy'||Object.values(connections.track_links||{}).some(r=>['left','right'].includes(r.start_side)||['left','right'].includes(r.end_side));
 const stackedIds=new Set(rails.filter(t=>configured||['left','right'].includes(connections.track_links?.[t.id]?.start_side)||['left','right'].includes(connections.track_links?.[t.id]?.end_side)||rails.some(u=>u.id!==t.id&&(configured||Math.abs(u.offset_m-t.offset_m)<4.2)&&Math.abs(u.level_m-t.level_m)>=3)).map(t=>t.id));
 const legacyStackedIds=new Set(rails.filter(t=>rails.some(u=>u.id!==t.id&&Math.abs(u.offset_m-t.offset_m)<4.2&&Math.abs(u.level_m-t.level_m)>=3)).map(t=>t.id));
 const frame={legacyStackedIds,start:Math.min(st.center-base/2,...surfaces.map(d=>d.start)),end:Math.max(st.center+base/2,...surfaces.map(d=>d.end)),before:connections[dir==='backward'?'end_transition_m':'start_transition_m']??connections.transition_m,after:connections[dir==='backward'?'start_transition_m':'end_transition_m']??connections.transition_m,connections,rails,railMap:new Map(rails.map(t=>[t.id,t])),stackedIds};setRampTargets(frame,dir);return frame;
}
const ease=x=>{x=clamp(x,0,1);return x*x*x*(x*(x*6-15)+10);};
function railPosition(st,id,s,dir='forward',frame=connectionFrame(st,dir)){
 const c=frame.connections,rails=frame.rails,rail=frame.railMap.get(id)||rails[0],sign=dir==='backward'?-1:1;
 let x=+rail.offset_m||0,z=+rail.level_m||0;
 if(disconnectedAt(st,id,s,dir,frame))return {offset:x*sign,level:z};
 if(c.enabled&&(s<frame.start||s>frame.end)){
  const before=s<frame.start,canonicalStart=before===(dir!=='backward'),root=frame.railMap.get(c[canonicalStart?'start_track':'end_track'])||rails[0];
  const distance=before?frame.start-s:s-frame.end,length=before?frame.before:frame.after;
  const t=distance/Math.max(.001,length),a=ease(t*2),b=ease(t*2-1);
  const main=before?frame.mainBefore:frame.mainAfter;
  const target=frame.linkTargets?.[before?'before':'after']?.[id];
  const endKey=canonicalStart?'start':'end',order=c[endKey+'_order']||'legacy',side=before?'before':'after',preference=c.track_links?.[id]?.[endKey+'_side']||'auto';
  if(frame.stackedIds.has(id)&&(order!=='legacy'||preference!=='auto'||frame.orderedIds?.[side]?.has(id))){
   const end=target||main||{offset:0,level:0},lane=frame.rampTargets[side][id],heightFirst=order!=='lateral_first';
   // t goes OUT from the platform. UI order describes INBOUND travel from the mainline.
   // First retain the deck's own lateral position, then use a user-directed approach lane.
   if(heightFirst){
    const out=ease(t/.225),back=ease((t-.225)/.225),vertical=ease((t-.45)/.35);
    return {offset:(x*sign*(1-out)+lane.offset*out)*(1-back)+end.offset*back,level:z*(1-vertical)+end.level*vertical};
   }
   const vertical=ease(t/.35),out=ease((t-.35)/.225),back=ease((t-.575)/.225);
   return {offset:(x*sign*(1-out)+lane.offset*out)*(1-back)+end.offset*back,level:z*(1-vertical)+end.level*vertical};
  }
  if(frame.legacyStackedIds.has(id)){
   // From the deck outward: spread laterally at the original floor height,
   // then change height in separate lanes, then allow a flat turnout/merge.
   // Inbound is exactly the reverse. No diagonal descends through its neighbour.
   const side=before?'before':'after',end=target||main||{offset:0,level:0},lane=frame.rampTargets[side][id],lateral=ease(t/.3),vertical=ease((t-.3)/.35),merge=ease((t-.65)/.35);
   return {offset:(x*sign*(1-lateral)+lane.offset*lateral)*(1-merge)+end.offset*merge,level:z*(1-vertical)+end.level*vertical};
  }
  if(target){const mix=ease(t/.65);return {offset:x*sign*(1-mix)+target.offset*mix,level:z*(1-mix)+target.level*mix};}
  x=(x*(1-a)+root.offset_m*a)*(1-b)+(main?.offset||0)*sign*b;
  z=(z*(1-a)+root.level_m*a)*(1-b)+(main?.level||0)*b;
 }
 return {offset:x*sign,level:z};
}
function drivingRailPosition(st,id,s,dir='forward',frame=connectionFrame(st,dir)){const p=railPosition(st,id,s,dir,frame);if(s>=frame.start&&s<=frame.end)return p;const before=s<frame.start,side=before?'before':'after',target=frame.linkTargets?.[side]?.[id],main=before?frame.mainBefore:frame.mainAfter;if(!target||!main||Math.abs(target.offset-main.offset)<.01)return p;const t=before?(frame.start-s)/Math.max(.001,frame.before):(s-frame.end)/Math.max(.001,frame.after);const key=(side==='before')===(dir!=='backward')?'start':'end',staged=frame.orderedIds?.[side]?.has(id)||(frame.connections[key+'_order']||'legacy')!=='legacy'||['left','right'].includes(frame.connections.track_links?.[id]?.[key+'_side']),merge=staged?.8:.65;if(t<=merge)return p;const mix=ease((t-merge)/(1-merge));return {offset:target.offset*(1-mix)+main.offset*mix,level:target.level*(1-mix)+main.level*mix};}
const api={preset,centerPlatforms,stationSurfaces,extraTracks,copy,allTracks,ensure,activeTrack,sideForTrack,syncSides,fromLegacy,issues,connectionSettings,connectedTrackIds,disconnectedAt,connectionFrame,railPosition,drivingRailPosition,nearestLinks,setFrameLinks};if(typeof module!=='undefined')module.exports=api;root.RailStationLayout=api;
})(typeof window==='undefined'?globalThis:window);
