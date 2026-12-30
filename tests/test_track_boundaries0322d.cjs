'use strict';
const assert=require('node:assert/strict'),G=require('../static/geometry.js'),L=require('../static/station_layout.js'),N=require('../static/track_network.js'),S=require('../static/scenery.js'),P=require('../static/track_plan.js');
const near=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);
const cfg=L.ensure(L.preset('island'));cfg.mainline_connections.transition_m=600;cfg.mainline_connections.track_links={T0:{start:'L1',end:'L1'},T1:{start:'L2',end:'L2'}};
// The supplied Bannan segments 29-32: a short 3-track pocket inside the next
// station's former 600m two-track connection envelope.
const route=require('../routes/example/軌道與銜接/兩線三線中央儲車軌.json');
const points=G.profile(route),plan=P.build(route,points,{length:141}),f=plan.scene,n=f.network,length=n.length;
const reverseStations=route.stations.map(st=>({...st,center:length-st.center})),back=S.create(points,reverseStations,{route,direction:'backward'}),region=n.regions[0];
assert.equal(region.first,1);assert.equal(region.last,2);assert.equal(f.boundaryCrossovers.length,4);
assert.equal(n.railsAt((region.start+region.end)/2).length,3);
assert.equal(f.trackStationAt((region.start+region.end)/2),null,'a two-track station throat cannot cover the three-track pocket');
assert.ok(f.platforms.find(st=>st.name==='亞東醫院重現')._trackStart>=region.end);
for(const side of ['start','end'])assert.deepEqual(new Set(f.boundaryCrossovers.filter(c=>c.side===side).map(c=>c.service)),new Set(['forward','backward']));
for(const c of f.boundaryCrossovers){
 const reversed=back.boundaryCrossovers.find(x=>x.key===c.key);assert.ok(reversed);
 for(const s of [c.start,c.start+(c.end-c.start)*.25,(c.start+c.end)/2,c.end]){const a=f.crossoverPosition(c,s),b=back.crossoverPosition(reversed,length-s);near(a.offset,-b.offset);near(a.level,b.level);}
 const start=f.crossoverPosition(c,c.start),end=f.crossoverPosition(c,c.end);
 if(c.side==='start'){near(end.offset,0);assert.ok(Math.abs(start.offset)>2);}
 else{near(start.offset,0);assert.ok(Math.abs(end.offset)>2);}
}
for(const scene of [f,back])for(const w of scene.network.windows)for(let s=w.start+.001;s<w.end;s+=.5){
 const rails=scene.network.railsAt(s),drive=scene.network.drivingOffset(s);assert.ok(rails.some(t=>Math.abs(t.offset-drive)<1e-7),'selected directional main must be an existing drawn rail, not a third curve');
 assert.equal(new Set(rails.map(t=>t.offset.toFixed(7))).size,rails.length,'no clamped duplicate rails at two/three-track boundaries');
 for(const t of rails)if(t.pair){const a=scene.network.railPosition(t,s-.0001),b=scene.network.railPosition(t,s+.0001);near(a.offset,b.offset,1e-4);}
}
const edit=structuredClone(route),first=f.boundaryCrossovers.find(c=>c.side==='start'&&c.service==='forward'),last=f.boundaryCrossovers.find(c=>c.side==='end'&&c.service==='backward');
edit.track_boundary_overrides={[first.key]:{disabled:false,s:region.start+5,length_m:60,from_track:'L1',to_track:'L2',double:true},[last.key]:{disabled:true}};
assert.deepEqual(N.issues(edit),[]);
for(let i=0;i<3;i++){const r=JSON.parse(JSON.stringify(edit)),scene=S.create(points,r.stations,{route:r});assert.equal(scene.boundaryCrossovers.length,3);assert.equal(scene.deletedBoundaryCrossovers.length,1);const x=scene.boundaryCrossovers.find(c=>c.key===first.key);assert.equal(x.s,region.start+5);assert.equal(x.double,true);}
const invalid=structuredClone(edit);invalid.track_boundary_overrides[first.key].length_m=5000;assert.ok(N.issues(invalid).length);assert.throws(()=>S.create(points,invalid.stations,{route:invalid}));
const editable=P.build(invalid,points,{length:141});assert.ok(editable.scene.boundaryCrossovers.some(c=>c.key===first.key&&c.invalid),'invalid edited links remain available to repair in the list');
const prefixed=G.prepend(edit,100);near(prefixed.track_boundary_overrides[first.key].s,region.start+105);assert.equal(N.create(prefixed).boundaryCrossovers.find(c=>c.key===first.key).key,first.key);
const disabled=structuredClone(route);disabled.segments[1].track_layout.forward_track='L1';disabled.segments[2].track_layout.forward_track='L1';assert.equal(N.create(disabled).boundaryCrossovers.length,0,'two distinct directional mains are required');
const canvas=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});let planCalls=0,cabCalls=0;
const pc=plan.scene.crossoverPosition;plan.scene.crossoverPosition=(...a)=>{planCalls++;return pc(...a);};P.render(canvas(),plan,p=>({x:p.x,y:p.y}));assert.ok(planCalls>30);
const cc=f.crossoverPosition;f.crossoverPosition=(...a)=>{cabCalls++;return cc(...a);};
for(const scene of [f,back])for(const mode of ['ground','underground','elevated'])for(const s of [region.start-80,region.start+40,(region.start+region.end)/2,region.end-40]){const actual=S.create(points.map(p=>({...p,mode})),scene===f?route.stations:reverseStations,{route,direction:scene.network.direction});const result=S.draw(canvas(),960,540,actual,{s,train:{length:141},service_direction:scene.network.direction},{quality:'balanced'});assert.ok(result.faces>0);}
S.draw(canvas(),960,540,f,{s:region.start-80,train:{length:141}},{quality:'high'});assert.ok(cabCalls>30);
console.log('PASS actual short-pocket station overlap regression, four editable boundary links, correct directional rail identity, continuous pair handles, reverse geometry, JSON/deletion/repair/prepend and map/cab rendering');
