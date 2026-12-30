'use strict';
const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),S=require('../static/scenery.js'),G=require('../static/geometry.js');
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,`${a} != ${b}`);
const route={lat:25,lon:121,heading:0,terrain:[[0,0],[4000,0]],stations:[],segments:[{length:2000,radius:0,mode:'ground'},{length:2000,radius:0,mode:'ground',track_layout:{count:4,forward_track:'L3',backward_track:'L4'}}],track_layout:{count:2,spacing_m:4.5,forward_track:'L1',backward_track:'L2',auto_station_crossovers:true,transition_m:120},track_crossovers:[{id:'X1',s:500,length_m:80,from_track:'L1',to_track:'L2',double:true}]};
let n=N.create(route),r=N.create(route,'backward');
assert.equal(n.railsAt(100).length,2);assert.equal(n.railsAt(3000).length,4);
near(n.drivingOffset(100),-2.25);near(r.drivingOffset(3900),-2.25);
near(n.drivingOffset(1940),-2.25);near(n.drivingOffset(2060),2.25);near(n.drivingOffset(2000),0);
for(const s of [1939.999,1940.001,1999.999,2000.001,2059.999,2060.001])assert.ok(Number.isFinite(n.drivingOffset(s)));
for(const s of [500,520,540,560,580])near(n.crossoverOffset(n.crossovers[0],s),-r.crossoverOffset(r.crossovers[0],4000-s));
assert.equal(r.crossovers[0].start,3420);assert.equal(r.crossovers[0].from_track,'L2');
assert.equal(n.crossoversAt(510).length,1);assert.equal(n.crossoversAt(200).length,0);
const prepend=G.prepend(route,100);assert.equal(prepend.track_crossovers[0].s,600);assert.deepEqual(prepend.track_layout,route.track_layout);
const invalid=structuredClone(route);invalid.track_crossovers[0].to_track='L3';assert.ok(N.issues(invalid).length);assert.throws(()=>N.create(invalid));
const points=Array.from({length:801},(_,i)=>({s:i*5,x:0,y:i*5,z:0,ground:0,h:0,mode:'ground'}));
const cfg=L.ensure(L.preset('island'));cfg.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};cfg.active_tracks={forward:'random',backward:'random'};cfg.resolved_tracks={forward:'T1',backward:'T0'};cfg.mainline_connections.start_track='T0';cfg.mainline_connections.end_track='T1';
const st={name:'主線銜接',center:3000,platform:240,station_scene:cfg};
for(const direction of ['forward','backward']){
 const scene=S.create(points,[{...st,center:direction==='backward'?1000:3000}],{route,direction}),station=scene.platforms[0],f=station._connectionFrame;
 assert.equal(station._mainTargets.before.length,2);assert.equal(station._mainTargets.after.length,2);
 near(scene.drivingPosition(station._trackStart).offset,scene.network.drivingOffset(station._trackStart));
 near(scene.drivingPosition(station._trackEnd).offset,scene.network.drivingOffset(station._trackEnd));
 assert.equal(station._bypasses.length,3); // Only the service main has a legacy T path; the opposite main must remain visible.
 const canonical=station._bypasses.map(t=>t.offset*(direction==='backward'?-1:1));assert.ok(canonical[0]<canonical[1],'bypass tracks keep left-to-right identity');
 const surfaces=station._platformSurfaces;for(const t of station._bypasses)for(const p of surfaces)assert.ok(t.offset-L.activeTrack(cfg,direction).offset_m*(direction==='backward'?-1:1)<p.left-2||t.offset-L.activeTrack(cfg,direction).offset_m*(direction==='backward'?-1:1)>p.right+2);
}
function canvas(){return new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});}
let views=0;
for(const count of [1,2,3,4,8])for(const direction of ['forward','backward'])for(const mode of ['ground','underground','elevated']){
 const data=structuredClone(route);delete data.segments[1].track_layout;data.track_layout={...data.track_layout,count,forward_track:'L1',backward_track:'L'+count};data.track_crossovers=count>1?data.track_crossovers:[];
 const scene=S.create(points.map(p=>({...p,mode,z:mode==='underground'?-10:mode==='elevated'?10:0})),[st],{route:data,direction});
 for(const s of [450,2700,2900,3050,3200]){const result=S.draw(canvas(),960,540,scene,{s,train:{length:160},service_direction:direction},{quality:'balanced'});assert.ok(result.faces>20);assert.ok(Number.isFinite(scene.sample(s).path_h));views++;}
}
const many=structuredClone(route);many.track_layout={...many.track_layout,count:64,backward_track:'L64'};delete many.segments[1].track_layout;many.track_crossovers=[];
assert.equal(N.create(many).railsAt(200).length,64);
const old=S.create(points,[]);near(old.sample(200).x,0);assert.equal(old.network,null);
console.log('PASS multitrack counts, directional mains, segment continuity, reverse crossovers, prepend metadata, station end links, bypass order and '+views+' Canvas views');
