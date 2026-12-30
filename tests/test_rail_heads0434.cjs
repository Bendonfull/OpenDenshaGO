'use strict';
const assert=require('node:assert/strict');
require('../static/track_network.js');
require('../static/station_layout.js');
const S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route=require('../routes/example/營運與天氣/四線道岔與聯鎖.json');
const raw=G.profile(route),length=raw.at(-1).s;
for(const direction of ['forward','backward']){
 const rev=direction==='backward';
 const points=rev?raw.slice().reverse().map(p=>({...p,h:p.h+Math.PI,s:length-p.s,radius:-p.radius})):raw;
 const stations=[route.start_station,...route.stations].map(st=>({...st,center:rev?length-st.center:st.center}));
 const scene=S.create(points,stations,{route,direction});
 const st=stations[1],ids=st.station_scene.stopping_tracks[direction],s=st.center-130;
 const lamps=ids.map((track_id,i)=>({s,track_id,station_center:st.center,kind:'signal',type:'entry',
  aspect:i?'red':'green',direction,on_path:!i,track_label:track_id+' 進站'}));
 const positions=lamps.map(l=>scene.signalSample(l));
 assert.ok(Math.hypot(positions[0].x-positions[1].x,positions[0].y-positions[1].y)>4);
 lamps.forEach((o,i)=>assert.deepEqual(positions[i],scene.trainSample({path:{[Math.round(st.center*1000)]:o.track_id}},s)));
 const colors=[],names=[];
 const c={createLinearGradient:()=>({addColorStop(){}}),save(){},restore(){},fillRect(){},rect(){},clip(){},beginPath(){},
  moveTo(){},lineTo(){},closePath(){},stroke(){},fill(){colors.push(this.fillStyle)},fillText(v){names.push(v)},transform(){}};
 S.draw(c,1200,440,scene,{s:s-55,service_direction:direction,train:{length:141},wayside:[...lamps,
  {...lamps[0],direction:rev?'forward':'backward',track_label:'wrong',aspect:'yellow'}]},{quality:'balanced',backend:'canvas'});
 for(const obj of lamps)assert.ok(names.includes(obj.track_label),names.join(','));
 assert.ok(colors.includes('#ff3434')&&colors.includes('#57ff80'));
 assert.ok(!names.includes('wrong')&&!colors.includes('#ffdf36'));
 const a=scene.crossovers.find(x=>x.id===(rev?'X08':'X01')),b=scene.crossovers.find(x=>x.id===(rev?'X07':'X02'));
 const leg={first:a.id,last:b.id,start:a.start,enter:a.end,leave:b.start,end:b.end,main:a.from_track,via:a.to_track};
 const at=b.start-12,side=scene.signalSample({s:at,track_id:leg.via});
 scene.setDispatchPath([leg]);
 assert.deepEqual([scene.sample(at).x,scene.sample(at).y],[side.x,side.y]);
 scene.setDispatchPath([]);
 assert.deepEqual(scene.signalSample({s:at,track_id:leg.via}),side);
}
console.log('PASS track signal positions, reverse direction, point routing, opposite lamps hidden');
