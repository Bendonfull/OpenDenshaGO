'use strict';
const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),S=require('../static/scenery.js'),P=require('../static/track_plan.js'),C=require('../static/connection_guidance.js');
const near=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);
const points=Array.from({length:601},(_,i)=>({s:i*10,x:0,y:i*10,z:0,ground:0,h:0,radius:0,mode:'ground'}));
const canvas=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});
let views=0;
for(const count of [3,4,6,8,64])for(const linked of [false,true])for(const direction of ['forward','backward']){
 const cfg=L.ensure(L.preset('side'));cfg.mainline_connections.transition_m=400;
 if(linked)cfg.mainline_connections.track_links={T0:{start:'L1',end:'L1'}};
 const data={segments:[{length:6000}],track_layout:{count,forward_track:'L1',backward_track:'L2'},stations:[{name:'多線站',center:3000,platform:240,station_scene:cfg}]};
 const scene=S.create(points,data.stations,{route:data,direction}),st=scene.platforms[0],f=st._connectionFrame;
 assert.deepEqual(st._bypasses.map(t=>t.id),N.ids({count}).filter(id=>id!==(linked||direction==='forward'?'L1':'L2')),'opposite service main needs a drawn through path too');
 for(const s of [1000,st._trackStart,st.start-200,3000,st.end+200,st._trackEnd,5000]){
  const positions=N.ids({count}).map(id=>scene.physicalRailPosition(id,s));
  assert.equal(new Set(positions.map(p=>p.offset.toFixed(5)+':'+p.level.toFixed(5))).size,count,'every L rail has a distinct physical path');
 }
 for(const s of [2400,2940,3180]){let bypassCalls=0;const resolve=scene.networkExtraPosition;scene.networkExtraPosition=(item,s)=>{if(item.kind==='bypass')bypassCalls++;return resolve(item,s);};S.draw(canvas(),960,540,scene,{s,train:{length:160},service_direction:direction},{quality:'balanced'});assert.ok(bypassCalls>0);scene.networkExtraPosition=resolve;views++;}
 const model=P.build(data,points,{length:160}),seen=new Set(),position=model.scene.networkExtraPosition;model.scene.networkExtraPosition=(item,s)=>{if(item.kind==='bypass')seen.add(item.id);return position(item,s);};
 P.render(canvas(),model,p=>({x:p.x*3+300,y:p.y*.1}));assert.deepEqual([...seen].sort(),N.ids({count}).slice(1).sort(),'actual map draws all bypasses');
}
// A rail used only at one endpoint is still a through line, not a missing slot.
{
 const cfg=L.ensure(L.preset('side'));cfg.mainline_connections.track_links={T0:{start:'L1',end:'L3'}};
 const data={segments:[{length:6000}],track_layout:{count:3,forward_track:'L1',backward_track:'L2'},stations:[{name:'不同端點',center:3000,platform:240,station_scene:cfg}]};
 assert.equal(S.create(points,data.stations,{route:data}).platforms[0]._bypasses.length,3);
}
for(const left of [false,true])for(const shared of [false,true])for(const direction of ['forward','backward']){
 const cfg=L.ensure(L.preset('stacked_side',left?'left':'right')),data={segments:[{length:6000}],track_layout:{count:2,forward_track:'L1',backward_track:'L2'},stations:[{name:'上下疊側',center:3000,platform:240,station_scene:cfg}]};
 cfg.mainline_connections.transition_m=400;cfg.mainline_connections.track_links=shared?{T0:{start:'L1',end:'L1'},T1:{start:'L1',end:'L1'}}:L.nearestLinks(cfg,N.create(data),3000,240);
 if(!shared)for(const end of ['start','end'])assert.notEqual(cfg.mainline_connections.track_links.T0[end],cfg.mainline_connections.track_links.T1[end],'automatic vertical-pair links use separate available mains');
 assert.ok(C.station(data.stations[0],data,{test:{length:160,vmax:80}},'test').length_m>=940,'recommended length includes the separate vertical stage');
 const original=JSON.stringify(data),scene=S.create(points,data.stations,{route:data,direction}),st=scene.platforms[0],f=st._connectionFrame;
 assert.equal(JSON.stringify(data),original,'drawing must preserve saved endpoint choices');
 for(const side of ['before','after'])for(let i=0;i<=100;i++){
  const t=i/100,s=side==='before'?f.start-t*f.before:f.end+t*f.after,a=L.railPosition(st,'T0',s,direction,f),b=L.railPosition(st,'T1',s,direction,f);
  if(t<=.3)near(Math.abs(b.level-a.level),6);
  if(t>=.3&&t<=.65)assert.ok(Math.abs(b.offset-a.offset)>=4.49,'separate horizontally before changing floors');
  if(t>=.65){near(a.level,0);near(b.level,0);}
  if(!shared||t<=.65)assert.ok(Math.hypot(b.offset-a.offset,b.level-a.level)>=4.49,'vertical approaches must not intersect');
  if(t<=.65)for(const item of scene.networkExtras(s)){const p=scene.networkExtraPosition(item,s);for(const rail of [a,b])assert.ok(Math.hypot(p.offset-rail.offset,p.level-rail.level)>=4.49,'through mains stay outside the vertical ramp lanes');}
 }
 const reverse=S.create(points,data.stations,{route:data,direction:direction==='forward'?'backward':'forward'}),rst=reverse.platforms[0];
 for(const id of ['T0','T1'])for(let s=2480;s<=3520;s+=4){const a=L.railPosition(st,id,s,direction,f),b=L.railPosition(rst,id,6000-s,reverse.network.direction,rst._connectionFrame);near(a.offset,-b.offset);near(a.level,b.level);}
 for(const id of ['T0','T1'])for(const s of [f.start-f.before,f.start-f.before*.65,f.start-f.before*.3,f.start,f.end,f.end+f.after*.3,f.end+f.after*.65,f.end+f.after]){
  const a=L.railPosition(st,id,s-.001,direction,f),b=L.railPosition(st,id,s+.001,direction,f);near(a.offset,b.offset,1e-4);near(a.level,b.level,1e-4);
 }
 for(const mode of ['ground','underground','elevated']){const drawScene=S.create(points.map(p=>({...p,mode})),data.stations,{route:data,direction});for(const s of [2480,2700,2940,3180,3400]){const result=S.draw(canvas(),960,540,drawScene,{s,train:{length:160},service_direction:direction},{quality:'balanced'});assert.ok(result.faces>0);views++;}}
}
// Old stacked scenes without per-track metadata also get safe ramps.
for(const withNetwork of [false,true]){
 const cfg=L.ensure(L.preset('stacked_side')),data={segments:[{length:6000}],stations:[{name:'舊版疊側',center:3000,platform:240,station_scene:cfg}]};if(withNetwork)data.track_layout={count:2,forward_track:'L1',backward_track:'L2'};
 const scene=S.create(points,data.stations,{route:data}),st=scene.platforms[0],f=st._connectionFrame;
 for(const t of [.2,.3,.4,.5,.6,.65]){const s=f.start-t*f.before,a=L.railPosition(st,'T0',s,'forward',f),b=L.railPosition(st,'T1',s,'forward',f);assert.ok(Math.hypot(b.offset-a.offset,b.level-a.level)>=4.49);}
}
console.log('PASS all mainline identities in 3/4/6/8/64-track station map and cab, asymmetric endpoints, staged stacked ramps, shared flat merges, reverse symmetry, old JSON and '+views+' Canvas views');
