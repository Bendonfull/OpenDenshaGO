'use strict';
const assert=require('node:assert/strict');
require('../static/track_network.js');
require('../static/station_layout.js');
const S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route=require('../routes/example/營運與天氣/中央儲車軌折返.json');
const profile=G.profile(route),scene=S.create(profile,[route.start_station,...route.stations],{route,direction:'forward'});
const enter={opposing:false,path:{},shunt:{storage:'B2-2',phase:'entry',start:1250,end:1320,switch:'B2-2:start:forward'}};
const leave={opposing:true,path:{},shunt:{storage:'B2-2',phase:'exit',start:1320,end:1250,switch:'B2-2:start:backward'}};
for (const a of [enter,leave]){
 const rail=scene.crossovers.find(x=>x.id===a.shunt.switch);
 assert.ok(rail,a.shunt.switch);
 for(let s=1250;s<=1320;s+=.5){
  const x=scene.shuntPosition(a,s),y=scene.crossoverPosition(rail,s);
  assert.ok(Math.abs(x.offset-y.offset)<1e-5,JSON.stringify([s,x,y]));
  assert.ok(Math.abs(x.level-y.level)<1e-5);
 }
}
for(let s=1429.5;s<=1570.5;s+=.5)
 assert.deepEqual(scene.trainSample(enter,s),scene.trainSample(leave,s));
console.log('Storage track position and both switch paths OK');

const line=require('../routes/台北捷運_板南線_頂埔至南港展覽館.json');
const len=line.segments.reduce((s,t)=>s+t.length,0);
for(const direction of ['forward','backward']){
 const map=s=>direction==='forward'?s:len-s;
 const stations=[line.start_station,...line.stations].map(t=>({...t,center:map(t.center)})).sort((a,b)=>a.center-b.center);
 const sc=S.create(G.profile(line),stations,{route:line,direction});
 for(const [key,mid] of [['B56-61',5880.5],['B143-145',19330.5]]){
  const rails=sc.crossovers.filter(x=>x.id.startsWith(key+':'));
  assert.equal(rails.length,4);
  const samples=[];
  for(const r of rails){
   const [,side,way]=r.id.split(':');
   const phase=(side==='start')===(way==='forward')?'entry':'exit';
   const opposing=way!==direction;
   const vehicle={path:{},opposing,shunt:{phase,storage:key,start:opposing?r.end:r.start,end:opposing?r.start:r.end,switch:r.id}};
   for(let s=r.start+.01;s<r.end;s+=.5){
    const x=sc.shuntPosition(vehicle,s),y=sc.crossoverPosition(r,s);
    assert.ok(Math.abs(x.offset-y.offset)<1e-5,r.id);
   }
   samples.push(sc.shuntPosition(vehicle,map(mid)));
  }
  for(const pos of samples)assert.deepEqual(pos,samples[0]);
 }
}
console.log('Verified both Bannan pockets in both driving directions.');
