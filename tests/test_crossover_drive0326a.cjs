'use strict';
const assert=require('node:assert/strict');
const N=require('../static/track_network.js');
const L=require('../static/station_layout.js');
const S=require(process.env.SCENERY_MODULE||'../static/scenery.js');
const P=require('../static/track_plan.js');

const length=3000;
const points=Array.from({length:301},(_,i)=>({s:i*10,x:0,y:i*10,z:0,ground:0,h:0,radius:0,mode:'ground'}));
function station(center,track){
 const scene=L.ensure(L.preset('island'));
 scene.mainline_connections={enabled:true,transition_m:400,start_track:'T0',end_track:'T0',branch_tracks:[],
  track_links:{T0:{start:'L1',end:'L1'},T1:{start:'L2',end:'L2'}}};
 scene.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};
 scene.active_tracks={forward:track,backward:track};
 return {name:track+' 月台 '+center,center,platform:200,station_scene:scene};
}
const tracks={count:2,forward_track:'L1',backward_track:'L1',spacing_m:5,auto_station_crossovers:false};
const crossing=(id,s,length_m,from_track,to_track,double=false)=>({id,s,length_m,from_track,to_track,double});
const near=(a,b,note,tolerance=1e-6)=>assert.ok(Math.abs(a-b)<tolerance,`${note??''}: ${a} != ${b}`);
function scene(route,direction='forward'){
 return S.create(points,route.stations.map(st=>({...st,center:direction==='backward'?length-st.center:st.center})),{route,direction});
}
function verifyTransition(sc,row,opposite=false){
 for(let i=0;i<=40;i++){
  const s=row.start+(row.end-row.start)*i/40,p=sc.drivingPosition(s),rail=sc.crossoverPosition(row,s,opposite);
  near(p.offset,rail.offset,row.id+' lateral at '+s);
  near(p.level,rail.level,row.id+' height at '+s);
  near(sc.sample(s).x,rail.offset,row.id+' cab world position at '+s);
 }
 for(const s of [row.start,row.end]){
  const a=sc.sample(s-.0001),b=sc.sample(s+.0001);
  assert.ok(Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z)<.001,row.id+' position at turnout endpoint');
  near(a.path_h,b.path_h,row.id+' tangent at turnout endpoint',1e-4);
 }
}
const stationRoute={segments:[{length}],track_layout:tracks,stations:[station(500,'T1'),station(2450,'T0')],
 track_crossovers:[crossing('throat',800,230,'L2','L1')]};
const before=structuredClone(stationRoute);
const forward=scene(stationRoute),reverse=scene(stationRoute,'backward');
assert.ok(forward.crossovers[0].start<forward.platforms[0]._trackEnd);
assert.ok(reverse.crossovers[0].end>reverse.platforms[1]._trackStart);
verifyTransition(forward,forward.crossovers[0]);
verifyTransition(reverse,reverse.crossovers[0]);
for(const s of [700,799.9,800,820,915,999.9,1030,1030.1,1300])near(forward.drivingPosition(s).offset,-reverse.drivingPosition(length-s).offset,'same physical track both ways');
assert.deepEqual(stationRoute,before);
assert.deepEqual(forward.drivingRouteIssues,[]);

const changed={segments:[{length:1500},{length:1500,track_layout:{forward_track:'L2',backward_track:'L2'}}],
 track_layout:tracks,stations:[],track_crossovers:[crossing('off-boundary',1190,100,'L1','L2')]};
for(const dir of ['forward','backward']){
 const sc=scene(changed,dir),row=sc.crossovers[0];
 verifyTransition(sc,row);
 for(const s of [1490,1500,1510])near(sc.drivingPosition(s).offset,sc.physicalRailPosition('L2',s).offset,'hold target over config boundary');
}
const optional=structuredClone(changed);
optional.segments[1]={length:1500};
const onMain=scene(optional);
near(onMain.drivingPosition(1240).offset,-2.5,'optional crossover does not take the train off its intended through rail');

const wrong=structuredClone(stationRoute);
[wrong.track_crossovers[0].from_track,wrong.track_crossovers[0].to_track]=['L1','L2'];
assert.equal(scene(wrong).drivingRouteIssues.length,1);
wrong.track_crossovers[0].double=true;
const both=scene(wrong);
assert.deepEqual(both.drivingRouteIssues,[]);
verifyTransition(both,both.crossovers[0],true);

const model=P.build(stationRoute,points,{length:141});
const row=model.scene.crossovers[0];
for(const s of [row.start,row.start+15,(row.start+row.end)/2,row.end]){
 const track=model.scene.crossoverPosition(row,s);
 const world=model.world(s,track.offset,track.level),cab=forward.sample(s);
 near(world.x,cab.x,'track plan and cab');
 near(world.z,cab.z,'track plan and cab height');
}
console.log('PASS station throat and section track assignment use the drawn crossover in both directions');
