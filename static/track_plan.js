/* A plan view of the exact same absolute-offset station and track graph as scenery. */
(function(root){
'use strict';
function build(route,points,train={},options={}){
 const length=Number(train.length)||141,margin=Number(route.door_margins?.simple??20);
 const stations=[...(route.start_station?[route.start_station]:[]),...(route.stations||[])].map((st,i)=>({...st,_routeStation:i-(route.start_station?1:0),platform:Number(st.platform)||length+2*margin,platform_side:st.platform_side_forward==='random'?'right':st.platform_side_forward||'right'}));
 const scene=root.RailScenery.create(points,stations,{route,direction:'forward',strict:false}),sample=options.sample||scene.baseSample;
 const cuts=new Set(points.map(p=>p.s));
 for(const section of scene.network?.sections||[])for(const s of [section.start,section.end])cuts.add(s);
 for(const window of scene.network?.windows||[])for(const s of [window.start,window.end])cuts.add(s);
 for(const region of scene.network?.regions||[]){for(const c of region.rows){const start=scene.network.direction==='backward'?scene.last-c.s-c.length_m:c.s,end=start+c.length_m;cuts.add(start);cuts.add(end);}}
 for(const c of scene.crossovers||[])for(let i=0;i<=16;i++)cuts.add(c.start+(c.end-c.start)*i/16);
 for(const st of scene.platforms){cuts.add(st.start);cuts.add(st.end);for(const p of st._platformSurfaces){cuts.add(p.start);cuts.add(p.end);}if(st._connectionFrame){const f=st._connectionFrame;for(let i=0;i<=16;i++){cuts.add(f.start-f.before*i/16);cuts.add(f.end+f.after*i/16);}cuts.add(f.start-f.before*.65);cuts.add(f.end+f.after*.65);}}
 const ordered=[...cuts].filter(s=>s>=scene.first&&s<=scene.last).sort((a,b)=>a-b),samples=ordered.map(sample),cells=[];
 for(let i=0;i<ordered.length-1;i++){if(ordered[i+1]-ordered[i]<1e-7)continue;const a=samples[i],b=samples[i+1];cells.push({start:ordered[i],end:ordered[i+1],left:Math.min(a.x,b.x),right:Math.max(a.x,b.x),bottom:Math.min(a.y,b.y),top:Math.max(a.y,b.y)});}
 const world=(s,offset=0,level=0)=>{const q=sample(s);return {...q,x:q.x+Math.cos(q.h)*offset,y:q.y-Math.sin(q.h)*offset,z:q.z+level};};
 return {scene,cells,world,route,train};
}
function render(c,model,project,options={}){
 const {scene,world}=model,L=root.RailStationLayout,paths=new Map(),bounds=options.bounds,pad=Math.max(1200,...(scene.network?.sections||[]).map(cfg=>Math.max(Math.abs(root.RailTrackNetwork.lateralOffset(cfg,'L1')),Math.abs(root.RailTrackNetwork.lateralOffset(cfg,'L'+cfg.count)))+200));let lineCount=0,platformCount=0;
 const add=(kind,a,b)=>{if(!paths.has(kind))paths.set(kind,[]);paths.get(kind).push([project(a),project(b)]);lineCount++;};
 const rail=(kind,start,end,position)=>{const a=position(start),b=position(end),middle=(start+end)/2,p=project(world(middle,0)),q=project(world(middle,1)),detail=Math.hypot(p.x-q.x,p.y-q.y)>2;for(const edge of (detail?[-.72,.72]:[0]))add(kind,world(start,a.offset+edge,a.level),world(end,b.offset+edge,b.level));};
 c.save();
 for(const cell of model.cells){if(bounds&&(cell.right<bounds.left-pad||cell.left>bounds.right+pad||cell.top<bounds.bottom-pad||cell.bottom>bounds.top+pad))continue;
  const a=cell.start,b=cell.end,mid=(a+b)/2,st=scene.trackStationAt(mid);
  if(st){const f=st._connectionFrame;for(const t of f.rails){if((mid<st.start||mid>st.end)&&!st._connectedIds.includes(t.id)&&!L.disconnectedAt(st,t.id,mid,'forward',f))continue;rail(t.level_m?'upper':'station',a,b,s=>L.railPosition(st,t.id,s,'forward',f));}}
  else if(scene.network?.enabled){for(const t of scene.network.railsAt(mid))rail('main',a,b,s=>scene.network.railPosition(t,s));if(scene.network.transitionAt(mid)&&!scene.mainTransferAt(mid))rail('connection',a,b,s=>({offset:scene.network.drivingOffset(s),level:0}));}
  else rail('main',a,b,()=>({offset:0,level:0}));
  if(!st){const visibleStation=scene.stationAt(mid);if(visibleStation?.station_scene)for(const t of L.allTracks(visibleStation.station_scene))rail(t.level_m?'upper':'station',a,b,()=>({offset:t.offset_m,level:t.level_m}));}
  for(const item of scene.networkExtras(mid)){if(item.kind==='line')continue;rail(item.kind==='bypass'?'main':'connection',a,b,s=>scene.networkExtraPosition(item,s));}
  for(const cross of scene.crossoversAt?.(mid)||[])for(const opposite of (cross.double?[false,true]:[false]))rail('crossover',a,b,s=>scene.crossoverPosition(cross,s,opposite));
 
 }
 for(const st of scene.platforms){if(!st.station_scene)continue;const active=L.activeTrack(st.station_scene,'forward',st.stop_enabled!==false);for(const p of st._platformSurfaces){const left=p.left+active.offset_m,right=p.right+active.offset_m,center=world(p.center,(left+right)/2),radius=(p.end-p.start)/2+Math.abs(right-left);if(bounds&&(center.x+radius<bounds.left||center.x-radius>bounds.right||center.y+radius<bounds.bottom||center.y-radius>bounds.top))continue;const start=Math.max(scene.first,p.start),end=Math.min(scene.last,p.end);if(end<=start)continue;const n=Math.max(2,Math.ceil((end-start)/10)),vertices=[];for(let i=0;i<=n;i++)vertices.push(project(world(start+(end-start)*i/n,left)));for(let i=n;i>=0;i--)vertices.push(project(world(start+(end-start)*i/n,right)));c.beginPath();vertices.forEach((v,i)=>i?c.lineTo(v.x,v.y):c.moveTo(v.x,v.y));c.closePath();c.fillStyle=p.level+active.level_m>1?'#b79eca88':'#d1c8a4bb';c.fill();c.strokeStyle='#f5db87';c.lineWidth=1;c.stroke();platformCount++;}}
 const colors={main:'#8bd6e8',station:'#8ae0bd',upper:'#d6b2ff',connection:'#ffc38d',crossover:'#ddadff'};
 for(const [kind,segments] of paths){c.beginPath();for(const [a,b] of segments){c.moveTo(a.x,a.y);c.lineTo(b.x,b.y);}c.strokeStyle=colors[kind];c.lineWidth=kind==='crossover'?1.8:1.3;c.setLineDash?.(kind==='upper'?[5,3]:[]);c.stroke();}c.setLineDash?.([]);
 for(const st of scene.platforms){if(!st.station_scene)continue;const active=L.activeTrack(st.station_scene,'forward',st.stop_enabled!==false),labels=new Map();for(const p of st._platformSurfaces){const offset=(p.left+p.right)/2+active.offset_m,key=p.center+':'+offset;if(!labels.has(key))labels.set(key,{center:p.center,offset,ids:[]});labels.get(key).ids.push(p.id+(p.level+active.level_m?' +'+(p.level+active.level_m)+'m':''));}for(const label of labels.values()){const point=project(world(label.center,label.offset));if(options.width&& (point.x<-200||point.x>options.width+200||point.y<-50||point.y>options.height+50))continue;c.font='11px sans-serif';c.fillStyle='#fff0bd';c.fillText(st.name+' · '+label.ids.join('/'),point.x+5,point.y-6);}}
 c.restore();return {lines:lineCount,platforms:platformCount};
}
const api={build,render};if(typeof module!=='undefined')module.exports=api;root.RailTrackPlan=api;
})(typeof window==='undefined'?globalThis:window);
