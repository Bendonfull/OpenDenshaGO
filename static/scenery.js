/* OpenDenshaGO 0.3.2: route-height scenery, deterministic and offline. */
(function(root){
'use strict';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const smooth=x=>{x=clamp(x,0,1);return x*x*(3-2*x)};
const qualityPresets={high:{distance:1100,middle:6,distant:12},balanced:{distance:900,middle:12,distant:24},performance:{distance:650,middle:18,distant:36}};
const drawCaches=new WeakMap();
// Keep recent route cells through cache turnover in both renderers.
function trimCells(cells,max){
 if(cells.size<=max)return;
 const keys=cells.keys();
 for(let n=cells.size-Math.floor(max*.75);n>0;n--)cells.delete(keys.next().value);
}
const swatches=new Map(), meshBounds=new WeakMap();
function colorCode(color){
 let code=swatches.get(color);
 if(code===undefined){
  code=/^#[a-f0-9]{6}$/i.test(color)?parseInt(color.slice(1),16):0xffffff;
  if(swatches.size>=2048)swatches.clear();
  swatches.set(color,code);
 }
 return code;
}
// Only immutable station batches and installed landscape meshes enter here.
function bounds(rows){
 let box=meshBounds.get(rows);
 if(box)return box;
 let l=Infinity,r=-Infinity,b=l,t=r,low=l,high=r;
 for(const face of rows)for(const p of face.points){
  l=Math.min(l,p.x);r=Math.max(r,p.x);b=Math.min(b,p.y);t=Math.max(t,p.y);low=Math.min(low,p.z);high=Math.max(high,p.z);
 }
 box={x:(l+r)/2,y:(b+t)/2,z:(low+high)/2,radius:.5*Math.hypot(r-l,t-b,high-low)};
 meshBounds.set(rows,box);
 return box;
}
const defaultSafetyBands=[[0,.24,'#f4d35b']];
function sides(st){return st?.platform_side==='both'?[-1,1]:st?.platform_side==='left'?[-1]:[1];}
function create(points,stations=[],options={}){
 if(!points.length)return {sample:()=>null,ranges:[],portals:[],shade:()=>0};
 const first=points[0].s,last=points.at(-1).s;
 function sample(s){s=clamp(s,first,last);let l=0,r=points.length-1;while(l+1<r){const m=(l+r)>>1;if(points[m].s<=s)l=m;else r=m}const a=points[l],b=points[r],span=b.s-a.s||1,t=(s-a.s)/span;const q={...(s>=b.s?b:a),s};for(const k of ['x','y','z','ground'])q[k]=a[k]+(b[k]-a[k])*t;q.h=a.h+Math.atan2(Math.sin(b.h-a.h),Math.cos(b.h-a.h))*t;
  // Server profiles carry the signed radius. Recover the arc between samples
  // instead of moving the cab along a polygon while its heading follows a curve.
  if(Number.isFinite(a.radius)&&a.radius!==0){const d=s-a.s,dh=d/a.radius,mid=a.h+dh/2,chord=2*a.radius*Math.sin(dh/2),end=2*a.radius*Math.sin(span/(2*a.radius));if(Math.hypot(a.x+end*Math.sin(a.h+span/(2*a.radius))-b.x,a.y+end*Math.cos(a.h+span/(2*a.radius))-b.y)<.01){q.x=a.x+chord*Math.sin(mid);q.y=a.y+chord*Math.cos(mid);q.h=a.h+dh;}}
  q.tunnel=q.mode==='underground'||q.ground-q.z>2;return q;}
 const ranges=[];let start=points[0].tunnel||points[0].mode==='underground'||points[0].ground-points[0].z>2?first:null;
 // Exact boundaries are supplied in the route profile. Interpolate terrain crossings.
 for(let i=1;i<points.length;i++){
  const a=points[i-1],b=points[i],ta=a.mode==='underground'||a.ground-a.z>2,tb=b.mode==='underground'||b.ground-b.z>2;
  if(ta===tb)continue;
  let boundary=b.s;
  if(a.mode!=='underground'&&b.mode!=='underground'){
   const da=a.ground-a.z-2,db=b.ground-b.z-2;
   boundary=a.s+(b.s-a.s)*clamp(-da/(db-da||1),0,1);
  }
  if(tb)start=boundary;else {if(start!==null)ranges.push({start,end:boundary});start=null;}
 }
 if(start!==null)ranges.push({start,end:last});
 let memberIndex=0;
 for(const range of ranges){
  while(memberIndex<points.length&&points[memberIndex].s<range.start)memberIndex++;
  const members=[];while(memberIndex<points.length&&points[memberIndex].s<=range.end)members.push(points[memberIndex++]);
  const before=sample(Math.max(first,range.start-20)),after=sample(Math.min(last,range.start+20));
  const endInside=sample(Math.max(first,range.end-20)),endOutside=sample(Math.min(last,range.end+20));
  const engineered=members.some(p=>['underground','transition','smooth'].includes(p.mode))||before.z-after.z>Math.abs(after.ground-before.ground)+.5||endOutside.z-endInside.z>Math.abs(endOutside.ground-endInside.ground)+.5;
  range.kind=engineered?'square':'round';
 }
 function tunnelAt(s){let lo=0,hi=ranges.length;while(lo<hi){const m=(lo+hi)>>1;if(ranges[m].end<=s)lo=m+1;else hi=m}const r=ranges[lo];return r&&s>=r.start&&s<r.end?r:null;}
 const direction=options.direction||'forward';
 const layouts=root.RailStationLayout;
 const network=options.route&&root.RailTrackNetwork?root.RailTrackNetwork.create(options.route,direction,options.strict!==false):null;
 const otherDirection=direction==='forward'?'backward':'forward',otherNetwork=network?.enabled?root.RailTrackNetwork.create(options.route,otherDirection,options.strict!==false):null;
 const platforms=stations.filter(st=>Number.isFinite(st.platform)&&st.platform>0).map(st=>{
  const auto=network?.enabled&&network.at(st.center).auto_station_crossovers;
  if(auto&&layouts){let cfg=st.station_scene;if(!cfg){const side=direction==='backward'?(st.platform_side==='left'?'right':'left'):st.platform_side;cfg=layouts.ensure(layouts.preset(st.platform_side==='both'?'both_sides':'side',side));cfg.mainline_connections.track_links=layouts.nearestLinks(cfg,root.RailTrackNetwork.create(options.route,'forward',false),direction==='backward'?network.length-st.center:st.center,st.platform);}else if(cfg.mainline_connections?.enabled!==false){cfg={...cfg,mainline_connections:{...layouts.connectionSettings(cfg),enabled:true}};}st={...st,station_scene:cfg};}
  const surfaces=layouts?.stationSurfaces(st,direction)||[];
  const tracks=layouts?.extraTracks(st,direction)||[];
  const start=Math.min(st.center-st.platform/2,...surfaces.map(d=>d.start));
  const end=Math.max(st.center+st.platform/2,...surfaces.map(d=>d.end));
  const platform={...st,start,end,_sceneDirection:direction,_platformSurfaces:surfaces,_extraTracks:tracks};
  for(const deck of surfaces)deck.edges=platformEdges(platform,deck);
  return platform;
 }).sort((a,b)=>a.start-b.start);
 // Connection envelopes never overlap a neighbouring station's envelope.
 const connected=[];
 for(let index=0;index<platforms.length;index++){
  const st=platforms[index];if(!layouts?.connectionSettings(st.station_scene).enabled)continue;connected.push(st);
  const previous=platforms[index-1],next=platforms[index+1];
  const frame=layouts.connectionFrame(st,direction);
  frame.before=Math.max(0,Math.min(frame.before,st.start-first,previous?(st.start-previous.end)/2:Infinity));
  frame.after=Math.max(0,Math.min(frame.after,last-st.end,next?(next.start-st.end)/2:Infinity));
  if(network?.enabled)for(const w of network.windows){
   if(w.end<=st.start+1e-7)frame.before=Math.min(frame.before,Math.max(0,st.start-w.end));
   if(w.start>=st.end-1e-7)frame.after=Math.min(frame.after,Math.max(0,w.start-st.end));
  }
  st._connectionFrame=frame;st._trackStart=st.start-frame.before;st._trackEnd=st.end+frame.after;
  st._connectedIds=layouts.connectedTrackIds(st.station_scene);st._activeId=layouts.activeTrack(st.station_scene,direction,st.stop_enabled!==false).id;
  if(network?.enabled){
   frame.mainBefore={offset:network.drivingOffset(st._trackStart),level:0};frame.mainAfter={offset:network.drivingOffset(st._trackEnd),level:0};
   st._autoMains=network.at(st.center).auto_station_crossovers;
   st._mainTargets={};
   for(const [end,s] of [['before',st._trackStart],['after',st._trackEnd]]){
    const own=network.at(s),otherS=network.length-s,other=otherNetwork.at(otherS);
    st._mainTargets[end]=[{id:own[direction+'_track'],offset:network.drivingOffset(s),level:0}];
    if(st._autoMains&&other[otherDirection+'_track']!==own[direction+'_track'])st._mainTargets[end].push({id:other[otherDirection+'_track'],offset:-otherNetwork.drivingOffset(otherS),level:0});
   }
   layouts.setFrameLinks(st,frame,network,direction);
   st._accessLinks=[];
   if(frame.linkTargets)for(const [side,s] of [['before',st._trackStart],['after',st._trackEnd]]){
    const primaries=[{direction,id:network.at(s)[direction+'_track'],offset:network.drivingOffset(s)},{direction:otherDirection,id:otherNetwork.at(network.length-s)[otherDirection+'_track'],offset:-otherNetwork.drivingOffset(network.length-s)}];
    const used=new Set();for(const primary of primaries)for(const tid of st.station_scene.stopping_tracks?.[primary.direction]||['T0']){const target=frame.linkTargets[side][tid];if(!target||Math.abs(target.offset-primary.offset)<.01)continue;const key=target.id+':'+primary.id;if(used.has(key))continue;used.add(key);st._accessLinks.push({id:key,kind:'access',station:st,side,target,primary});}
   }
   // Only omit an L rail when a drawn T rail represents it at BOTH ends.
   // Directional/access targets alone are not through rails. Taking their union
   // hid the opposite main and rails used at only one end of the station.
   const represented=side=>new Set(frame.linkTargets?Object.entries(frame.linkTargets[side]).filter(([id,t])=>t&&st._connectedIds.includes(id)).map(([,t])=>t.id):[st._mainTargets[side][0].id]);
   const beforeIds=represented('before'),afterIds=represented('after'),mainIds=new Set([...beforeIds].filter(id=>afterIds.has(id)));
   const all=network.railsAt(st.center).filter(t=>!mainIds.has(t.id)),active=layouts.activeTrack(st.station_scene,direction,st.stop_enabled!==false),sign=direction==='backward'?-1:1;
   const rampOffsets=Object.values(frame.rampTargets||{}).flatMap(rows=>Object.values(rows).map(t=>t.offset*sign));
   const canonical=[...frame.rails.map(t=>t.offset_m),...rampOffsets,...st.station_scene.platforms.flatMap(p=>[p.offset_m-p.width_m/2,p.offset_m+p.width_m/2])];
   const left=Math.min(...canonical)-4.5,right=Math.max(...canonical)+4.5,spacing=network.at(st.center).spacing_m,leftCount=all.filter(t=>t.offset*sign<0).length;let li=0,ri=0;
   st._bypasses=all.map(t=>{const canonicalSide=t.offset*sign<0,offset=(canonicalSide?left-(leftCount-1-li++)*spacing:right+ri++*spacing)*sign;return {id:t.id,offset,level:0};});
   st._extraTracks.push(...st._bypasses.map(t=>({offset:t.offset-active.offset_m*sign,level:-active.level_m})));
  }
 }
 function trackStationAt(s){let lo=0,hi=connected.length;while(lo<hi){const mid=(lo+hi)>>1;if(connected[mid]._trackStart<=s)lo=mid+1;else hi=mid;}const st=connected[lo-1];return st&&s<=st._trackEnd?st:null;}
 function stationCrossover(st,side){
  const target=st._connectionFrame.linkTargets?.[side]?.[st._activeId],primary=st._mainTargets?.[side]?.[0];
  if(!target||!primary||target.id===primary.id)return null;
  const pair=[target.id,primary.id].sort((a,b)=>+a.slice(1)-+b.slice(1));
  const key=((side==='before')===(direction!=='backward')?'start':'end')+':'+pair.join(':');
  const row=st._autoByKey?.get(key),from=side==='before'?primary.id:target.id,to=side==='before'?target.id:primary.id;
  if(row?.from_track===from&&row.to_track===to)return {row,opposite:false,primary};
  if(row?.double&&row.from_track===to&&row.to_track===from)return {row,opposite:true,primary};
  return null;
 }
 function stationDrivingPosition(st,s){
  const f=st._connectionFrame;
  if(!f.linkTargets||s>=f.start&&s<=f.end)return layouts.drivingRailPosition(st,st._activeId,s,direction,f);
  const side=s<f.start?'before':'after',transfer=stationCrossover(st,side);
  if(transfer){
   const {row,opposite,primary}=transfer;
   if(s>=row.start&&s<=row.end)return crossoverPosition(row,s,opposite);
   if(side==='before'?s<row.start:s>row.end)return {offset:network.railOffset(primary.id,s),level:0};
  }
  return layouts.railPosition(st,st._activeId,s,direction,f);
 }
 let dispatchPath=[];
 function routeOffset(path,s){
  if(!path?.length||!network?.enabled)return null;
  for(const leg of path){
   if(s<leg.start||s>leg.end)continue;
   const entering=s<=leg.enter,leaving=s>=leg.leave;
   if(!entering&&!leaving)return physicalRailPosition(leg.via,s);
   const id=entering?leg.first:leg.last;
   const branch=crossoversAt(s).find(c=>c.id===id);
   const from=entering?leg.main:leg.via,to=entering?leg.via:leg.main;
   if(branch)return crossoverPosition(branch,s,branch.from_track!==from);
   const start=entering?leg.start:leg.leave,end=entering?leg.enter:leg.end;
   return crossoverPosition({start,end,from_track:from,to_track:to},s);
  }
  return null;
 }
 function drivingPosition(s){
  return routeOffset(dispatchPath,s)||normalPosition(s);
 }
 function normalPosition(s){
  const planned=plannedDrivingPosition(s);
  if(planned)return planned;
  const st=trackStationAt(s)||automaticStationAt(s);
  return st?stationDrivingPosition(st,s):mainPosition(s);
 }
 function shifted(s){const q=sample(s);if(!q)return q;const p=drivingPosition(s);return {...q,x:q.x+Math.cos(q.h)*p.offset,y:q.y-Math.sin(q.h)*p.offset,z:q.z+p.level};}
 // Differentiate the continuous tangent and lateral path, not the chords of the
 // 10 m profile mesh. Chord headings are constant per cell and made the cab snap.
 function drivingSample(s){const q=shifted(s);if(!network?.enabled&&!trackStationAt(s))return q;const a=Math.max(first,s-.05),b=Math.min(last,s+.05),span=b-a||1,ha=sample(a).h,hb=sample(b).h,k=Math.atan2(Math.sin(hb-ha),Math.cos(hb-ha))/span,d=drivingPosition(s).offset,dd=(drivingPosition(b).offset-drivingPosition(a).offset)/span;return {...q,path_h:q.h+Math.atan2(dd,1-k*d)};}
 function networkExtraPosition(item,s){
  if(item.kind==='line')return network.railPosition(item,s);
  if(item.kind==='otherDrive')return {offset:-otherNetwork.drivingOffset(network.length-s),level:0};
  const st=item.station,f=st._connectionFrame,before=s<f.start,sign=direction==='backward'?-1:1;
  if(item.kind==='access'){
   const t=before?(f.start-s)/Math.max(.001,f.before):(s-f.end)/Math.max(.001,f.after),mix=root.RailTrackNetwork.ease((t-.65)/.35);
   return {offset:item.target.offset*(1-mix)+item.primary.offset*mix,level:0};
  }
  if(item.kind==='alternate'){
   const canonicalStart=before===(direction!=='backward'),junction=f.railMap.get(f.connections[canonicalStart?'start_track':'end_track'])||f.rails[0],t=before?(f.start-s)/Math.max(.001,f.before):(s-f.end)/Math.max(.001,f.after);
   const a=root.RailTrackNetwork.ease(t*2-1);
   return {offset:junction.offset_m*sign*(1-a)+item.target.offset*a,level:junction.level_m*(1-a)};
  }
  let t=0;if(s<f.start)t=(f.start-s)/Math.max(.001,f.before);else if(s>f.end)t=(s-f.end)/Math.max(.001,f.after);
  // Keep through rails outside the ramp lanes until both floors are level.
  // Their final convergence then shares the flat turnout's interpolation.
  const v=root.RailTrackNetwork.ease(f.stackedIds.size?(t-.65)/.35:t),outside=network.railOffset(item.id,s);
  return {offset:item.offset*(1-v)+outside*v,level:0};
 }
 function networkExtras(s){
  if(!network?.enabled)return [];
  const st=trackStationAt(s);if(!st){const result=network.railsAt(s).map(t=>({...t,kind:'line'}));if(otherNetwork.transitionAt(network.length-s)&&!atSpan(otherMainTransfers,network.length-s))result.push({id:'@otherDirection',kind:'otherDrive'});return result;}
  const result=(st._bypasses||[]).map(t=>({...t,kind:'bypass',station:st})),f=st._connectionFrame;
  // Automatic L-to-L links are ordinary editable crossover paths below.
  return result;
 }
 // Resolve an L rail against the *drawn* station throat or bypass. Nominal
 // network offsets are insufficient while station rails spread around decks.
 function physicalRailPosition(id,s,raw=false){
  const st=trackStationAt(s);if(!st)return {offset:network.railOffset(id,s),level:0};
  const f=st._connectionFrame,side=s<f.start?'before':'after',bypass=st._bypasses?.find(t=>t.id===id);
  if(bypass)return networkExtraPosition({...bypass,kind:'bypass',station:st},s);
  const sign=direction==='backward'?-1:1,nominal=network.railOffset(id,s);
  let rails=f.linkTargets?f.rails.filter(t=>f.linkTargets[side][t.id]?.id===id):[];
  if(!f.linkTargets){const own=st._mainTargets?.[side]?.[0];if(own?.id!==id){const target=st._mainTargets?.[side]?.find(t=>t.id===id);if(target)return networkExtraPosition({kind:'alternate',station:st,target},s);}const canonicalStart=(side==='before')===(direction!=='backward');rails=[f.railMap.get(f.connections[canonicalStart?'start_track':'end_track'])||f.rails[0]];}
  if(!rails.length){
   if(raw)return {offset:nominal,level:0};
   // A main with no dedicated T rail continues along its automatic access
   // branch. Attach manual crossings to that branch, rather than an empty slot.
   const c=[...st._autoByKey.values()].filter(c=>c.side===side&&s>=c.start&&s<=c.end&&(c.from_track===id||c.to_track===id)).sort((a,b)=>a.key.localeCompare(b.key))[0];
   if(c){const opposite=side==='before'?c.from_track!==id:c.to_track!==id;if(!opposite||c.double)return crossoverPosition(c,s,opposite,true);}
   rails=f.rails.filter(t=>st._connectedIds.includes(t.id)&&!layouts.disconnectedAt(st,t.id,s,direction,f));if(!rails.length)return {offset:nominal,level:0};
  }
  const outer=side==='before'?st._trackStart:st._trackEnd,target=network.railOffset(id,outer),distance=t=>Math.hypot(t.offset_m*sign-target,t.level_m);
  const rail=rails.reduce((a,b)=>distance(b)<distance(a)?b:a);
  return layouts.railPosition(st,rail.id,s,direction,f);
 }
 const autoCrossovers=[],deletedAutoCrossovers=[];
 for(const st of connected){st._autoByKey=new Map();if(!network?.enabled||!st._autoMains)continue;const f=st._connectionFrame;
  for(const side of ['before','after']){
   const pairs=new Map(),outer=side==='before'?st._trackStart:st._trackEnd;
   const add=(a,b)=>{if(a===b)return;const ids=[a,b].sort((x,y)=>+x.slice(1)-+y.slice(1)),key=ids.join(':');if(!pairs.has(key))pairs.set(key,{ids,target:a,primary:b,directions:new Set()});pairs.get(key).directions.add(a+':'+b);};
   if(f.linkTargets)for(const link of st._accessLinks.filter(t=>t.side===side))add(link.target.id,link.primary.id);
   else if(st._autoMains)for(const t of st._mainTargets[side].slice(1))add(st._mainTargets[side][0].id,t.id);
   for(const {ids,target,primary,directions} of pairs.values()){
    const canonicalSide=(side==='before')===(direction!=='backward')?'start':'end',key=canonicalSide+':'+ids.join(':'),fraction=f.linkTargets ? (((f.connections[canonicalSide+'_order']||'legacy')!=='legacy'||Object.values(f.connections.track_links||{}).some(r=>['left','right'].includes(r[canonicalSide+'_side']))) ? .2 : .35) : .5;
    const inner=side==='before'?f.start-f.before*(1-fraction):f.end+f.after*(1-fraction),start=Math.min(outer,inner),end=Math.max(outer,inner);if(end-start<.001)continue;
    const originalStart=direction==='backward'?network.length-end:start;
    const defaults={s:originalStart,length_m:end-start,from_track:directions.size>1?ids[0]:canonicalSide==='start'?primary:target,to_track:directions.size>1?ids[1]:canonicalSide==='start'?target:primary,double:directions.size>1};
    const override=f.connections.crossover_overrides?.[key],row={...defaults,...override,id:'A:'+(direction==='backward'?network.length-st.center:st.center)+':'+key,auto:true,key,station:st,side,defaults,modified:!!override};
    row.start=direction==='backward'?network.length-row.s-row.length_m:row.s;row.end=row.start+row.length_m;
    if(direction==='backward')[row.from_track,row.to_track]=[row.to_track,row.from_track];
    (row.disabled?deletedAutoCrossovers:autoCrossovers).push(row);if(!row.disabled)st._autoByKey.set(key,row);
   }
  }
 }
 const autoEnvelopes=autoCrossovers.filter(c=>c.modified).map(c=>({start:Math.min(c.start,c.station._trackStart),end:Math.max(c.end,c.station._trackEnd),station:c.station})).sort((a,b)=>a.start-b.start);
 let autoMaxEnd=0;const autoEnds=autoEnvelopes.map(c=>autoMaxEnd=Math.max(autoMaxEnd,c.end));
 function automaticStationAt(s){let l=0,r=autoEnvelopes.length;while(l<r){const m=(l+r)>>1;if(autoEnvelopes[m].start<=s)l=m+1;else r=m;}for(let i=l-1;i>=0&&autoEnds[i]>=s;i--)if(autoEnvelopes[i].end>=s)return autoEnvelopes[i].station;return null;}
 const boundaryCrossovers=network?.boundaryCrossovers||[],deletedBoundaryCrossovers=network?.deletedBoundaryCrossovers||[];
 const crossovers=[...(network?.crossovers||[]),...autoCrossovers,...boundaryCrossovers.filter(c=>!c.invalid)].sort((a,b)=>a.start-b.start);
 let maxCrossEnd=0;const crossEnds=crossovers.map(c=>maxCrossEnd=Math.max(maxCrossEnd,c.end));
 function crossoversAt(s){let l=0,r=crossovers.length;while(l<r){const m=(l+r)>>1;if(crossovers[m].start<=s)l=m+1;else r=m;}const rows=[];for(let i=l-1;i>=0&&crossEnds[i]>=s;i--)if(crossovers[i].end>=s)rows.push(crossovers[i]);return rows;}
 function crossoverPosition(c,s,opposite=false,raw=false){const position=id=>{if(!c.boundary)return physicalRailPosition(id,s,c.auto||raw);const lo=direction==='backward'?network.length-c.region.end:c.region.start,hi=direction==='backward'?network.length-c.region.start:c.region.end,reference=clamp(s,lo+1e-4,hi-1e-4),rail=network.railsAt(reference).find(t=>t.id===id);return rail?network.railPosition(rail,s):{offset:network.railOffset(id,s),level:0};};const a=position(opposite?c.to_track:c.from_track),b=position(opposite?c.from_track:c.to_track),t=root.RailTrackNetwork.ease((s-c.start)/(c.end-c.start));return {offset:a.offset*(1-t)+b.offset*t,level:a.level*(1-t)+b.level*t};}
 // A crossover is a directed edge between the physical tracks at its two ends.
 // The same geometry is sampled by the cab and the renderer, including inside a station throat.
 const manualCrossovers=network?.crossovers||[];
 const routableCrossovers=[...manualCrossovers,...boundaryCrossovers.filter(row=>!row.invalid)]
  .sort((a,b)=>a.start-b.start);
 const traversals=row=>row.double?[false,true]:[false];
 const samePosition=(a,b)=>Math.hypot(a.offset-b.offset,a.level-b.level)<1e-5;
 const directionalId=s=>network.at(s)[direction+'_track'];
 const main='@main';
 function findMainTransfers(model,reverse=false){
  if(!model?.enabled)return [];
  const bounds=connected.map(st=>reverse?
   {start:model.length-st._trackEnd,end:model.length-st._trackStart}:
   {start:st._trackStart,end:st._trackEnd});
  const transfers=[],track=model.direction+'_track';
  for(let i=0;i<model.windows.length;i++){
   const w=model.windows[i],from=w.a[track],to=w.b[track];
   // A 2↔3 boundary renumbers continuing tracks. Leave those physical continuations intact.
   if(from===to||w.a.count!==w.b.count)continue;
   let left=model.windows[i-1]?.end??0,right=model.windows[i+1]?.start??model.length;
   for(const st of bounds){
    if(st.end<=w.boundary)left=Math.max(left,st.end);
    else if(st.start>=w.boundary)right=Math.min(right,st.start);
    else {left=right=w.boundary;break;}
   }
   let best=null;
   for(const row of model.crossovers){
    if(row.start<left-1e-7||row.end>right+1e-7)continue;
    const opposite=row.from_track===to&&row.to_track===from;
    if(!(row.from_track===from&&row.to_track===to)&&!(row.double&&opposite))continue;
    const distance=Math.abs((row.start+row.end)/2-w.boundary);
    if(!best||distance<best.distance)best={row,opposite,distance};
   }
   if(!best)continue;
   const start=Math.min(w.start,best.row.start),end=Math.max(w.end,best.row.end);
   if(transfers.at(-1)?.end>start)continue;
   transfers.push({...best,start,end,from,to});
  }
  return transfers;
 }
 const mainTransfers=findMainTransfers(network),otherMainTransfers=findMainTransfers(otherNetwork,true);
 function atSpan(rows,s){
  let lo=0,hi=rows.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(rows[mid].start<=s)lo=mid+1;else hi=mid;}
  const span=rows[lo-1];
  return span&&s<=span.end?span:null;
 }
 const mainTransferAt=s=>atSpan(mainTransfers,s);
 function mainId(s){
  const transfer=mainTransferAt(s);
  if(!transfer)return directionalId(s);
  // During the diagonal the cab is not on either parallel rail.
  return s<=transfer.row.start?transfer.from:s>=transfer.row.end?transfer.to:null;
 }
 function mainPosition(s){
  if(!network?.enabled)return {offset:0,level:0};
  const transfer=mainTransferAt(s);
  if(transfer){
   if(s>=transfer.row.start&&s<=transfer.row.end)return crossoverPosition(transfer.row,s,transfer.opposite);
   return physicalRailPosition(s<transfer.row.start?transfer.from:transfer.to,s);
  }
  const st=trackStationAt(s);
  return st?physicalRailPosition(directionalId(s),s):{offset:network.drivingOffset(s),level:0};
 }
 function stationBoundary(st,side){
  const before=side==='before',outer=before?st._trackStart:st._trackEnd,s=before?st.start:st.end;
  const target=st._connectionFrame.linkTargets?.[side]?.[st._activeId]?.id,auto=stationCrossover(st,side);
  if(auto)return {s:before?Math.min(outer,auto.row.start):Math.max(outer,auto.row.end),id:main};
  if(!target)return {s:outer,id:main};
  const usesThroat=routableCrossovers.some(row=>before?
   row.end>outer&&row.end<=s+1e-7:row.start<outer&&row.start>=s-1e-7);
  return {s:usesThroat?s:outer,outer,id:target===mainId(outer)?main:target,target,st};
 }
 const drivingRoutes=[],drivingRouteIssues=[];
 if(network?.enabled){
  const anchors=connected.map(st=>({before:stationBoundary(st,'before'),after:stationBoundary(st,'after'),st}));
  const railId=(id,s)=>id===main?mainId(s):id;
  const holdingCost=(node,s)=>node.id===main?0:s-node.s;
  for(let i=0;i<=anchors.length;i++){
   const previous=anchors[i-1],next=anchors[i];
   const a=previous?.after??{s:first,id:main},b=next?.before??{s:last,id:main};
   if(b.s<=a.s||(a.id===main&&b.id===main))continue;
   function hold(id,s){
    for(const anchor of [a,b]){
     if(anchor.st&&(anchor===a?s<=anchor.outer:s>=anchor.outer)&&
        (id===anchor.id||railId(id,s)===anchor.target))return stationDrivingPosition(anchor.st,s);
    }
    return id===main?mainPosition(s):physicalRailPosition(id,s);
   }
   const nodes=[{s:a.s,id:a.id,cost:0,previous:null}];
   for(const row of routableCrossovers){
    if(row.start<a.s-1e-7||row.end>b.s+1e-7)continue;
    const added=[];
    for(const opposite of traversals(row)){
     const from=opposite?row.to_track:row.from_track,to=opposite?row.from_track:row.to_track;
     const entry=crossoverPosition(row,row.start,opposite),exit=crossoverPosition(row,row.end,opposite);
     let previous=null,cost=Infinity;
     for(const node of nodes){
      if(node.s>row.start+1e-7||railId(node.id,row.start)!==from||!samePosition(hold(node.id,row.start),entry))continue;
      const candidate=node.cost+holdingCost(node,row.start);
      if(candidate<cost){cost=candidate;previous=node;}
     }
     if(!previous)continue;
     const id=to===mainId(row.end)&&samePosition(hold(main,row.end),exit)?main:to;
     if(!samePosition(hold(id,row.end),exit))continue;
     added.push({s:row.end,id,cost:cost+(row.end-row.start)*((previous.id===main||id===main) ? .5 : 1)+.001,previous,row,opposite});
    }
    nodes.push(...added);
   }
   const matches=node=>railId(node.id,b.s)===railId(b.id,b.s)&&samePosition(hold(node.id,b.s),hold(b.id,b.s));
   const candidates=nodes.filter(matches);
   // Before the first platform there is no prior selected station to constrain the starting rail.
   if(!candidates.length&&!previous&&next)candidates.push({s:a.s,id:b.id,cost:0,previous:null});
   if(!candidates.length&&previous&&next){
    drivingRouteIssues.push({s:b.s,from:previous.st.name,to:next.st.name});
   }
   const available=candidates.length?candidates:nodes;
   let best=available[0];
   for(const node of available)if(node.cost+holdingCost(node,b.s)<best.cost+holdingCost(best,b.s))best=node;
   const chain=[];
   for(let node=best;node.previous;node=node.previous)chain.push(node);
   chain.reverse();
   const legs=[];
   let s=a.s,id=chain.length?chain[0].previous.id:best.id;
   for(const node of chain){
    if(node.row.start>s)legs.push({start:s,end:node.row.start,id});
    legs.push({start:node.row.start,end:node.row.end,row:node.row,opposite:node.opposite});
    s=node.s;id=node.id;
   }
   if(s<b.s)legs.push({start:s,end:b.s,id});
   drivingRoutes.push({start:a.s,end:b.s,legs,hold});
  }
 }
 function plannedDrivingPosition(s){
  const route=atSpan(drivingRoutes,s),leg=route&&atSpan(route.legs,s);
  if(!leg)return null;
  return leg.row?crossoverPosition(leg.row,s,leg.opposite):route.hold(leg.id,s);
 }
 function stationAt(s){
  let lo=0,hi=platforms.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(platforms[mid].start<=s)lo=mid+1;else hi=mid;}
  for(let i=lo-1;i>=0&&i>=lo-5;i--)if(platforms[i].end>=s)return platforms[i];
  return null;
 }
 // One envelope for walls, floor, lighting and multi-track structures, in driving coordinates.
 function crossSection(s){
  const active=drivingPosition(s),rails=[{offset:0,level:0}];
  for(const t of network?.railsAt(s)||[]){const r=physicalRailPosition(t.id,s);rails.push({offset:r.offset-active.offset,level:r.level-active.level});}
  const st=trackStationAt(s)||stationAt(s);
  if(st?._connectionFrame){const f=st._connectionFrame;for(const t of f.rails){if(!stationAt(s)&&!st._connectedIds.includes(t.id)&&!layouts.disconnectedAt(st,t.id,s,direction,f))continue;const r=layouts.railPosition(st,t.id,s,direction,f);rails.push({offset:r.offset-active.offset,level:r.level-active.level});}}
  if(st&&!st._connectionFrame)rails.push(...st._extraTracks);
  // Include bypasses and moving rails at crossovers, even when the driving
  // path itself is interpolating between two different main lines.
  if(network?.enabled){
   for(const t of networkExtras(s)){
    if(t.kind==='line')continue;
    const r=networkExtraPosition(t,s);rails.push({offset:r.offset-active.offset,level:r.level-active.level});
   }
   for(const cross of crossoversAt(s))for(const other of (cross.double?[false,true]:[false])){
    const r=crossoverPosition(cross,s,other);rails.push({offset:r.offset-active.offset,level:r.level-active.level});
   }
  }
  let left=Math.min(...rails.map(r=>r.offset-3.4)),right=Math.max(...rails.map(r=>r.offset+3.4)),bottom=Math.min(...rails.map(r=>r.level-.4)),top=Math.max(...rails.map(r=>r.level+5.7));
  if(st){const f=st._connectionFrame,blend=f?smooth(s<f.start?1-(f.start-s)/Math.max(1,f.before):s>f.end?1-(s-f.end)/Math.max(1,f.after):1):1;
   const decks=st._platformSurfaces||[],legacy=!st.station_scene,l=Math.min(left,...decks.map(d=>d.left-1),legacy&&sides(st).includes(-1)?-9:left),r=Math.max(right,...decks.map(d=>d.right+1),legacy&&sides(st).includes(1)?9:right),z=Math.max(top,7,...decks.map(d=>d.level+5.7));left+=(l-left)*blend;right+=(r-right)*blend;top+=(z-top)*blend;
  }
  // The bridge edge is measured from the OUTERMOST occupied track or
  // platform. Never close an island platform or a boarding edge with a wall.
  function edge(side){
   let x=2.7,z=0,deckHeight=0;
   for(const rail of rails){
    const extent=side*rail.offset+2.7;
    if(extent>x){x=extent;z=rail.level;}
   }
   const include=(outside,level,start,end,height)=>{
    const d=Math.max(0,start-s,s-end);
    const blend=1-smooth(d/24);
    if(outside>x&&blend>0){
     x+=(outside-x)*blend;
     z+=(level-z)*blend;
     deckHeight=height*blend;
    }
   };
   if(st){
    if(!st.station_scene&&sides(st).includes(side))include(8,0,st.start,st.end,.9);
    for(const deck of st._platformSurfaces)
     include(side<0?-deck.left:deck.right,deck.level,deck.start,deck.end,.95);
   }
   return {x:side*x,z,top:z+deckHeight+1.3};
  }
  const west=edge(-1),east=edge(1);
  return {left:Math.min(left,west.x-.5),right:Math.max(right,east.x+.5),bottom,top,rails,edges:[west,east]};
 }
 function shade(s){
  const r=tunnelAt(s);if(!r)return 0;
  const entry=r.start===first?80:s-r.start,exit=r.end===last?80:r.end-s;
  const stationLight=stationAt(s)?1:(scene.structures?.undergroundLightBlend(s)??0);
  return .38*smooth(Math.min(entry,exit)/65)*(1-.25*stationLight);
 }
 const portals=ranges.flatMap(r=>[{s:r.start,kind:r.kind,entry:true},{s:r.end,kind:r.kind,entry:false}]).filter(p=>p.s>first+.01&&p.s<last-.01);
 const staticCuts=portals.map(p=>p.s);
 for(let i=1;i<points.length;i++){
  const a=points[i-1],b=points[i],da=a.z-a.ground-2,db=b.z-b.ground-2;
  if(a.mode!==b.mode)staticCuts.push(b.s);
  if((da>0)!==(db>0))staticCuts.push(a.s+(b.s-a.s)*da/(da-db));
 }
 for(const st of platforms){
  staticCuts.push(st.start,st.end);
  for(const d of st._platformSurfaces)staticCuts.push(d.start,d.end);
  if(st._connectionFrame){
   const f=st._connectionFrame;
   staticCuts.push(st._trackStart,st._trackEnd);
   for(const fraction of [.225,.35,.4,.45,.5,.575,.65,.75,.8]){
    staticCuts.push(f.start-f.before*fraction,f.end+f.after*fraction);
   }
  }
 }
 if(network?.enabled){
  for(const region of network.regions||[])for(const c of region.rows)for(const canonical of [c.s,c.s+c.length_m]){
   staticCuts.push(network.direction==='backward'?last-canonical:canonical);
  }
  for(const row of [...network.sections,...network.windows,...crossovers])staticCuts.push(row.start,row.end);
 }
 staticCuts.sort((a,b)=>a-b);
 function addStaticCuts(cuts,near,far){
  let lo=0,hi=staticCuts.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(staticCuts[mid]<=near)lo=mid+1;else hi=mid;}
  for(let i=lo;i<staticCuts.length&&staticCuts[i]<far;i++)cuts.push(staticCuts[i]);
 }
 function allocatedPosition(ai,s){
  const st=trackStationAt(s)||stationAt(s);
  const id=st&&ai.path?.[Math.round(st.center*1000)];
  let pos=routeOffset(ai.diversions,s);
  if(id&&st._connectionFrame?.railMap.has(id)){
   pos=layouts.railPosition(st,id,s,direction,st._connectionFrame);
  }else if(id&&st.station_scene&&layouts){
   const cfg=st.station_scene,rail=id==='T0'?cfg.main_track:cfg.tracks.find(t=>t.id===id);
   if(rail){
    const own=layouts.activeTrack(cfg,direction,st.stop_enabled!==false),p=drivingPosition(s);
    pos={offset:p.offset+(rail.offset_m-own.offset_m)*(direction==='forward'?1:-1),level:p.level+rail.level_m-own.level_m};
   }
  }
  if(!pos&&ai.opposing&&otherNetwork){
   pos=st?physicalRailPosition(network.at(s)[otherDirection+'_track'],s):
    {offset:-otherNetwork.drivingOffset(network.length-s),level:0};
  }
  return pos||normalPosition(s);
 }
 // Each bogie follows a fixed curve in chainage. Both cabs occupy the same
 // piece of rail when direction changes. Never tween the complete carriage.
 function shuntPosition(ai,s){
  const p=ai.shunt,u=clamp((s-p.start)/(p.end-p.start),0,1);
  if(p.storage){
   if((p.phase==='exit'?u===1:u===0))return allocatedPosition(ai,s);
   if(p.phase==='exit'?u===0:u===1)return physicalRailPosition('L2',s,true);
   const rail=crossoversAt(s).find(row=>row.id===p.switch);
   if(rail)return crossoverPosition(rail,s);
  }
  if(u===1)return allocatedPosition(ai,s);
  const a=allocatedPosition({opposing:!ai.opposing,path:p.path},s);
  if(!u)return a;
  const b=allocatedPosition(ai,s),f=root.RailTrackNetwork?.ease?.(u)??u*u*(3-2*u);
  return {offset:a.offset+(b.offset-a.offset)*f,level:a.level+(b.level-a.level)*f};
 }
 function trainSample(ai,s){
  const pos=ai.shunt?shuntPosition(ai,s):allocatedPosition(ai,s);
  const q=sample(s);
  return {...q,x:q.x+Math.cos(q.h)*pos.offset,y:q.y-Math.sin(q.h)*pos.offset,z:q.z+pos.level};
 }
 // The reference line is not the cab path during a diversion. Resolve the
 // signal on the same physical rail and vertical level as the train it serves.
 function signalSample(obj){
  const s=obj.s,id=obj.track_id;
  if(!id)return drivingSample(s);
  if(obj.station_center!=null){
   return trainSample({path:{[Math.round(obj.station_center*1000)]:id}},s);
  }
  if(!network?.enabled)return drivingSample(s);
  const q=sample(s),p=physicalRailPosition(id,s);
  return {...q,x:q.x+Math.cos(q.h)*p.offset,y:q.y-Math.sin(q.h)*p.offset,z:q.z+p.level};
 }
 const scene={signalSample,setDispatchPath(legs){
  const next=legs||[],key=next.map(p=>p.first+'>'+p.last).join('|');
  if(key!==dispatchPath.map(p=>p.first+'>'+p.last).join('|'))drawCaches.delete(scene);
  dispatchPath=next;
 },trainSample,shuntPosition,sample:drivingSample,baseSample:sample,ranges,portals,tunnelAt,stationAt,trackStationAt,platforms,shade,first,last,network,crossSection,networkExtras,networkExtraPosition,drivingPosition,drivingRoutes,drivingRouteIssues,mainTransferAt,physicalRailPosition,crossovers,crossoversAt,crossoverPosition,autoCrossovers,deletedAutoCrossovers,boundaryCrossovers,deletedBoundaryCrossovers,addStaticCuts};
 scene.landscape=root.RailLandscape?.create(scene,options.route,direction);
 scene.structures=root.RailStationStructures?.create(scene,platformEdges);
 return scene;
}
// Text is readable from the sign's front, in its applicable service direction.
// The scene geometry already runs in the service direction, including reverse services.
function objectLabelVisible(obj,state,q,eye){
 const direction=state.service_direction||'forward',applies=obj.direction||'forward';
 if(applies!=='both'&&applies!==direction)return false;
 const along=(q.x-eye.x)*Math.sin(q.h)+(q.y-eye.y)*Math.cos(q.h);
 return applies==='both'?Math.abs(along)>.05:along>.05;
}
function platformEdges(st,deck){
 if(deck.edges)return deck.edges;
 const rails=[{offset:0,level:0},...(st._extraTracks||[])],same=rails.filter(t=>Math.abs(t.level-deck.level)<.6);
 const left=same.some(t=>t.offset<deck.left&&deck.left-t.offset<=4.5),right=same.some(t=>t.offset>deck.right&&t.offset-deck.right<=4.5);
 return {boarding:[...(left?[deck.left]:[]),...(right?[deck.right]:[])],closed:[...(!left?[deck.left]:[]),...(!right?[deck.right]:[])]};
}
function carBody(ai,state,pt,i,pitch,detail,polygon){
 const spec=ai.appearance||root.trainModels?.[ai.train]||{};
 const {stripe='#258bbc',doors=4,roof:cap='#c2d4da',nose_m:cab=0,body:shell='#bdc9ce',width_m=2.78,height_m=3.69,mesh}=spec;
 const width=width_m/2;
 const raw=pt;
 pt=(u,x,z)=>raw(u,x,z*height_m/3.69);
 if(mesh && (detail||mesh.faces.length<=300)){
  const vertices=mesh.vertices.map(([x,y,z])=>pt(.5+(ai.opposing?-1:1)*z*.976,x*width_m,y*3.69));
  for(const [a,b,c,material] of mesh.faces)polygon([vertices[a],vertices[b],vertices[c]],[shell,stripe,cap,'#183146','#263640','#fff2af'][material]);
  return;
 }
 const first=i===(ai.opposing?0:ai.cars-1),last=i===(ai.opposing?ai.cars-1:0);
 const nose=Math.min(.48,cab/pitch),lo=.012+(first?nose:0),hi=.988-(last?nose:0);

 const longitudinal=(u,v,x,z,X,Z,color,lit=false)=>polygon([pt(u,x,z),pt(v,x,z),pt(v,X,Z),pt(u,X,Z)],color,null,lit);
 const panel=(u,x,y,z,h,color,lit=false)=>polygon([pt(u,x,z),pt(u,y,z),pt(u,y,h),pt(u,x,h)],color,null,lit);
 const span=hi-lo;
 longitudinal(lo,hi,-width+.2,3.69,width-.2,3.69,cap);
 for(const side of [-1,1]){
  const x=side*width;
  const face=(a,b,z,h,dx,color,lit=false)=>longitudinal(a,b,x+side*dx,z,x+side*dx,h,color,lit);
  longitudinal(lo,hi,x,3.37,x*.87,3.69,cap);
  face(lo,hi,.36,1,-.21,'#283336');
  face(lo,hi,.94,3.38,0,shell);
  face(lo,hi,1.34,1.6,.012,stripe);
  face(lo,hi,3.12,3.37,.012,cap);
  if(detail){
   for(const center of [.16,.84]){
    const u=clamp(center,lo+.06,hi-.06);
    face(u-.058,u+.058,.16,.8,-.09,'#1d2b34');
    face(u-.036,u+.036,.35,.56,-.07,'#475258');
   }
   const n=Math.max(1,Math.round(doors*span));
   const open=ai.door_side==='both'||(ai.door_side==='right'?1:ai.door_side==='left'?-1:0)*(ai.opposing?-1:1)===side;
   const slide=open?ai.door_fraction||0:0;
   for(let j=0;j<n;j++){
    const a=lo+span*j/n,b=lo+span*(j+1)/n,mid=(a+b)/2,r=Math.min(.75/pitch,(b-a)*.19);
    face(a+.01,mid-r-.008,1.88,3.02,.015,'#213c50');
    face(mid+r+.008,b-.01,1.88,3.02,.015,'#213c50');
    face(mid-r,mid+r,1,3.16,.02,slide>.02?'#ffe2a1':'#202d34',slide>.02);
    for(const sign of [-1,1]){
     const start=mid+(sign<0?-1:0)*r+sign*r*slide;
     face(start+.001,start+r-.001,1.01,3.14,.038,'#98aab3');
     face(start+r*.16,start+r*.84,1.93,2.94,.053,'#233d4d');
    }
   }
  }else face(lo+.02,hi-.02,1.88,3.02,.021,'#294256');
 }
 // A swept, tapered nose stays inside the physical car length.
 for(const end of [-1,1]){
  const outer=end<0?first:last,u=end<0?lo:hi;
  const front=ai.opposing===(end<0);
  const lamp=front?'#fff8c4':'#ff3539';
  if(!outer){panel(u,-width,width,.85,3.38,'#52636e');continue}
  if(cab){
   const rings=cab>4?[[0,1,3.67,.46],[.31,.92,3.39,.48],[.6,.76,2.1,.52],[.91,.45,1.42,.62],[1,.16,1.07,.75]]:
    [[0,1,3.67,.46],[.25,.98,3.43,.47],[.88,.93,1.78,.5],[1,.84,1.64,.57]];
   let prev;
   for(let j=0;j<rings.length;j++){
    const [t,w,h,b]=rings[j],r=width*w,v=u+end*nose*t;
    const ring=[[-r,b],[-r,h*.74],[-r*.74,h],[r*.74,h],[r,h*.74],[r,b]].map(([x,z])=>pt(v,x,z));
    if(prev)for(let k=0;k<5;k++){
     polygon([prev[k],ring[k],ring[k+1],prev[k+1]],j===2&&k===2?'#162d42':k===2?cap:k===1||k===3?stripe:shell);
    }
    if(j===rings.length-1)polygon(ring,shell);
    prev=ring;
   }
   const [t,w,h,b]=rings.at(-1);
   for(const k of [-1,1])panel(u+end*(nose+.001),k*width*w*.56-.07,k*width*w*.56+.07,b+.07,Math.min(h,b+.23),lamp,true);
  }else{
   panel(u,-width,width,.66,3.45,shell);
   panel(u+end*.001,-width*.96,width*.96,1.74,3.43,'#162b3d');
   panel(u+end*.002,-width*.82,width*.82,1.91,3.03,'#345469');
   panel(u+end*.003,-.055,.055,1.86,3.05,'#16222e');
   panel(u+end*.002,-width,width,1.28,1.6,stripe);
   panel(u+end*.003,-.52,.52,3.14,3.33,front?'#ffbd63':'#90412b',true);
   panel(u+end*.003,-.35,.35,.47,.89,'#13212c');
   for(const k of [-1,1])panel(u+end*.004,.76*width*k-.16,.76*width*k+.16,1.07,1.26,lamp,true);
  }
 }
}

function draw(c,w,h,scene,state,options={}){
 const overlay=options.overlay;
 const drawTracks=!overlay||overlay.layers.tracks,drawPlatforms=!overlay||overlay.layers.platforms;
 const quality=qualityPresets[options.quality]||qualityPresets.high;
 let cache=drawCaches.get(scene);if(!cache){cache=new Map();drawCaches.set(scene,cache)}
 // Bound the cache on long routes. Aligned cells reuse route samples between frames.
 trimCells(cache,4096);
 const sample=s=>{if(!cache.has(s)){const q=scene.sample(s);cache.set(s,q?{...q,ch:Math.cos(q.h),sh:Math.sin(q.h)}:q)}return cache.get(s)};
 const eye=sample(state.s);if(!eye)return;
 const camera=options.camera||{},cameraHeight=clamp(Number(camera.height_m??3)||3,1.5,10),cameraSide=clamp(Number(camera.side_m??0)||0,-2,2),cameraPitch=clamp(Number(camera.pitch_deg??0)||0,-15,15)*Math.PI/180;
 const pitchCos=Math.cos(cameraPitch),pitchSin=Math.sin(cameraPitch);
 const eyeCos=Math.cos(eye.path_h??eye.h),eyeSin=Math.sin(eye.path_h??eye.h);
 const eyeX=eye.x+eyeCos*cameraSide,eyeY=eye.y-eyeSin*cameraSide;
 const weather=state.environment,atmosphere=!!((weather?.enabled||weather?.dense_fog)&&(weather.visual_exposure!=null?weather.visual_exposure>0:!scene.tunnelAt(state.s))),visibility=atmosphere?weather.visibility_m:5000;
 // Weather fades geometry; it must not delete objects which were in view.
 // Retain occluding terrain/walls out to the same quality-dependent horizon.
 const horizon=h * (overlay ? .5 : .40);
 const f=overlay?h/(2*Math.tan(overlay.fovy/2)):w*.8*(70/clamp(Number(camera.fov_deg??70)||70,45,100));
 const far=Math.min(scene.last,state.s+quality.distance);
 const near=overlay?.overhead?Math.max(scene.first,state.s-quality.distance/2):state.s+.2;
 const dimensional=!overlay&&options.lighting==='dynamic';
 const time=((state.clock??43200)%86400)/86400,angle=(time-.25)*Math.PI*2;
 const solar=state.solar;
 const day=solar?.day??clamp(Math.sin(angle)*3+.25,0,1);
 const sun=dimensional?(solar||{day,x:Math.cos(angle),y:-.46,z:Math.max(0,Math.sin(angle))}):null;
 const night=solar?.night??(scene.structures?.active?root.RailStationStructures.nightAmount(state.clock):dimensional?1-day:0);
 const clouds=atmosphere?(weather.sky_overcast??(weather.weather==='clear'?0:1)):0;
 const warm=(solar?.warm||0)*(1-.82*clouds);
 const facing=solar?clamp((solar.x*eyeSin+solar.y*eyeCos+1)/2,0,1):0;
 const glowAmount=warm*(.40+.60*facing);
 // Blend ambient night shading by distance from an automatically lit platform.
 const ambientNight=night*(1-(scene.structures?.undergroundLightBlend(state.s)??0));
 const fogRGB=[186-146*ambientNight+68*glowAmount,196-149*ambientNight+23*glowAmount,199-142*ambientNight-17*glowAmount];
 function rgb(values){return '#'+values.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('');}
 function tint(color,depth,maxMix=1,glow=false){
  if((!atmosphere&&!ambientNight&&!dimensional)||!/^#[a-f0-9]{6}$/i.test(color))return color;
  const mix=atmosphere?clamp(1-Math.exp(-3*Math.pow(Math.max(0,depth)/visibility,1.5)),0,maxMix):dimensional&&!glow?maxMix*.47*smooth(depth/1100):0;
  const shade=1-ambientNight*(glow?0:maxMix<1?.42:.68);
  return rgb(fogRGB.map((v,i)=>parseInt(color.slice(1+i*2,3+i*2),16)*shade*(1-mix)+v*mix));
 }
 // Avoid converting fogged colours to CSS and back for every WebGL primitive.
 function tintRGB(color,depth,maxMix=1,glow=false){
  const code=colorCode(color);
  if(!atmosphere&&!ambientNight&&!dimensional)return code;
  const mix=atmosphere?clamp(1-Math.exp(-3*Math.pow(Math.max(0,depth)/visibility,1.5)),0,maxMix):dimensional&&!glow?maxMix*.47*smooth(depth/1100):0;
  const light=(1-ambientNight*(glow?0:maxMix<1?.42:.68))*(1-mix);
  return Math.round((code>>16)*light+fogRGB[0]*mix)<<16|
         Math.round((code>>8&255)*light+fogRGB[1]*mix)<<8|
         Math.round((code&255)*light+fogRGB[2]*mix);
 }
 if(!overlay){
 const sky=c.createLinearGradient(0,0,0,h),overcast=clouds;
 const top=[84,133,158].map((v,i)=>(v*(1-overcast)+[137,157,167][i]*overcast)*(1-night)+[12,22,44][i]*night);
 sky.addColorStop(0,rgb(top));
 if(solar){
  const blend=(a,b,f)=>a.map((v,i)=>v+(b[i]-v)*f);
  const rim=blend(fogRGB,[255,158,93],glowAmount*.86);
  sky.addColorStop(.23,rgb(blend(blend(top,rim,.48),[184,105,133],warm*.43)));
  sky.addColorStop(.40,rgb(rim));
 }else sky.addColorStop(.5,tint('#cfddd9',visibility));
 sky.addColorStop(1,tint('#83967b',visibility));
 c.fillStyle=sky;c.fillRect(0,0,w,h);
 c.fillStyle=tint(scene.tunnelAt(state.s)?'#787d7c':'#667e68',visibility);c.fillRect(0,horizon,w,h-horizon);
 }
 // Evaluate normals in world space before clipping. The camera crossing
 // a polygon edge must not change the incident light or the material.
 const litColors=new Map();
 function illuminate(vertices,color){
  const [a,b,c]=vertices;
  if(!c||!/^#[0-9a-f]{6}$/i.test(color))return color;
  const x=b.x-a.x,y=b.y-a.y,z=b.z-a.z,u=c.x-a.x,v=c.y-a.y,w=c.z-a.z;
  const nx=y*w-z*v,ny=z*u-x*w,nz=x*v-y*u;
  const lambert=Math.abs(nx*sun.x+ny*sun.y+nz*sun.z)/(Math.hypot(nx,ny,nz)||1);
  const level=Math.round(20*(.83+.27*lambert*day*(weather?.sky_overcast!=null?1-.55*weather.sky_overcast:1)));
  const key=color+level;
  if(!litColors.has(key))litColors.set(key,rgb([1,3,5].map(k=>Math.min(255,parseInt(color.slice(k,k+2),16)*level/20))));
  return litColors.get(key);
 }
 let terrainLayer=false;
 const faces=[],lines=[],labels=[],signalHeads=[];let signalParts=null,waysidePaint=false,trackLayer=0,trackDepth=0;
 const world=(q,side=0,up=0)=>({s:q.s,x:q.x+q.ch*side,y:q.y-q.sh*side,z:q.z+up});
 const cam=overlay?.toCamera||(p=>{const dx=p.x-eyeX,dy=p.y-eyeY,forward=dx*eyeSin+dy*eyeCos,up=p.z-eye.z-cameraHeight;return {x:dx*eyeCos-dy*eyeSin,y:up*pitchCos+forward*pitchSin,z:forward*pitchCos-up*pitchSin}});
 const project=p=>[w/2+f*p.x/p.z,horizon-f*p.y/p.z];
 const planes=[v=>v.z-.15,v=>3000-v.z,v=>v.x+w/(2*f)*v.z,v=>w/(2*f)*v.z-v.x,v=>v.y+(h-horizon)/f*v.z,v=>horizon/f*v.z-v.y];
 const lateral=w/(2*f),above=horizon/f,below=(h-horizon)/f;
 const normX=Math.hypot(1,lateral),normTop=Math.hypot(1,above),normBottom=Math.hypot(1,below);
 // A conservative bounding sphere skips complete groups outside the cab view.
 // The Cesium overlay may use another projection; retain its per-face tests.
 if(!overlay)polygon.visible=rows=>{
  if(rows.length<4)return true;
  const box=bounds(rows),r=box.radius,p=cam(box);
  return p.z+r>=.15&&p.z-r<=3000&&Math.abs(p.x)<=lateral*p.z+r*normX&&
    p.y<=above*p.z+r*normTop&&p.y>=-below*p.z-r*normBottom;
 };
 function clip(vertices){
  let outside=0,common=63;
  for(const v of vertices){
   const z=v.z,side=lateral*z;
   const code=(z<.15?1:0)|(z>3000?2:0)|(v.x< -side?4:0)|(v.x>side?8:0)|
      (v.y< -below*z?16:0)|(v.y>above*z?32:0);
   outside|=code;common&=code;
  }
  if(common)return [];if(!outside)return vertices;
  let out=vertices;for(let k=0;k<planes.length;k++){if(!(outside&(1<<k)))continue;const plane=planes[k],input=out;out=[];if(!input.length)break;for(let i=0;i<input.length;i++){const a=input[i],b=input[(i+1)%input.length],da=plane(a),db=plane(b);if(da>=0)out.push(a);if((da>=0)!==(db>=0)){const t=da/(da-db);out.push({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,z:a.z+(b.z-a.z)*t});}}}return out;
 }
 function polygon(vertices,color,text=null,glow=false,depthBias=0){const vs=new Array(vertices.length);
  let sum=0;
  for(let i=0;i<vertices.length;i++){const v=vs[i]=cam(vertices[i]);sum+=v.z}
  const out=clip(vs);if(out.length<3)return;
  const depth=trackLayer?trackDepth:sum/vs.length;
  if(sun&&!glow&&!text&&!waysidePaint&&!trackLayer&&!signalParts)color=illuminate(vertices,color);const backdrop=terrainLayer||['#6f8664','#7c906d','#879979','#94a389','#78896e'].includes(color);(signalParts||faces).push({type:'face',vs:out,color,depth,trackLayer,backdrop,text,board:vs,wayside:waysidePaint,glow,depthBias});}
 function quad(a,b,l,r,u,v,color){polygon([world(a,l,u),world(a,r,v),world(b,r,v),world(b,l,u)],color)}
 function stroke(a,b,color,width=1){a=cam(a);b=cam(b);const depth=trackLayer?trackDepth:(a.z+b.z)/2;for(const plane of planes){const da=plane(a),db=plane(b);if(da<0&&db<0)return;if((da<0)!==(db<0)){const t=da/(da-db),p={x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,z:a.z+(b.z-a.z)*t};if(da<0)a=p;else b=p;}}lines.push({type:'line',a,b,color,width,depth,trackLayer,wayside:waysidePaint});}
 // Static rail and deck positions live as long as this scene. Camera cuts
 // move with the train, so cap the number of retained sections.
 const sections=cache.sections??=new Map();
 trimCells(sections,2500);
 function section(s){
  if(!sections.has(s))sections.set(s,scene.crossSection(s));
  return sections.get(s);
 }
 // Put the centres on a fixed grid shared by all tracks. At close range
 // give sleepers a front and a top face, and keep the rail heads above them.
 // Keep the inside rail at the formation height. A positive radius turns right.
 const bank=(p,x)=>p.cant_mm && p.radius ? p.cant_mm*.001*Math.max(0,Math.min(1,.5-Math.sign(p.radius)*x*1000/(p.gauge_mm||1435))):0;
 function sleepers(a,b,u=0,v=0,y=0,z=0){
  const step=dimensional&&options.quality!=='performance'?1.5:6;
  for(let n=Math.ceil(a.s/step);n*step<b.s;n++){
   const s=n*step;
   if(s-near>120&&n%4&&step<6)continue;
   const k=(s-a.s)/(b.s-a.s),x=u+k*(v-u),h=y+k*(z-y),p=sample(s);
   if(step<6&&s-near<78){
    const base=world(p,x,h);
    const end=(d,t,H)=>({s:s+t,x:base.x+d*p.ch+t*p.sh,y:base.y-d*p.sh+t*p.ch,z:base.z+H+bank(p,d)});
    const left=end(-1.22,-.12,.055),right=end(1.22,-.12,.055);
    polygon([left,right,end(1.22,.12,.055),end(-1.22,.12,.055)],'#575c56');
    polygon([end(-1.22,-.12,-.02),end(1.22,-.12,-.02),right,left],'#363d3e');
   }else stroke(world(p,x-1.15,h+.035+bank(p,-1.15)),world(p,x+1.15,h+.035+bank(p,1.15)),'#414b48',.12);
  }
 }
 function corridor(kind,s){
  const e=section(s),round=kind!=='square'&&e.right-e.left<7.0&&!scene.trackStationAt(s),middle=(e.left+e.right)/2,radius=(e.right-e.left)/2,pts=[[e.left,e.bottom],[e.left,round?1.9:e.top]];
  for(let i=1;i<=16;i++){const angle=Math.PI-i*Math.PI/16;pts.push([middle+radius*Math.cos(angle),round?1.9+(e.top-1.9)*Math.sin(angle):e.top]);}
  pts.push([e.right,e.bottom]);return pts;
 }
 function shellQuad(a,b,u,v,U,V,color){polygon([world(a,...u),world(a,...v),world(b,...V),world(b,...U)],color);}
 function lamp(sec,side){const left=sec[0][0],right=sec.at(-1)[0],x=left+(right-left)*(side<0?.2:.8);let roof=-Infinity;for(let k=1;k<sec.length-2;k++){const a=sec[k],b=sec[k+1];if(x>=a[0]&&x<=b[0])roof=Math.max(roof,a[1]+(b[1]-a[1])*(x-a[0])/Math.max(.00001,b[0]-a[0]));}return [x,roof-.12];}
 // Split render cells at portals and station edges, so mouths do not flicker or slide in 6 m jumps.
 if(!overlay&&scene.landscape)scene.landscape.trees(near,far,sample,section,polygon,options.detail||options.quality,sun);
 if(!overlay&&scene.landscape)scene.landscape.objects(near,far,options.detail||options.quality,polygon,stroke,sample,section);
 const cuts=[near,far];for(let s=Math.ceil(near/6)*6;s<far;){cuts.push(s);const d=s-near;s+=d<120?6:d<360?quality.middle:quality.distant*(atmosphere&&d>visibility*1.4?4:1);}
 scene.addStaticCuts?.(cuts,near,far);
 // Split walls at object planes. A wall cell straddling a sign would otherwise
 // sort in front of half its face despite the board being inside the tunnel.
 const temporary=drawTracks?(state.traffic?.trains||[]).filter(a=>a.active&&a.shunt&&!a.shunt.switch&&!a.shunt.same):[];

 for(const ai of temporary)for(let j=0;j<=16;j++){
  const p=ai.shunt,s=p.start+(p.end-p.start)*j/16;
  if(s>near&&s<far)cuts.push(s);
 }
 for(const obj of state.wayside||[])if(obj.s>near&&obj.s<far)cuts.push(obj.s);
 cuts.sort((a,b)=>a-b);
 if(drawTracks||drawPlatforms)for(let i=0;i<cuts.length-1;i++){
  if(cuts[i+1]-cuts[i]<.001)continue;
  trackLayer=0;const a=sample(cuts[i]),b=sample(cuts[i+1]),mid=(a.s+b.s)/2,q=sample(mid),tunnel=scene.tunnelAt(mid),st=scene.stationAt(mid);
  const elevated=!tunnel&&(q.mode==='elevated'||q.z-q.ground>2);
  const extras=drawTracks?(scene.networkExtras?.(mid)||[]):[];
  // Use both ends of the same cross-section for terrain, roadbed and walls.
  // One-sided samples preserve sharp platform ends without cutting across a rail.
  const eps=Math.min(.0001,(b.s-a.s)/4);
  const firstEdge=section(a.s+eps),lastEdge=section(b.s-eps);
  const span={left:firstEdge.edges[0].x,right:firstEdge.edges[1].x};
  if(!overlay&&!tunnel)for(const j of [0,1]){
   const side=j===0?-1:1;
   const edgeA=Math.abs(firstEdge.edges[j].x)+.35,edgeB=Math.abs(lastEdge.edges[j].x)+.35;
   if(scene.landscape){
    terrainLayer=true;
    scene.landscape.surface(a,b,edgeA,edgeB,side,world,polygon,options.quality,near);
    terrainLayer=false;

    continue;
   }
   const terrain=(p,edge,d)=>world(p,side*(edge+d),p.ground-p.z+
     (Math.max(0,p.ground-25)*.10+5)*Math.sin(Math.min(1,d/160)*Math.PI/2));
   const widths=[0,21,87,257,597];
   for(let k=0;k<widths.length-1;k++){
    const l=widths[k],r=widths[k+1];
    polygon([terrain(a,edgeA,l),terrain(a,edgeA,r),terrain(b,edgeB,r),terrain(b,edgeB,l)],['#6f8664','#7c906d','#879979','#94a389'][k]);
   }
  }
  if(drawTracks){
  trackDepth=cam(world(q)).z;
  if(!tunnel){
   // A continuous slab closes the gaps between parallel ballast strips
   // and below the opposite track at a cut, portal or bridge transition.
   trackLayer=-4;
   const floor=(sec,j)=>[sec.edges[j].x+(j?1:-1)*.36,sec.bottom+.28];
   shellQuad(a,b,floor(firstEdge,0),floor(firstEdge,1),floor(lastEdge,0),floor(lastEdge,1),elevated?'#e5e7e3':'#7c817b');
  }
  trackLayer=1;
  quad(a,b,-2.2,2.2,0,0,tunnel?'#787d7c':elevated?'#929993':'#7c817b');trackLayer=0;
  trackLayer=5;
  if(elevated)for(const j of [0,1]){
   const u=firstEdge.edges[j],v=lastEdge.edges[j],d=j ? .25 : -.25;
   const wall=(e,x,top)=>[e.x+x,top?e.top:e.z-.13];
   for(const [l,r,up,high] of [[0,0,false,true],[0,d,true,true],[d,d,true,false]])
    shellQuad(a,b,wall(u,l,up),wall(u,r,high),wall(v,l,up),wall(v,r,high),'#eef0eb');
  }
  trackLayer=3;
  for(const side of [-1,1]){
   const rail=side*(q.gauge_mm||1440)/2000;
   const za=.08+bank(a,rail),zb=.08+bank(b,rail);
   shellQuad(a,b,[rail-.06,za],[rail+.06,za],[rail-.06,zb],[rail+.06,zb],'#d7dcd7');
  }trackLayer=2;
  sleepers(a,b);trackLayer=0;
  }
  if(!overlay&&tunnel){
   // Ground above the bore hides distant surface track without closing its mouth.
   if(tunnel.kind==='square')polygon([world(a,-90,Math.max(a.ground-a.z,7)),world(a,90,Math.max(a.ground-a.z,7)),world(b,90,Math.max(b.ground-b.z,7)),world(b,-90,Math.max(b.ground-b.z,7))],'#78896e');
   const secA=corridor(tunnel.kind,a.s),secB=corridor(tunnel.kind,b.s),sec=corridor(tunnel.kind,mid);
   trackLayer=-3;for(let k=0;k<sec.length-1;k++)shellQuad(a,b,secA[k],secA[k+1],secB[k],secB[k+1],st?(k>0&&k<sec.length-2?'#aab9b7':'#929f9e'):tunnel.kind==='square'?'#858e91':k%2?'#777e80':'#81888a');
   // Close the complete bore underneath every rail; no grass-coloured gaps between roadbeds.
   trackLayer=-4;shellQuad(a,b,secA[0],secA.at(-1),secB[0],secB.at(-1),'#787d7c');trackLayer=-2;
   if(Math.floor(a.s/18)!==Math.floor(b.s/18))for(let k=0;k<sec.length-1;k++)stroke(world(q,...sec[k]),world(q,...sec[k+1]),'#505e65',.09);
   trackLayer=-1;for(const side of [-1,1]){const u=lamp(secA,side),v=lamp(secB,side);shellQuad(a,b,[u[0]-.06,u[1]],[u[0]+.06,u[1]],[v[0]-.06,v[1]],[v[0]+.06,v[1]],Math.floor(mid/12)%3===0?'#f3ebc4':'#566366');}

   trackLayer=0;if(st&&!st.station_scene)for(const side of sides(st)){const x=side<0?sec[0][0]:sec.at(-1)[0];quad(a,b,x,x,1.8,3,'#4b848d');}
  }else if(!overlay&&Math.floor(a.s/70)!==Math.floor(b.s/70)){
   const mast=sample(Math.floor(b.s/70)*70),pole=Math.min(-3.3,span.left-.8);
   stroke(world(mast,pole,0),world(mast,pole,6),'#4d6164',.15);
   stroke(world(mast,pole,6),world(mast,span.right,6),'#4d6164',.11);
   if(dimensional){
    stroke(world(mast,pole,4.6),world(mast,pole+1.5,6),'#44545c',.09);
    stroke(world(mast,0,6),world(mast,0,5.45),'#36454a',.065);
   }
  }
  if(dimensional&&!tunnel&&!st&&drawTracks)stroke(world(a,0,5.45),world(b,0,5.45),'#4c5254',.02);
  if(drawPlatforms&&st&&!st.station_scene)for(const side of sides(st)){
   quad(a,b,side*2.3,side*8,.9,.9,'#c6c3ad');quad(a,b,side*2.3,side*2.5,.93,.93,'#f4cf65');quad(a,b,side*2.3,side*2.3,0,.9,'#818b87');
   if(!tunnel){quad(a,b,side*2.1,side*8.3,4.6,4.8,'#bfc8c7');quad(a,b,side*2.1,side*2.1,4.35,4.6,'#788c93');}
   if(Math.floor(a.s/12)!==Math.floor(b.s/12)){polygon([world(q,side*6,.9),world(q,side*6.25,.9),world(q,side*6.25,tunnel?7:4.75),world(q,side*6,tunnel?7:4.75)],'#738789');
    const sign=cam(world(q,side*6.3,3.2));if(sign.z>2&&Math.floor(a.s/36)!==Math.floor(b.s/36))labels.push({p:sign,text:st.name,color:'#e8f1ed',depth:sign.z});}
  }
  // Configured decks and legacy display rails; connected rails are drawn above.
  // Longitudinal physics keep the original route chainage.
  const throat=scene.trackStationAt?.(mid);
  if(drawTracks&&throat){
   const L=root.RailStationLayout,dir=throat._sceneDirection,frame=throat._connectionFrame;
   const activeA=scene.drivingPosition(a.s),activeB=scene.drivingPosition(b.s),activeM=scene.drivingPosition(mid);
   const relative=(id,s,active)=>{const t=L.railPosition(throat,id,s,dir,frame);return {offset:t.offset-active.offset,level:t.level-active.level};};
   // Draw every selected branch through the throat, merging outside all deck ends.
   for(const t of frame.rails){
    if(t.id===throat._activeId&&!frame.linkTargets)continue;
    if(!st&&!throat._connectedIds.includes(t.id)&&!L.disconnectedAt(throat,t.id,mid,dir,frame))continue;
    const u=relative(t.id,a.s,activeA),v=relative(t.id,b.s,activeB),m=relative(t.id,mid,activeM);
    if(Math.abs(m.offset)<.015&&Math.abs(m.level)<.015)continue;
    const strip=(l,r,z,color)=>polygon([world(a,u.offset+l,u.level+z+bank(a,(l+r)/2)),world(a,u.offset+r,u.level+z+bank(a,(l+r)/2)),world(b,v.offset+r,v.level+z+bank(b,(l+r)/2)),world(b,v.offset+l,v.level+z+bank(b,(l+r)/2))],color);
    trackLayer=1;strip(-2.05,2.05,-.03,'#777b77');trackLayer=3;for(const rail of [-1,1].map(d=>d*(q.gauge_mm||1440)/2000))strip(rail-.06,rail+.06,.08,'#d9dddc');trackLayer=2;
    sleepers(a,b,u.offset,v.offset,u.level,v.level);trackLayer=0;
   }
  }
  function extraRail(position,color='#d9dddc'){
   const rel=s=>{const t=position(s),p=scene.drivingPosition(s);return {offset:t.offset-p.offset,level:t.level-p.level};},u=rel(a.s),v=rel(b.s),m=rel(mid);
   if(Math.abs(m.offset)<.015&&Math.abs(m.level)<.015)return;
   const strip=(l,r,z,color)=>polygon([world(a,u.offset+l,u.level+z+bank(a,(l+r)/2)),world(a,u.offset+r,u.level+z+bank(a,(l+r)/2)),world(b,v.offset+r,v.level+z+bank(b,(l+r)/2)),world(b,v.offset+l,v.level+z+bank(b,(l+r)/2))],color);
   trackLayer=1;strip(-2.05,2.05,-.03,'#777b77');trackLayer=3;for(const rail of [-1,1].map(d=>d*(q.gauge_mm||1440)/2000))strip(rail-.06,rail+.06,.08,color);trackLayer=2;
   sleepers(a,b,u.offset,v.offset,u.level,v.level);trackLayer=0;
  }
  for(const ai of temporary){
   const p=ai.shunt;
   if((mid-p.start)*(mid-p.end)<=0)extraRail(s=>scene.shuntPosition(ai,s),'#ebd396');
  }
  for(const item of extras)extraRail(s=>scene.networkExtraPosition(item,s));
  if(drawTracks&&scene.network?.enabled)for(const crossover of scene.crossoversAt(mid))for(const opposite of (crossover.double?[false,true]:[false]))extraRail(s=>scene.crossoverPosition(crossover,s,opposite),'#e9d8a4');
  if(st?.station_scene){
   if(drawTracks&&!throat)
   for(const t of st._extraTracks){
    const x=t.offset,z=t.level;
    if(Math.abs(x)>320||z<-45||z>45)continue;
    quad(a,b,x-2.05,x+2.05,z-.03,z-.03,z>2?'#9da7a4':'#777b77');
    for(const rail of [-.72,.72])quad(a,b,x+rail-.06,x+rail+.06,z+.08,z+.08,'#d9dddc');
    if(Math.floor(a.s/6)!==Math.floor(b.s/6))stroke(world(q,x-1.25,z+.04),world(q,x+1.25,z+.04),'#444b49',.12);
    if(z>2&&Math.floor(a.s/24)!==Math.floor(b.s/24))stroke(world(q,x,z-.1),world(q,x,-.2),'#718084',.24);
   }
   if(drawPlatforms)for(const deck of st._platformSurfaces){
    if(mid<deck.start||mid>deck.end)continue;
    trackLayer=4;const l=deck.left,r=deck.right,z=deck.level+.95;
    const cameraLateral=(eyeX-q.x)*q.ch-(eyeY-q.y)*q.sh;
    if(cameraLateral<=l)quad(a,b,l,l,deck.level,z,'#858f8b');
    if(cameraLateral>=r)quad(a,b,r,r,deck.level,z,'#858f8b');
    const appearance=deck.appearance;
    const stationRenderer=root.RailStationStructures;
    const floor=stationRenderer?.floorColors[appearance?.floor]??'#c7c2b2';
    quad(a,b,l,r,z,z,floor);
    if(appearance?.floor==='tile'&&mid-near<160&&Math.floor(a.s/6)!==Math.floor(b.s/6)){
     stroke(world(q,l+.03,z+.01),world(q,r-.03,z+.01),'#828fa0',.035);
    }
    const edges=deck.edges||platformEdges(st,deck);
    const bands=stationRenderer?.safetyBands[appearance?.safety_line??'yellow']??defaultSafetyBands;
    for(const edge of edges.boarding)for(const [start,end,color] of bands){
     const side=edge===l?1:-1,inner=edge+start*side,outer=edge+end*side;
     quad(a,b,Math.min(inner,outer),Math.max(inner,outer),z+.02,z+.02,color);
    }
    // Hidden rear fascias must not paint over the deck in the Canvas fallback.
    if(deck.style==='enclosed'){
     for(const wall of edges.closed){
     quad(a,b,wall,wall,z,deck.level+4.7,'#9eb0b2');
     if(Math.floor(a.s/9)!==Math.floor(b.s/9))stroke(world(q,wall,z+1.6),world(q,wall,deck.level+4),'#365760',.18);
     }
    }
    if(deck.roof&&!st._structureRoof&&!stationRenderer?.customRoof(deck)){
     const roof=deck.level+4.75;
     quad(a,b,l-.25,r+.25,roof,roof,'#b6c5c7');
     if(Math.floor(a.s/18)!==Math.floor(b.s/18)){
      for(const x of [l+.65,r-.65])stroke(world(q,x,z),world(q,x,roof),'#6d8085',.13);
     }
    }
    if(Math.floor(a.s/35)!==Math.floor(b.s/35)){
     const x=(l+r)/2,top=deck.level+(deck.roof?4.36:3.3);
     const sign=cam(world(q,x,top));const text=[deck.objectKinds?.has('nameplate')?'':st.name,
      deck.objectKinds?.has('platform_number')?'':deck.id].filter(Boolean).join(' · ');
     if(sign.z>1&&text)labels.push({p:sign,text,color:'#e9f4ed',depth:sign.z});
     // Platform bench and lighting post (low-poly, distance culled).
     if(!tunnel&&Math.abs(q.s-deck.center)<180){
      const bx=x+.55;
      if(!deck.objectKinds?.has('bench'))polygon([world(q,bx-.5,z+.25),world(q,bx+.5,z+.25),world(q,bx+.5,z+.50),world(q,bx-.5,z+.50)],'#426970');
      if(!deck.roof)stroke(world(q,x,z),world(q,x,z+4.0),'#667b82',.10);
     }
    }
   }
  }
 }
 trackLayer=0;
 // Both bogies use the service's allocated rail, including each end of a turnout.
 if(drawTracks)for(const ai of state.traffic?.trains||[]){
  if(!ai.active||(ai.opposing?ai.s+ai.length:ai.s)<near||(ai.opposing?ai.s:ai.s-ai.length)>far)continue;
  const bogie=s=>scene.trainSample?.(ai,s)||sample(s);
  const cars=Math.max(1,ai.cars),pitch=ai.length/cars;
  for(let i=cars-1;i>=0;i--){
   const tail=ai.opposing?ai.s+pitch*i:ai.s-pitch*(i+1);
   if(tail>far||tail+pitch<near)continue;
   const a=bogie(tail+pitch*.16),b=bogie(tail+pitch*.84);
   const hCar=Math.atan2(b.x-a.x,b.y-a.y),sn=Math.sin(hCar),cs=Math.cos(hCar);
   const pt=(u,x,z)=>{
    const t=(u-.16)/.68;
    return {s:tail+u*pitch,x:a.x+(b.x-a.x)*t+x*cs,y:a.y+(b.y-a.y)*t-x*sn,z:a.z+(b.z-a.z)*t+z};
   };
   carBody(ai,state,pt,i,pitch,tail-state.s<(options.quality==='performance'?80:220),polygon);
  }
 }
 if(drawPlatforms)scene.structures?.draw(near,far,state,options.detail||options.quality,polygon);
 // Portal ring is open, with lining inside; the opening is never a painted black rectangle.
 if(!overlay)for(const portal of scene.portals){if(portal.s<near||portal.s>far)continue;const q=sample(portal.s),sec=corridor(portal.kind,portal.s,scene.stationAt(portal.s)||scene.trackStationAt?.(portal.s));
  for(let k=0;k<sec.length-1;k++){const a=sec[k],b=sec[k+1];const outer=([x,z])=>[x+Math.sign(x)*.65,z+(z===sec[0][1]?0:.65)];polygon([world(q,...a),world(q,...b),world(q,...outer(b)),world(q,...outer(a))],portal.kind==='round'?'#a1a39a':'#b2b7b2');}
  if(portal.kind==='round'){
   // Keep the portal opening out of the green mesh itself. Clipping one
   // concave polygon at the near plane used to fill the far track in WebGL.
   const left=sec[0][0]-.65,right=sec.at(-1)[0]+.65;
   const roof=Math.max(...sec.map(p=>p[1]))+.65;
   const low=Math.min(-65,left-20),high=Math.max(65,right+20);
   const silhouette=[[low,roof]];
   for(let x=low;x<=high;x++){
    const peaks=28*Math.exp(-(((x+32)/15)**2))+22*Math.exp(-(((x-2)/13)**2))+35*Math.exp(-(((x-33)/17)**2));
    silhouette.push([x,roof+peaks]);
   }
   silhouette.push([high,roof]);
   polygon(silhouette.map(v=>world(q,...v)),'#648657');
   for(const [l,r] of [[low,left],[right,high]])
    polygon([[l,-1],[r,-1],[r,roof],[l,roof]].map(v=>world(q,...v)),'#648657');
   for(let i=1;i<sec.length-2;i++){
    const [x,z]=sec[i],[y,h]=sec[i+1];
    if(Math.min(z,h)+.65<roof)polygon([[x,z+.65],[y,h+.65],[y,roof],[x,roof]].map(v=>world(q,...v)),'#648657');
   }
  }else{
   const l=Math.min(-18,sec[0][0]-2),r=Math.max(18,sec.at(-1)[0]+2),z=Math.max(...sec.map(p=>p[1]))+.65;
   polygon([world(q,l,z+1.6),world(q,r,z+1.6),world(q,r,z),world(q,l,z)],'#829378');
  }

 }
 if(!overlay||overlay.layers.stopLines)for(const st of scene.platforms){const s=st.center+state.train.length/2;if(st.stop_enabled===false||s<near||s>far)continue;const q=sample(s);stroke(world(q,-1.5,.16),world(q,1.5,.16),'#ffdc78',.11);for(const side of sides(st)){const sign=cam(world(q,side*3,2.8));if(sign.z>1)labels.push({p:sign,text:'停車線 / '+st.name,color:'#fff1c6',depth:sign.z});}}
 // The incident's obstacle exists only after its live publication.
 const obstacle=state.operational_events?.obstruction;
 if(!overlay&&obstacle&&obstacle.s>=near&&obstacle.s<=far){
  const q=sample(obstacle.s);
  polygon([world(q,-1.1,.12),world(q,1.05,.12),world(q,.72,1.0),world(q,-.5,1.15)],'#a8664d');
  stroke(world(q,-1.3,.18),world(q,1.3,.95),'#ffce55',.16);
  stroke(world(q,-1.3,.95),world(q,1.3,.18),'#ffce55',.16);
  const p=cam(world(q,0,1.55));if(p.z>1)labels.push({p,text:'軌道異物：必須停車',color:'#ff8fae',depth:p.z});
 }
 // Wayside objects use service-oriented chainage and sides from Python.
 waysidePaint=true;
 for(const obj of state.wayside||[]){
  if(overlay&&!overlay.layers[obj.kind==='signal'?'signals':'signs'])continue;
  if(obj.s<near||obj.s>far)continue;
  if(obj.kind==='signal'&&obj.direction&&obj.direction!=='both'&&obj.direction!==(state.service_direction||'forward'))continue;
  const mounted=obj.kind==='signal'&&obj.track_id;
  const ref=mounted?scene.signalSample(obj):null;
  const q=ref?{...ref,ch:Math.cos(ref.h),sh:Math.sin(ref.h)}:sample(obj.s);
  const side=mounted?0:(obj.side==='left'?-1:1)*(scene.tunnelAt(obj.s)?2.65:3.1),height=mounted?4.65:obj.height||3;
  if(mounted){
   // Overhead cantilever, with the head centred on its own rail.
   const mast=-2.03,top=height+.69;
   stroke(world(q,mast,0),world(q,mast,top),'#778688',.115);
   stroke(world(q,mast,top-.7),world(q,mast+.85,top),'#909b9d',.07);
   stroke(world(q,mast,top),world(q,.23,top),'#adb6b6',.105);
   stroke(world(q,0,top),world(q,0,height+.49),'#778688',.085);
  }else stroke(world(q,side,0),world(q,side,Math.max(0,height-(obj.kind==='signal'?.55:.25))),'#aeb8b8',.09);
  if(obj.kind==='signal'){
   // Coplanar shell and lamps must be one scene item. Independently averaged
   // depths differ by roundoff on rotated routes and can paint the shell last.
   const parts=[];signalParts=parts;
   const aspect=obj.aspect||'red',slots=4,top=height+.5,bottom=height-.55;
   polygon([world(q,side-.22,bottom),world(q,side+.22,bottom),world(q,side+.22,top),world(q,side-.22,top)],'#182528');
   const lamps=aspect==='red'?['#ff3434',null,null,null]:aspect==='yellow'?[null,'#ffdf36',null,null]:aspect==='double_yellow'?[null,'#ffdf36',null,'#ffdf36']:aspect==='green'?[null,null,'#57ff80',null]:aspect==='yellow_green'?[null,'#ffdf36','#57ff80',null]:aspect==='white'?[null,null,'#ffffff',null]:[];
   for(let i=0;i<slots;i++){const z=top-.15-i*.25,verts=[];for(let j=0;j<12;j++){const a=j/12*2*Math.PI;verts.push(world(q,side+Math.cos(a)*.10,z+Math.sin(a)*.10));}polygon(verts,lamps[i]||'#344044',null,!!lamps[i],.0001);}
   signalParts=null;if(parts.length)signalHeads.push({type:'signal',parts,depth:cam(world(q,side,height)).z});
  }
  const types={speed_limit:'限速',kilometer:'km',hectometer:'m',gradient:'‰',stop_position:'停車',whistle:'鳴笛',station_boundary:'站界',construction:'施工'};
  const text=obj.kind==='signal'?obj.name:obj.type==='speed_warning'?'預告 '+(obj.value??''):
   obj.type==='speed_release'?String(obj.value??''):((['speed_limit','kilometer','hectometer','gradient'].includes(obj.type)?String(obj.value??'')+' ':'')+(types[obj.type]||obj.name));
  const readable=objectLabelVisible(obj,state,q,eye);
  if(obj.kind==='signal'){
   const p=cam(world(q,side,height+(mounted?.96:.75)));
   if(mounted){
    // Keep track labels apart in the distance and never cover a lamp.
    const label=obj.track_label||obj.track_id;
    if(p.z>1&&readable&&p.z<Math.min(185,f*.18)){
     // Keep a small screen-space gap to the physical signal housing.
     p.y+=7*p.z/f;
     labels.push({p,text:label,color:obj.on_path&&!obj.reserved_for?'#73ffdd':'#e0e9f2',depth:p.z,wayside:true,centered:true});
    }
   }else if(p.z>1&&readable)labels.push({p,text,color:'#bfffd2',depth:p.z,wayside:true});
  }else{
   polygon([world(q,side-.38,height-.25),world(q,side+.38,height-.25),world(q,side+.38,height+.25),world(q,side-.38,height+.25)],obj.type==='construction'?'#ffcf55':obj.type==='speed_warning'?'#ffe7a8':'#ffffff',readable?text:null);
  }
 }
 waysidePaint=false;
 // The depth buffer resolves opaque surfaces. Only the Canvas painter needs a
 // global ordering. WebGL sorts the smaller transparent label pass itself.
 // Reserve room for close rail IDs first. Omit a distant caption when
 // two labels would overlap, never hide the physical heads or their lamps.
 if(labels.some(row=>row.centered)){
  const boxes=[];
  labels.sort((a,b)=>Number(!!b.centered)-Number(!!a.centered)||a.depth-b.depth);
  let kept=0;
  for(const label of labels){
   let [x,y]=project(label.p);
   const width=Math.min(220,label.text.length*(label.centered?9:13)+10);
   if(label.centered){
    if(x<0||x>w||y<0||y>h)continue;
    const adjusted=clamp(x,width/2+2,w-width/2-2);
    label.p.x+=(adjusted-x)*label.p.z/f;
    x=adjusted;
   }
   if(label.centered)label.labelWidth=width;
   const l=x-(label.centered?width/2:3),r=l+width;
   if(boxes.some(b=>l<b.r+3&&r>b.l-3&&Math.abs(y-b.y)<21))continue;
   boxes.push({l,r,y});labels[kept++]=label;
  }
  labels.length=kept;
 }
 const items=faces.concat(lines,labels,signalHeads);
 const sortPaint=()=>items.sort((a,b)=>(Number(b.backdrop||false)-Number(a.backdrop||false))||b.depth-a.depth||(a.trackLayer||0)-(b.trackLayer||0));
 c.save();c.beginPath();c.rect(0,0,w,h);c.clip();
 function paintFace(item){
   const color=tint(item.color,item.depth,item.glow?.45:item.wayside?.75:1,item.glow);c.fillStyle=color;c.beginPath();item.vs.forEach((v,i)=>{const p=project(v);i?c.lineTo(...p):c.moveTo(...p)});c.closePath();c.fill();c.strokeStyle=color;c.lineWidth=.65;c.stroke();
   // Paint text in the board's local coordinates under the face's own clip.
   // Face and lettering share one sorted item, so other scenery can occlude both.
   if(item.text&&item.board.every(v=>v.z>.15)){
    let [bl,br,tr,tl]=item.board.map(project);
    if(tr[0]<tl[0])[bl,br,tr,tl]=[br,bl,tl,tr];
    if(Math.hypot(bl[0]-tl[0],bl[1]-tl[1])>=2){
     c.save();c.clip();c.transform((tr[0]-tl[0])/320,(tr[1]-tl[1])/320,(bl[0]-tl[0])/210,(bl[1]-tl[1])/210,tl[0],tl[1]);
     c.fillStyle=tint('#000000',item.depth,item.wayside?.6:1);c.font='bold 84px "Microsoft JhengHei", sans-serif';c.textAlign='center';c.textBaseline='middle';c.fillText(item.text,160,105,288);c.restore();
    }
   }
 }
 const gpu=options.backend!=='canvas'&&root.RailWebGL?.draw(c,w,h,items,{f,horizon,tint,tintRGB,power:options.power,antialias:options.antialias});
 if(!gpu)sortPaint();
 for(const item of (gpu?[]:items)){
  if(item.type==='face')paintFace(item);
  else if(item.type==='signal')for(const part of item.parts)paintFace(part);
  else if(item.type==='line'){
   c.strokeStyle=tint(item.color,item.depth,item.wayside?.75:1);c.lineWidth=clamp(f*item.width/Math.max(1,item.depth),.5,14);c.beginPath();c.moveTo(...project(item.a));c.lineTo(...project(item.b));c.stroke();
  }else{
   const p=project(item.p);if(item.centered){
    c.font='bold 12px sans-serif';c.fillStyle=tint('#192f38',item.depth,.75);c.fillRect(p[0]-item.labelWidth/2,p[1]-14,item.labelWidth,20);
    c.fillStyle=item.color;c.textAlign='center';c.fillText(item.text,p[0],p[1],item.labelWidth-6);c.textAlign='left';continue;
   }c.font=`${clamp(f*.22/item.depth,9,22)}px sans-serif`;c.fillStyle=tint('#244047',item.depth,item.wayside?.75:1);c.fillRect(p[0]-3,p[1]-14,Math.min(220,item.text.length*13+8),20);c.fillStyle=tint(item.color,item.depth,item.wayside?.6:1,true);c.fillText(item.text,p[0],p[1],215);
  }
 }
 c.restore();
 const lampFaces=signalHeads.reduce((n,head)=>n+head.parts.length,0);
 return {backend:gpu?'webgl':'canvas',faces:faces.length+lampFaces,primitives:items.length-signalHeads.length+lampFaces,cells:cuts.length-1,shade:scene.shade(state.s),kind:scene.tunnelAt(state.s)?.kind||'open'};
}
const api={create,draw,sides,platformEdges,carBody};if(typeof module!=='undefined')module.exports=api;root.RailScenery=api;
})(typeof window==='undefined'?globalThis:window);
