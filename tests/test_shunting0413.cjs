'use strict';
const assert=require('node:assert/strict');
require('../static/track_network.js');
require('../static/station_layout.js');
const S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route=require('../routes/example/營運與天氣/跨股道調車示範.json');
const profile=G.profile(route),scene=S.create(profile,[route.start_station,...route.stations],{route,direction:'forward'});
const a={opposing:false,path:{970000:'T1'}},b={opposing:true,path:{970000:'T2'}};
const turn={...b,shunt:{path:a.path,start:660,end:550,switch:'X09'}};
for(const s of [1040,970,900,815,760,690,660])
 assert.deepEqual(scene.trainSample(turn,s),scene.trainSample(a,s));
for(const s of [550,540,500,420])
 assert.deepEqual(scene.trainSample(turn,s),scene.trainSample(b,s));
const rail=scene.crossovers.find(x=>x.id==='X09');
for(let s=550;s<=660;s+=.5){
 const x=scene.shuntPosition(turn,s),y=scene.crossoverPosition(rail,s);
 assert.ok(Math.abs(x.offset-y.offset)<1e-5);
 assert.ok(Math.abs(x.level-y.level)<1e-5);
}
const mid=scene.trainSample(turn,605),l=scene.trainSample(a,605),r=scene.trainSample(b,605);
assert.ok(Math.abs(Math.hypot(l.x-r.x,l.y-r.y)-4.5)<.001);
assert.ok(Math.abs(Math.hypot(mid.x-r.x,mid.y-r.y)-2.25)<.001);
console.log('Both bogies follow X09 in reverse, with continuous platform and mainline positions.');
