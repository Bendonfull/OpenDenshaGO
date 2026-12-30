'use strict';
const assert=require('node:assert/strict');
require('../static/track_network.js');
require('../static/station_layout.js');
const S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route=require('../routes/example/營運與天氣/四線道岔與聯鎖.json');
const raw=G.profile(route),length=raw.at(-1).s;
for(const direction of ['forward','backward']){
 const reverse=direction==='backward';
 const points=reverse?raw.slice().reverse().map(p=>({...p,h:p.h+Math.PI,s:length-p.s,radius:-p.radius})):raw;
 const stations=[route.start_station,...route.stations].map(st=>({...st,center:reverse?length-st.center:st.center}));
 const scene=S.create(points,stations,{route,direction});
 const first=reverse?'X08':'X01',last=reverse?'X07':'X02';
 const a=scene.crossovers.find(row=>row.id===first),b=scene.crossovers.find(row=>row.id===last);
 const leg={first,last,start:a.start,enter:a.end,leave:b.start,end:b.end,main:a.from_track,via:a.to_track};
 const s=(a.end+b.start)/2;
 const main=scene.sample(s),branch=scene.trainSample({diversions:[leg]},s);
 assert.ok(Math.abs(Math.hypot(branch.x-main.x,branch.y-main.y)-4.5)<1e-6);
 scene.setDispatchPath([leg]);
 assert.deepEqual([scene.sample(s).x,scene.sample(s).y],[branch.x,branch.y]);
 assert.deepEqual([scene.trainSample({},s).x,scene.trainSample({},s).y],[main.x,main.y]);
 for(const x of [a,b]){
  for(let i=x.start;i<=x.end;i++){
   const p=scene.drivingPosition(i),q=scene.crossoverPosition(x,i);
   assert.ok(Math.abs(p.offset-q.offset)<1e-6);
   assert.ok(Number.isFinite(scene.sample(i).path_h));
  }
 }
 scene.setDispatchPath([]);
 assert.equal(scene.sample(s).x,main.x);
}
console.log('PASS 0.4.2.1 cab and independent AI trajectories on four tracks');
