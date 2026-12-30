'use strict';
const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),G=require('../static/geometry.js');
const S=require(process.env.SCENERY_MODULE||'../static/scenery.js');
const fixture=require('./fixtures/nangang_l2_departure0323c.json');
const copy=()=>structuredClone(fixture),near=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<(typeof tol==='number'?tol:1e-6),typeof tol==='string'?tol:`${a} != ${b}`);
const create=(route,direction='forward')=>S.create(G.profile(route),route.stations.map(st=>({...st,center:direction==='backward'?3000-st.center:st.center})),{route,direction});
const route=copy(),scene=create(route),st=scene.platforms[0],row=scene.crossovers.find(c=>c.from_track==='L2');
assert.equal(st._activeId,'T2');near(st._trackEnd,827.4155);assert.equal(scene.autoCrossovers.length,0);
// Reproduce the reported jump immediately beyond the real Nangang throat.
for(const s of [st._trackEnd-.001,st._trackEnd,st._trackEnd+.001,900,1034.4])near(scene.drivingPosition(s).offset,2.25);
for(let s=row.start;s<=row.end;s+=.5){const p=scene.drivingPosition(s),drawn=scene.crossoverPosition(row,s);near(p.offset,drawn.offset);near(p.level,drawn.level);}
for(const s of [1184.4,1300,2999])near(scene.drivingPosition(s).offset,-2.25);
for(const s of [st._trackEnd,row.start,row.end]){
 near(scene.drivingPosition(s-.0001).offset,scene.drivingPosition(s+.0001).offset,1e-5);
 const a=scene.sample(s-.0001),b=scene.sample(s+.0001);assert.ok(Math.hypot(a.x-b.x,a.y-b.y)<.001);near(a.path_h,b.path_h,1e-5);
}
// Sampling/rebuilding must never depend on a frame counter or previous s.
for(const s of [1250,850,1109.4,scene.first,1184.4,900])near(scene.drivingPosition(s).offset,create(copy()).drivingPosition(s).offset);
assert.deepEqual(route,fixture,'planning never changes authored JSON or restores deleted automatic links');
const onMain=copy();onMain.stations[0].station_scene.resolved_tracks.forward='T1';const mainScene=create(onMain);
for(const s of [850,900,1050,1100,1250])near(mainScene.drivingPosition(s).offset,-2.25,'a train already on the main must not take an unnecessary turnout');
for(const mode of ['deleted','wrong-way','wrong-double']){
 const r=copy();r.track_crossovers=r.track_crossovers.filter(c=>c.from_track==='L1');
 if(mode!=='deleted'){const c=structuredClone(row);c.s=1034.4;c.from_track='L1';c.to_track='L2';c.double=mode==='wrong-double';r.track_crossovers=[c];}
 const s=create(r);for(const p of [850,1000])near(s.drivingPosition(p).offset,2.25);
 if(mode==='wrong-double'){near(s.drivingPosition(1109.4).offset,0);near(s.drivingPosition(1250).offset,-2.25);}
 else for(const p of [1109.4,1250,2999])near(s.drivingPosition(p).offset,2.25,'no invisible return to the main');
}
// Same physical route in reverse: arrival must use the opposite traversal of
// the authored L2 -> L1 link (its IDs are reversed by the network).
const reverseRoute=copy();reverseRoute.track_layout.backward_track='L1';reverseRoute.stations[0].station_scene.resolved_tracks.backward='T2';const reverse=create(reverseRoute,'backward');
for(const s of [600,827.4155,850,1034.4,1071.9,1109.4,1184.4,1400])near(scene.drivingPosition(s).offset,-reverse.drivingPosition(3000-s).offset);
// A reverse departure from an L1 platform must hold L1 until its valid turnout.
const reverseDeparture=copy();reverseDeparture.stations[0].center=3000-fixture.stations[0].center;reverseDeparture.stations[0].station_scene.resolved_tracks.backward='T1';reverseDeparture.track_crossovers=[{id:'reverse',s:3000-1184.4,length_m:150,from_track:'L2',to_track:'L1'}];const rs=create(reverseDeparture,'backward');
near(rs.drivingPosition(900).offset,2.25);near(rs.drivingPosition(1109.4).offset,0);near(rs.drivingPosition(1300).offset,-2.25);
// Chains are routed by actual connectivity; not limited to one L1/L2 link.
const multi=copy();multi.track_layout={...multi.track_layout,count:3,forward_track:'L1',backward_track:'L3'};multi.stations[0].station_scene.mainline_connections.track_links.T2={start:'L3',end:'L3'};multi.stations[0].station_scene.mainline_connections.crossover_overrides={'start:L1:L3':{disabled:true},'end:L1:L3':{disabled:true}};multi.track_crossovers=[{id:'32',s:1000,length_m:100,from_track:'L3',to_track:'L2'},{id:'21',s:1200,length_m:100,from_track:'L2',to_track:'L1'}];const ms=create(multi);
near(ms.drivingPosition(900).offset,4.5);near(ms.drivingPosition(1150).offset,0);near(ms.drivingPosition(1350).offset,-4.5);
// Leave the wrong-side origin at the first reachable link and stay on the
// directional main until the last usable link into the next selected platform.
const between=copy();between.stations.push({...structuredClone(between.stations[0]),name:'L2 到達站',center:2500});between.track_crossovers.push({id:'early-in',s:1400,length_m:100,from_track:'L1',to_track:'L2'},{id:'late-in',s:1750,length_m:100,from_track:'L1',to_track:'L2'});const bs=create(between);
near(bs.drivingPosition(1300).offset,-2.25);near(bs.drivingPosition(1550).offset,-2.25);near(bs.drivingPosition(1800).offset,0);near(bs.drivingPosition(2000).offset,2.25);
for(const p of [bs.platforms[1]._trackStart,bs.platforms[1]._trackEnd])near(bs.drivingPosition(p-.0001).offset,bs.drivingPosition(p+.0001).offset,1e-5);
// Retain the directional main's existing section transitions after the switch.
const shifted=copy();shifted.segments=[{length:2000},{length:1000,track_layout:{shift_m:9}}];const ss=create(shifted);
for(const s of [1950,2000,2050,2200])near(ss.drivingPosition(s).offset,ss.network.drivingOffset(s));
// Keep existing generated station links authoritative when they are enabled.
const automatic=copy();delete automatic.stations[0].station_scene.mainline_connections.crossover_overrides;const as=create(automatic);
assert.ok(as.autoCrossovers.length);for(const s of [850,1000,1109.4,1250])near(as.drivingPosition(s).offset,-2.25);
const canvas=()=>new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});let views=0;
for(const sc of [scene,reverse,rs,ms])for(const s of [820,850,1000,1075,1125,1200]){assert.ok(S.draw(canvas(),960,540,sc,{s,train:{length:304}},{quality:'balanced'}).faces>0);views++;}
console.log(`PASS real Nangang L2 exit, exact manual crossover geometry, continuous cab position/tangent, deterministic seek, mainline preference, deleted/wrong-way/double links, reverse arrival/departure, three-rail chains, section transitions, automatic links and ${views} Canvas views`);
