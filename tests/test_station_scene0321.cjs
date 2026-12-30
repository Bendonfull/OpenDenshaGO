'use strict';
const assert=require('node:assert/strict'),L=require('../static/station_layout.js'),Scene=require('../static/scenery.js');
const cfg=L.ensure(L.preset('island'));cfg.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};cfg.active_tracks={forward:'T0',backward:'T1'};
const st={name:'雙向島式',center:1200,platform:240,station_scene:cfg};
let f=L.stationSurfaces(st,'forward')[0],r=L.stationSurfaces(st,'backward')[0];
assert.ok(f.left>0&&r.left>0);assert.equal(f.left,r.left);assert.equal(f.level,r.level);
assert.deepEqual(L.extraTracks(st,'backward'),[{offset:10.8,level:0}]);
const upper=L.ensure(L.preset('stacked_side'));upper.stopping_tracks.backward=['T1'];upper.active_tracks.backward='T1';
const upperSt={...st,station_scene:upper};const surfaces=L.stationSurfaces(upperSt,'backward');
assert.equal(surfaces[1].level,0);assert.equal(surfaces[0].level,-6);assert.equal(L.extraTracks(upperSt,'backward')[0].level,-6);
const plain=L.preset('island');assert.equal(L.stationSurfaces({...st,station_scene:plain},'backward')[0].right,-2.7);
assert.deepEqual(L.issues(cfg),[]);const overlap=L.copy(cfg);overlap.tracks[0].offset_m=0;assert.ok(L.issues(overlap).length);
const side={station_scene:L.ensure(L.preset('both_sides'))};L.syncSides(side);assert.equal(side.platform_side_forward,'both');assert.equal(side.platform_side_backward,'both');
const points=[];for(let s=0;s<=3000;s+=20)points.push({s,x:0,y:s,z:0,ground:0,h:0,mode:'ground'});
const canvas=()=>({commands:[],createLinearGradient(){return {addColorStop(){}}},fillRect(){},beginPath(){},moveTo(){},lineTo(){},closePath(){},fill(){this.commands.push(this.fillStyle)},stroke(){},save(){},restore(){},rect(){},clip(){},fillText(){},transform(){}});
for(const direction of ['forward','backward'])for(const station of [st,upperSt])for(const mode of ['ground','underground']){
 const scene=Scene.create(points.map(p=>({...p,mode,z:mode==='underground'?-10:0,tunnel:mode==='underground'})),[station],{direction});
 const c=canvas(),result=Scene.draw(c,960,540,scene,{s:990,train:{length:160}},{quality:'balanced'});
 assert.ok(result.faces>50);assert.ok(c.commands.includes('#c7c2b2'));
}
console.log('PASS direction alignment, floor alignment, stable rail geometry, old layouts and 8 Canvas combinations');
