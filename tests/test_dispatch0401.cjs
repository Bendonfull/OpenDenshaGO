'use strict';
const assert=require('node:assert/strict');
require('../static/track_network.js');
require('../static/station_layout.js');
const S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route=require('../routes/example/營運與天氣/雙向列車與月台追越.json');
const raw=G.profile(route),length=raw.at(-1).s;
for(const direction of ['forward','backward']){
 const reverse=direction==='backward';
 const points=reverse?raw.slice().reverse().map(p=>({...p,h:p.h+Math.PI,s:length-p.s,radius:-p.radius})):raw;
 const stations=[route.start_station,...route.stations].map(st=>({...st,center:reverse?length-st.center:st.center}));
 const scene=S.create(points,stations,{route,direction});
 const center=stations[1].center;
 const siding={path:{[Math.round(center*1000)]:reverse?'T3':'T0'}};
 const approaching={opposing:true,path:{[Math.round(center*1000)]:reverse?'T1':'T2'}};
 function gap(ai,s){
  const a=scene.sample(s),b=scene.trainSample(ai,s);
  return Math.hypot(a.x-b.x,a.y-b.y);
 }
 assert.ok(gap(siding,center)>10);
 assert.ok(gap(approaching,center)>5);
 const open=reverse?length-1850:1850;
 assert.ok(gap(siding,open)<.001);
 assert.ok(Math.abs(gap(approaching,open)-4.5)<.001);
 for(let s=center-350;s<center+350;s+=5){
  assert.ok(gap(approaching,s)>3.5);
  assert.ok(Math.abs(gap(siding,s+1)-gap(siding,s))<.2);
 }
}
console.log('PASS station turnouts and opposing rails in both directions');
