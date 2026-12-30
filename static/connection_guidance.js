/* Game estimates, based on vehicle length and quintic lateral/vertical geometry. */
(function(root){
'use strict';
function recommend(train,dx=0,dz=0,speed=null){train=train||{};const vmax=Number(train.operating_max_kmh||train.vmax)||80,vk=Math.min(vmax,Math.max(5,Number(speed??vmax))),v=vk/3.6,a=Math.max(.2,Number(train.curve?.comfort_lateral_mps2)||.65);dx=Math.abs(dx);dz=Math.abs(dz);const length=Math.max(30,(Number(train.length)||140)+20,v*Math.sqrt(10/Math.sqrt(3)*dx/a),v*Math.cbrt(60*dx/.35),1.875*dz/(vmax>200?.025:.035),v*Math.sqrt(10/Math.sqrt(3)*dz/.35));return {length_m:Math.ceil(length/10)*10,speed_kmh:vk,train_length_m:Number(train.length)||140,lateral_m:dx,vertical_m:dz};}
function context(route,trains,activeId,s=0){const cfg=route.connection_guidance||{},id=cfg.train_id||activeId||Object.keys(trains||{})[0],train=trains?.[id]||Object.values(trains||{})[0]||{},max=Number(train.operating_max_kmh||train.vmax)||80;let limit=Number(route.global_limit)||max,total=0;for(const seg of route.segments||[]){total+=Number(seg.length);if(s<=total){if(seg.limit!=null&&seg.limit!=='')limit=Math.min(limit,Number(seg.limit));break;}}return {id,train,speed:Math.min(max,Number(cfg.speed_kmh)||limit),name:train.model||train.name||id};}
function station(st,route,trains,activeId){
 const L=root.RailStationLayout,N=root.RailTrackNetwork,c=context(route,trains,activeId,st.center),cfg=st.station_scene;
 if(!cfg||!L||!N)return {...recommend(c.train,0,0,c.speed),...c};
 const model=N.create(route,'forward',false),frame=L.connectionFrame({...st,platform:Number(st.platform)||c.train.length+40}),links=L.connectionSettings(cfg);
 if(frame.stackedIds.size)L.setFrameLinks(st,frame,model);
 let length=recommend(c.train,0,0,c.speed).length_m,dx=0,dz=0;
 for(const rail of L.allTracks(cfg))for(const [end,s] of [['start',frame.start-frame.before],['end',frame.end+frame.after]]){
  if(links.track_links?.[rail.id]?.[end]==='none')continue;
  const side=end==='start'?'before':'after',choices=model.railsAt(s);let id=frame.linkTargets?.[side]?.[rail.id]?.id||links.track_links?.[rail.id]?.[end];
  if(!id||id==='auto')id=choices.reduce((a,b)=>Math.abs(b.offset-rail.offset_m)<Math.abs(a.offset-rail.offset_m)?b:a,choices[0]).id;
  const target=model.railOffset(id,s),shift=target-rail.offset_m,vertical=-rail.level_m;
  let rec=recommend(c.train,shift,vertical,c.speed).length_m;dx=Math.max(dx,Math.abs(shift));dz=Math.max(dz,Math.abs(vertical));
  if(frame.stackedIds.has(rail.id)){
   const lane=frame.rampTargets[side][rail.id],lateral=lane.offset-rail.offset_m,merge=target-lane.offset;
   const part=(x,z,fraction)=>Math.abs(x)+Math.abs(z)>.01?recommend(c.train,x,z,c.speed).length_m/fraction:0;
   rec=Math.max(recommend(c.train,0,0,c.speed).length_m,part(lateral,0,(frame.orderedIds?.[side]?.has(rail.id)||links[end+'_order']&&links[end+'_order']!=='legacy'||['left','right'].includes(links.track_links?.[rail.id]?.[end+'_side']))?.225:.3),part(0,vertical,.35),part(merge,0,(frame.orderedIds?.[side]?.has(rail.id)||links[end+'_order']&&links[end+'_order']!=='legacy'||['left','right'].includes(links.track_links?.[rail.id]?.[end+'_side']))?.225:.35));
  }else if(links.track_links)rec/=.65;else rec*=2;
  if(links.track_links||frame.stackedIds.has(rail.id))for(const key of ['forward_track','backward_track']){
   if(cfg.stopping_tracks&&!cfg.stopping_tracks[key.startsWith('forward')?'forward':'backward']?.includes(rail.id))continue;
   const primary=model.railOffset(model.at(s)[key],s);if(Math.abs(primary-target)>.01)rec=Math.max(rec,recommend(c.train,primary-target,0,c.speed).length_m/(frame.orderedIds?.[side]?.has(rail.id)?.2:.35));
  }
  length=Math.max(length,rec);
 }
 return {...recommend(c.train,dx,dz,c.speed),...c,length_m:Math.ceil(length/10)*10};
}
function crossover(row,route,trains,activeId){const c=context(route,trains,activeId,row.s),model=root.RailTrackNetwork.create(route,'forward',false),a=model.railOffset(row.from_track,row.s),b=model.railOffset(row.to_track,row.s+Number(row.length_m||60));return {...recommend(c.train,b-a,0,c.speed),...c};}
const api={recommend,context,station,crossover};if(typeof module!=='undefined')module.exports=api;root.RailConnectionGuidance=api;
})(typeof window==='undefined'?globalThis:window);
