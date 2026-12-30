'use strict';
const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),S=require('../static/scenery.js'),P=require('../static/track_plan.js');
const near=(a,b,tol=1e-7)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);
for(const count of [1,2,3,4,8,64])for(const reference_track of ['center','L1','L'+Math.ceil(count/2),'L'+count])for(const shift_m of [-12.5,0,7.25]){
 const cfg=N.settings({count,reference_track,shift_m}),values=N.ids(cfg).map(id=>N.lateralOffset(cfg,id));
 if(reference_track==='center')near(values.reduce((s,v)=>s+v,0)/count,shift_m);else near(values[+reference_track.slice(1)-1],shift_m);
 for(let i=1;i<values.length;i++)near(values[i]-values[i-1],4.5);
}
assert.deepEqual(['L1','L2','L3'].map(id=>N.lateralOffset(N.settings({count:3,reference_track:'L3'}),id)),[-9,-4.5,0]);
assert.equal(N.settings({count:2},N.settings({count:4,reference_track:'L4',shift_m:3})).reference_track,'L2');
for(const raw of [{reference_track:'L4',count:3},{reference_track:'middle'},{reference_track:null},{shift_m:1001},{shift_m:-1001},{shift_m:NaN},{shift_m:true}])assert.throws(()=>N.settings(raw));
const route={segments:[{length:1000},{length:1000,track_layout:{reference_track:'L3',shift_m:2.5}},{length:1000,track_layout:{shift_m:-8.5}}],track_layout:{count:3,forward_track:'L3',backward_track:'L1'},stations:[],track_crossovers:[{id:'X',s:980,length_m:40,from_track:'L1',to_track:'L3'}]},f=N.create(route),r=N.create(route,'backward');
assert.equal(f.windows.length,2,'a position-only change creates a transition even with identical track counts');
for(let s=0;s<=3000;s+=2.5){for(const id of ['L1','L2','L3'])near(f.railOffset(id,s),-r.railOffset(id,3000-s));const rails=f.railsAt(s);near(rails[1].offset-rails[0].offset,4.5);near(rails[2].offset-rails[1].offset,4.5);assert.ok(rails.some(t=>Math.abs(t.offset-f.drivingOffset(s))<1e-7));}
for(const w of f.windows){
 for(const id of ['L1','L2','L3'])for(const s of [w.start,w.end]){
  const e=.001,a=f.railOffset(id,s-e),b=f.railOffset(id,s),c=f.railOffset(id,s+e);near(a,c,1e-6);near((c-a)/(2*e),0,1e-6);near((c-2*b+a)/(e*e),0,1e-4);
 }
 near(f.railOffset('L2',(w.start+w.end)/2),(f.railOffset('L2',w.start)+f.railOffset('L2',w.end))/2);
}
const equivalent={segments:[{length:1000},{length:1000,track_layout:{reference_track:'L2'}}],track_layout:{count:3}};assert.equal(N.create(equivalent).windows.length,0,'equivalent zero positions need no artificial transition');
const points=Array.from({length:601},(_,i)=>({s:i*5,x:0,y:i*5,z:0,h:0,radius:0,ground:0,mode:'ground'})),scene=S.create(points,[],{route}),reverse=S.create(points,[],{route,direction:'backward'});
for(const c of scene.crossovers)for(const [s,id] of [[c.start,c.from_track],[c.end,c.to_track]])near(scene.crossoverPosition(c,s).offset,scene.physicalRailPosition(id,s).offset);
for(let s=930;s<=1070;s+=.5){const q=scene.sample(s);near(q.x,f.drivingOffset(s));assert.ok(Number.isFinite(q.path_h));near(reverse.sample(3000-s).x,r.drivingOffset(3000-s));}
const cfg=L.ensure(L.preset('island'));cfg.mainline_connections.transition_m=600;cfg.mainline_connections.track_links={T0:{start:'L1',end:'L1'},T1:{start:'L3',end:'L3'}};
const stationRoute={...route,stations:[{name:'位移邊界旁車站',center:1400,platform:240,station_scene:cfg}],track_crossovers:[]},stationScene=S.create(points,stationRoute.stations,{route:stationRoute});
assert.ok(stationScene.platforms[0]._trackStart>=1060);assert.equal(stationScene.trackStationAt(1020),null,'position boundaries are not overwritten by a station throat');
for(const t of stationScene.platforms[0]._connectionFrame.rails)for(const s of [stationScene.platforms[0]._trackStart,stationScene.platforms[0]._trackEnd])assert.ok(Number.isFinite(L.railPosition(stationScene.platforms[0],t.id,s,'forward',stationScene.platforms[0]._connectionFrame).offset));
const pocket=structuredClone(require('../routes/example/軌道與銜接/兩線三線中央儲車軌.json'));pocket.track_layout.reference_track='L2';for(const seg of pocket.segments.filter(s=>s.track_layout))seg.track_layout.reference_track='L3';
const net=N.create(pocket);assert.equal(net.boundaryCrossovers.length,4);for(let s=650;s<=1160;s++)near(net.drivingOffset(s),0);
const canvas=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});
const plan=P.build(route,points,{length:141});let calls=0;const position=plan.scene.network.railPosition;plan.scene.network.railPosition=(...a)=>{calls++;return position(...a);};P.render(canvas(),plan,p=>({x:p.x*3,y:p.y}));assert.ok(calls>100);
let views=0;for(const direction of ['forward','backward'])for(const mode of ['ground','underground','elevated'])for(const s of [800,960,1000,1040,1800,1980]){const actual=S.create(points.map(p=>({...p,mode})),[],{route,direction});assert.ok(S.draw(canvas(),960,540,actual,{s,train:{length:141},service_direction:direction},{quality:'balanced'}).faces>0);views++;}
const wideRoute={...route,track_layout:{count:64,spacing_m:15,reference_track:'L64',shift_m:-1000},segments:[{length:3000}],track_crossovers:[]},widePlan=P.build(wideRoute,points,{length:141}),wideStats=P.render(canvas(),widePlan,p=>({x:p.x+1945,y:p.y}),{bounds:{left:-1950,right:-1930,bottom:0,top:1000}});assert.ok(wideStats.lines>0,'the actual map must not cull tracks shifted far away from the original centerline');
console.log('PASS centered defaults, any zero rail, numeric shifts, inheritance/validation, position-only C2 transitions, reverse identity, cab heading, station clipping, aligned storage tracks, map resolver and '+views+' Canvas views');
