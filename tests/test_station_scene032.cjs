'use strict';
const assert=require('node:assert/strict');
const Layout=require('../static/station_layout.js'),Scene=require('../static/scenery.js');
const points=[];for(let s=0;s<=3000;s+=20)points.push({s,x:0,y:s,z:0,ground:0,h:0,mode:'ground'});
const station={name:'場景試驗站',center:1200,platform:240,platform_side:'right',station_scene:Layout.preset('double_island','right')};
const forward=Scene.create(points,[station],{direction:'forward'}),reverse=Scene.create(points,[station],{direction:'backward'});
assert.equal(forward.platforms[0]._platformSurfaces.length,2);
assert.equal(forward.platforms[0]._extraTracks.length,2);
assert.ok(forward.platforms[0]._platformSurfaces[0].left<0);
assert.equal(Layout.preset('stacked_side').platforms[1].level_m,6);
assert.equal(Layout.preset('island').tracks.length,1);
let one={...station,station_scene:Layout.preset('side','right')};
const normal=Scene.create(points,[one],{direction:'forward'}),flipped=Scene.create(points,[one],{direction:'backward'});
assert.equal(normal.platforms[0]._platformSurfaces[0].center,flipped.platforms[0]._platformSurfaces[0].center);
assert.ok(normal.platforms[0]._platformSurfaces[0].left>0);
assert.ok(flipped.platforms[0]._platformSurfaces[0].right<0);
const shifted={...one,station_scene:{...one.station_scene,platforms:[{...one.station_scene.platforms[0],length_m:360,center_shift_m:60}]}};
const extend=Scene.create(points,[shifted]);assert.equal(extend.stationAt(1380)?.name,'場景試驗站');
function canvas(){const commands=[];return {commands,createLinearGradient(){return {addColorStop(){}}},fillRect(){},beginPath(){},moveTo(){},lineTo(){},closePath(){},fill(){commands.push(['fill',this.fillStyle])},stroke(){},save(){},restore(){},rect(){},clip(){},fillText(text){commands.push(['text',text])},transform(){}};}
for(const type of ['side','both_sides','island','double_island','stacked_side','custom']){
 const st={...station,station_scene:Layout.preset(type)};
 for(const z of [0,-10]){
  const pts=points.map(p=>({...p,z,mode:z<0?'underground':'ground',tunnel:z<0}));
  const scene=Scene.create(pts,[st]);
  const c=canvas();const result=Scene.draw(c,960,540,scene,{s:990,train:{length:160}}, {quality:'balanced',camera:{height_m:3.2,side_m:.4,pitch_deg:4,fov_deg:75}});
  assert.ok(result.faces>50,`${type}/${z}`);
  assert.ok(c.commands.some(c=>c[0]==='fill'&&c[1]==='#c7c2b2'),`platform not painted ${type}/${z}`);
 }
}
console.log('PASS 0.3.2 station layouts and camera scenes');
