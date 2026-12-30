'use strict';
const assert=require('node:assert/strict'),L=require('../static/station_layout.js'),Scene=require('../static/scenery.js');
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,`${a} != ${b}`);
const cfg=L.ensure(L.preset('double_island'));
cfg.stopping_tracks={forward:['T0','T1','T2'],backward:['T0','T1','T2']};
cfg.active_tracks={forward:'random',backward:'random'};cfg.resolved_tracks={forward:'T2',backward:'T1'};
cfg.mainline_connections={enabled:true,start_track:'T0',end_track:'T2',branch_tracks:[],transition_m:160};
const st={name:'隨機銜接站',center:1200,platform:240,station_scene:cfg};
assert.equal(L.activeTrack(cfg).id,'T2');assert.equal(L.activeTrack(cfg,'backward').id,'T1');
assert.deepEqual(new Set(L.connectedTrackIds(cfg)),new Set(['T0','T1','T2']));
for(const dir of ['forward','backward']){
 const frame=L.connectionFrame(st,dir),sign=dir==='backward'?-1:1;
 for(const id of ['T0','T1','T2']){
  const t=L.allTracks(cfg).find(t=>t.id===id);
  near(L.railPosition(st,id,1200,dir).offset,t.offset_m*sign);
  for(const s of [frame.start-frame.before,frame.end+frame.after])near(L.railPosition(st,id,s,dir).offset,0);
  // Inner throat meets the designated endpoint rail, with independent reverse-end mapping.
  near(L.railPosition(st,id,frame.start-frame.before/2,dir).offset,(dir==='forward'?0:10.8)*sign);
  near(L.railPosition(st,id,frame.end+frame.after/2,dir).offset,(dir==='forward'?10.8:0)*sign);
  near(L.railPosition(st,id,frame.start-.0001,dir).offset,L.railPosition(st,id,frame.start,dir).offset);
 }
}
const points=[];for(let s=0;s<=3000;s+=10)points.push({s,x:0,y:s,z:0,h:0,ground:0,mode:'ground'});
for(const dir of ['forward','backward']){
 const scene=Scene.create(points,[st],{direction:dir});
 near(scene.sample(1200).x,10.8);near(scene.sample(1200).z,0);
 near(scene.sample(800).x,0);near(scene.sample(1600).x,0);
 near(scene.sample(1200).path_h,0);
 assert.ok(Math.abs(scene.sample(1020).path_h)>.001,'camera follows the approach branch');
 assert.ok(scene.trackStationAt(1000));assert.equal(scene.trackStationAt(800),null);
}
const upper=L.ensure(L.preset('stacked_side'));upper.active_tracks.forward='T1';upper.stopping_tracks.forward=['T1'];
const station={...st,station_scene:upper},scene=Scene.create(points,[station]);
near(scene.sample(1200).z,6);near(scene.sample(800).z,0);near(scene.sample(1600).z,0);
const shifted=L.copy(cfg);shifted.platforms[0].length_m=400;shifted.platforms[0].center_shift_m=200;
const frame=L.connectionFrame({...st,station_scene:shifted});assert.equal(frame.end,1600);
near(L.railPosition({...st,station_scene:shifted},'T2',1599).offset,10.8);
const close=Scene.create(points,[st,{...st,center:1600}]);assert.ok(close.platforms[0]._trackEnd<=close.platforms[1]._trackStart);
function canvas(){return new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});}
for(const direction of ['forward','backward'])for(const mode of ['ground','underground'])for(const choice of ['T0','T1','T2']){
 const c=L.copy(cfg);c.resolved_tracks={[direction]:choice};
 const scene=Scene.create(points.map(p=>({...p,mode,z:mode==='underground'?-10:0})),[{...st,station_scene:c}],{direction});
 for(const s of [900,1020,1180,1350,1450]){
  const result=Scene.draw(canvas(),960,540,scene,{s,train:{length:160}},{quality:'balanced'});
  assert.ok(result.faces>20);assert.ok(Number.isFinite(scene.sample(s).x));
 }
}
const sync={station_scene:L.copy(cfg)};L.syncSides(sync);assert.equal(sync.platform_side_forward,'random');
L.fromLegacy(sync,'backward','random');assert.equal(sync.station_scene.active_tracks.backward,'random');assert.equal(sync.station_scene.link_sides,true);
console.log('PASS random rail resolution, independent endpoints, reverse mapping, return to mainline, shifted decks, upper-floor transitions and 60 Canvas views');
