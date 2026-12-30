'use strict';
const assert=require('node:assert/strict'),G=require('../static/geometry.js'),L=require('../static/station_layout.js'),N=require('../static/track_network.js'),S=require('../static/scenery.js');
const base=count=>({lat:25,lon:121,heading:0,terrain:[[0,0],[4000,0]],segments:[{id:'a',length:4000,radius:600,mode:'underground',offset:-10}],track_layout:{count,spacing_m:4.5,forward_track:'L1',backward_track:count>1?'L2':'L1',reference_track:'center',shift_m:0,transition_m:120,auto_station_crossovers:true}});
let frames=0;
for(const count of [1,2,3,6,16,64])for(const direction of ['forward','backward']){
 const route=base(count),cfg=L.preset('double_island');cfg.style='enclosed';cfg.mainline_connections={enabled:true,transition_m:300,track_links:Object.fromEntries(L.allTracks(cfg).map(t=>[t.id,{start:'auto',end:'auto'}]))};
 const stations=[{name:'Station',center:direction==='backward'?3200:800,platform:240,station_scene:cfg}],scene=S.create(G.profile(route),stations,{route,direction});
 for(const s of [400,680,740,800,920,1000,1200]){const e=scene.crossSection(s);for(const rail of e.rails){assert.ok(rail.offset-3.4>=e.left-1e-8);assert.ok(rail.offset+3.4<=e.right+1e-8);assert.ok(rail.level-.4>=e.bottom-1e-8);assert.ok(rail.level+5.7<=e.top+1e-8);}assert.ok([e.left,e.right,e.top,e.bottom].every(Number.isFinite));frames++;}
 const st=scene.platforms[0];for(const deck of st._platformSurfaces){const edges=S.platformEdges(st,deck);assert.equal(edges.boarding.length,2,'both island edges remain open');assert.equal(edges.closed.length,0);}
}
const island={left:-2,right:2,level:0},st={_extraTracks:[{offset:-4.2,level:0},{offset:4.2,level:0}]};assert.deepEqual(S.platformEdges(st,island),{boarding:[-2,2],closed:[]});assert.deepEqual(S.platformEdges({_extraTracks:[{offset:4.2,level:0}]},island),{boarding:[2],closed:[-2]});assert.deepEqual(S.platformEdges({_extraTracks:[{offset:-4.2,level:6},{offset:4.2,level:6}]},island).closed,[-2,2]);
const transition=base(2);transition.segments=[{...transition.segments[0],length:2000},{...transition.segments[0],id:'b',length:2000,track_layout:{...transition.track_layout,count:6,reference_track:'L1',shift_m:8}}];const sc=S.create(G.profile(transition),[],{route:transition});for(let s=1950;s<2050;s+=.5){const a=sc.crossSection(s),b=sc.crossSection(s+.001);assert.ok(Math.abs(a.left-b.left)<.01);assert.ok(Math.abs(a.right-b.right)<.01);}
console.log('PASS',frames,'multi-track envelope samples; both island edges; floor bounds; shifted transition continuity');
