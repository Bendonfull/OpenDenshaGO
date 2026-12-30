const assert=require('node:assert/strict'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),S=require('../static/scenery.js'),G=require('../static/geometry.js');
const route={lat:25,lon:121,heading:0,terrain:[[0,0],[1080,0],[1300,30],[1790,40],[2200,0],[2500,0]],stations:[],segments:[{length:2500,radius:0,mode:'absolute',z_start:10,z_end:10}],track_layout:{count:2,spacing_m:4.5,forward_track:'L1',backward_track:'L2',reference_track:'center',shift_m:0,transition_m:120,auto_station_crossovers:true}};
for(const direction of ['forward','backward'])for(const type of ['side','island','double_island','both_sides']){
 const scene=S.create(G.profile(route),[{name:'Station',platform:170,center:600,platform_side:'left',station_scene:L.preset(type)}],{route,direction});
 for(let s=200;s<960;s+=2){
  const {edges,rails}=scene.crossSection(s);
  assert.equal(edges.length,2);
  for(const r of rails){
   assert.ok(r.offset-2.69>=edges[0].x);
   assert.ok(r.offset+2.69<=edges[1].x);
  }
  if(s===600)for(const deck of scene.platforms[0]._platformSurfaces){
   assert.ok(edges[0].x<=deck.left&&edges[1].x>=deck.right);
  }
 }
 const edges=scene.crossSection(150).edges;
 assert.ok(Math.abs(edges[1].x-edges[0].x-9.9)<1e-6);
}
const scene=S.create(G.profile(route),[],{route});
const canvas=new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]||(()=>{})});
let checks=0;
global.RailWebGL={draw(c,w,h,items){
 for(const item of items.filter(i=>i.type==='face'&&['#6f8664','#7c906d','#879979','#94a389'].includes(i.color))){
  // Camera on L1; the second rail centre is 4.5 m to the right.
  assert.ok(item.vs.every(v=>v.x<=-2.7)||item.vs.every(v=>v.x>=7.2));
  checks++;
 }
 return true;
}};
for(const s of [850,1050,1110,1150,1790,2040,2100]){
 S.draw(canvas,960,540,scene,{s,train:{length:140}},{backend:'webgl'});
}
assert.ok(checks>25);
console.log('PASS outer rails, platform edges, portal and bridge terrain exclusions',checks);
