'use strict';
const assert=require('node:assert/strict');
const land=require('../static/landscape.js');
const scene={last:2000,tunnelAt:s=>s>265&&s<292};
const world=land.create(scene,{landscape:{enabled:true}},'forward');
const data={samples:[0,2000].map(s=>({s,cover:new Uint8Array(202).fill(5),z:new Array(8).fill(0)}))};
world.install(data);
function frame(near,q){
 const anchors=[],tips=new Set();
 world.trees(near,1200,s=>({s,x:0,y:s,h:0,z:0,ch:1,sh:0,ground:0}),()=>({edges:[{x:-4},{x:4}]}),(points,color)=>{
  assert(points.every(p=>Number.isFinite(p.z)));
  if(color==='#74573c'&&points[0].s>=60&&points[0].s<=180)anchors.push(points);
  if(color==='#74573c')assert(!scene.tunnelAt(points[0].s));
  if(points.length===3&&points[2].z>6)tips.add(points[2].s);
 },q,{day:1,x:.7,y:-.46});
 assert(tips.size>5);return anchors;
}
for(const q of ['performance','balanced','high']){
 const fixed=frame(.2,q);
 assert(fixed.length>35);
 for(const near of [1,6,7.2,11.95,12,12.01,22,37]){
  world.install(data);
  assert.deepEqual(frame(near,q),fixed);
 }
}
require('../static/audio/default_themes.js');
require('../static/service_music.js');
const M=global.ServiceMusic;
const signatures=new Set();
for(const id of Object.keys(M.themes)){
 let parts=[];
 for(const slot of Object.keys(M.labels)){
  const notes=M.score(id,slot);
  assert(notes.length>=6);
  assert(notes.every(([t,f,d,g])=>f>20&&f<9000&&d>0&&t>=0&&g<.1));
  parts.push(notes);
 }
 signatures.add(JSON.stringify(parts));
 assert(M.score(id,'arrival',true).length>M.score(id,'arrival',false).length);
}
assert.equal(signatures.size,25);
let plays=0;
const a={enabled:true,unlocked:true,levels:{music:1},state:{train_id:'n700s',elapsed:0},ctx:{currentTime:0},overrides:new Map(),tone(){plays++}};
const player=new M(a);
player.play({type:'station.approaching',stop_enabled:false});
assert.equal(plays,0);
for(const [type,name] of Object.entries(M.eventSlots))assert.equal(player.play({type}),name);
a.state.paused=true;const n=plays;player.play({type:'doors.opened'});assert.equal(plays,n);
assert(plays>30);
console.log('PASS fixed world-space trees, 25 distinct scores, five event types and pause gates');
