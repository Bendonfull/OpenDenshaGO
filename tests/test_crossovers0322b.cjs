'use strict';
const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),S=require('../static/scenery.js'),P=require('../static/track_plan.js'),G=require('../static/geometry.js');
const near=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);
const cfg=L.ensure(L.preset('island'));cfg.main_track.offset_m=-24;cfg.tracks[0].offset_m=24;cfg.mainline_connections.transition_m=400;
cfg.mainline_connections.track_links={T0:{start:'L1',end:'L1'},T1:{start:'L4',end:'L4'}};
cfg.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};
const route={lat:25,lon:121,heading:0,segments:[{length:6000,radius:0,mode:'ground'}],terrain:[[0,0],[6000,0]],track_layout:{count:4,spacing_m:12,forward_track:'L1',backward_track:'L4'},stations:[{name:'寬站場',center:3000,platform:240,station_scene:cfg}],track_crossovers:[{id:'wide',s:2710,length_m:120,from_track:'L2',to_track:'L3',double:true},{id:'mapped',s:2710,length_m:120,from_track:'L1',to_track:'L4',double:true}]};
const points=Array.from({length:601},(_,i)=>({s:i*10,x:0,y:i*10,z:0,ground:0,h:0,mode:'ground',radius:0}));
const f=S.create(points,route.stations,{route}),r=S.create(points,route.stations,{route,direction:'backward'});
assert.ok(Math.abs(f.physicalRailPosition('L2',2710).offset-f.network.railOffset('L2',2710))>10,'fixture must reproduce spread bypass tracks');
for(const scene of [f,r])for(const c of scene.network.crossovers)for(const opposite of [false,true]){
 const from=opposite?c.to_track:c.from_track,to=opposite?c.from_track:c.to_track;
 for(const [s,id] of [[c.start,from],[c.end,to]]){const p=scene.crossoverPosition(c,s,opposite),target=scene.physicalRailPosition(id,s);near(p.offset,target.offset);near(p.level,target.level);}
 // C1 endpoint attachment, including rail motion in the throat.
 for(const [s,id,sign] of [[c.start,from,1],[c.end,to,-1]]){const d=.002,a=scene.crossoverPosition(c,s+sign*d,opposite),b=scene.crossoverPosition(c,s,opposite),u=scene.physicalRailPosition(id,s+sign*d),v=scene.physicalRailPosition(id,s);near((a.offset-b.offset)/d,(u.offset-v.offset)/d,1e-5);}
}
for(const c of f.network.crossovers){const reverse=r.network.crossovers.find(x=>x.id===c.id);for(const s of [c.start,c.start+30,c.start+60,c.end])for(const opposite of [false,true])near(f.crossoverPosition(c,s,opposite).offset,-r.crossoverPosition(reverse,6000-s,opposite).offset);}
assert.equal(f.autoCrossovers.length,2);assert.ok(f.autoCrossovers.every(c=>c.double));
const one=structuredClone(route);one.track_layout={count:2,forward_track:'L1',backward_track:'L2'};one.stations[0].station_scene.tracks=[];one.stations[0].station_scene.mainline_connections.track_links={T0:{start:'L1',end:'L1'}};one.stations[0].station_scene.stopping_tracks={forward:['T0'],backward:['T0']};one.track_crossovers=[{id:'branch',s:2520,length_m:100,from_track:'L1',to_track:'L2',double:true}];
const oneScene=S.create(points,one.stations,{route:one}),access=oneScene.autoCrossovers.find(c=>c.side==='before'),manual=oneScene.network.crossovers[0];
assert.ok(access);const attachment=oneScene.physicalRailPosition('L2',manual.end),through=oneScene.platforms[0]._bypasses.find(t=>t.id==='L2');assert.ok(through,'unassigned opposite main remains a separate through rail');near(attachment.offset,oneScene.networkExtraPosition({...through,kind:'bypass',station:oneScene.platforms[0]},manual.end).offset);near(oneScene.crossoverPosition(manual,manual.end).offset,attachment.offset);
const travel=structuredClone(route);travel.stations[0].station_scene.active_tracks.forward='T1';travel.stations[0].station_scene.mainline_connections.crossover_overrides={'start:L1:L4':{disabled:false,s:2400,length_m:200,from_track:'L1',to_track:'L4',double:true}};const travelScene=S.create(points,travel.stations,{route:travel}),moved=travelScene.autoCrossovers.find(c=>c.key==='start:L1:L4');
for(const s of [2400,2410,2500,2590,2600])near(travelScene.drivingPosition(s).offset,travelScene.crossoverPosition(moved,s).offset);
for(const s of [2400,2600])near(travelScene.drivingPosition(s-.0001).offset,travelScene.drivingPosition(s+.0001).offset,1e-5);
for(const c of f.autoCrossovers){const reverse=r.autoCrossovers.find(x=>x.key===c.key);near(c.s,reverse.s);near(c.length_m,reverse.length_m);for(const s of [c.start,(c.start+c.end)/2,c.end])for(const opposite of [false,true])near(f.crossoverPosition(c,s,opposite).offset,-r.crossoverPosition(reverse,6000-s,opposite).offset);}
const edit=structuredClone(route),key=f.autoCrossovers[0].key;
edit.stations[0].station_scene.mainline_connections.crossover_overrides={[key]:{disabled:false,s:2400,length_m:200,from_track:'L2',to_track:'L4',double:false}};
assert.deepEqual(N.issues(edit),[]);const e=S.create(points,edit.stations,{route:edit}),c=e.autoCrossovers.find(x=>x.key===key);assert.equal(c.start,2400);assert.equal(c.end,2600);assert.equal(c.from_track,'L2');assert.equal(c.double,false);
const rev=S.create(points,edit.stations,{route:edit,direction:'backward'}).autoCrossovers.find(x=>x.key===key);assert.equal(rev.start,3400);assert.equal(rev.from_track,'L4');
edit.stations[0].station_scene.mainline_connections.crossover_overrides[key]={disabled:true};
for(let i=0;i<3;i++){const current=S.create(points,edit.stations,{route:JSON.parse(JSON.stringify(edit))});assert.equal(current.autoCrossovers.length,1);assert.ok(!current.crossovers.some(x=>x.auto&&x.key===key));assert.equal(current.deletedAutoCrossovers.length,1);}
edit.stations[0].station_scene.mainline_connections.crossover_overrides[key]={disabled:false,s:2900,length_m:100,from_track:'L1',to_track:'L2',double:false};assert.ok(N.issues(edit).length);assert.throws(()=>S.create(points,edit.stations,{route:edit}));
delete edit.stations[0].station_scene.mainline_connections.crossover_overrides;assert.equal(S.create(points,edit.stations,{route:edit}).autoCrossovers.length,2);
let planCalls=0,driveCalls=0;const plan=P.build(route,points,{length:160}),original=plan.scene.crossoverPosition;plan.scene.crossoverPosition=(...args)=>{planCalls++;return original(...args);};
const ctx=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});P.render(ctx(),plan,p=>({x:p.x*4+400,y:(p.y-2400)*.7}));assert.ok(planCalls>20);
const renderOriginal=f.crossoverPosition;f.crossoverPosition=(...args)=>{driveCalls++;return renderOriginal(...args);};S.draw(ctx(),960,540,f,{s:2480,train:{length:160}},{quality:'high'});assert.ok(driveCalls>20,'cab must use same physical crossover resolver');
for(const radius of [200,-200,1000]){
 const arcPoints=Array.from({length:101},(_,i)=>{const s=i*10,h=3+s/radius;return {s,x:radius*(Math.cos(3)-Math.cos(h)),y:radius*(Math.sin(h)-Math.sin(3)),h,radius,z:0,ground:0,mode:'ground'};});
 const scene=S.create(arcPoints,[],{route:{segments:[{length:1000}],track_layout:{count:2}}});let previous=null;
 for(let s=100;s<200;s+=1/3){const q=scene.sample(s);near(q.x,radius*(Math.cos(3)-Math.cos(3+s/radius))+Math.cos(q.h)*scene.drivingPosition(s).offset);near(q.path_h,q.h,1e-8);if(previous!==null)near(Math.atan2(Math.sin(q.path_h-previous),Math.cos(q.path_h-previous)),1/(3*radius),1e-8);previous=q.path_h;}
}
const wrapped=points.slice(0,3).map((p,i)=>({...p,h:i===0?Math.PI-.02:-Math.PI+(i-1)*.02})),wrap=S.create(wrapped,[],{route:{segments:[{length:20}],track_layout:{count:2}}});assert.ok(Math.abs(wrap.sample(9.999).path_h-wrap.sample(10.001).path_h)>6,'angles may wrap but must preserve orientation');near(Math.atan2(Math.sin(wrap.sample(10.001).path_h-wrap.sample(9.999).path_h),Math.cos(wrap.sample(10.001).path_h-wrap.sample(9.999).path_h)),.000004,1e-6);
const prep=structuredClone(route);prep.stations[0].station_scene.mainline_connections.crossover_overrides={[key]:{disabled:false,s:2400,length_m:200,from_track:'L1',to_track:'L2',double:true}};assert.equal(G.prepend(prep,100).stations[0].station_scene.mainline_connections.crossover_overrides[key].s,2500);
console.log('PASS wide bypass and mapped rail endpoints/tangents, both X diagonals, reverse physical identity, editable/deletable automatic links, shared plan/cab geometry and continuous curved cab heading/position');
