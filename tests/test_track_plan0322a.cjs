'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),N=require('../static/track_network.js'),L=require('../static/station_layout.js'),C=require('../static/connection_guidance.js'),S=require('../static/scenery.js'),P=require('../static/track_plan.js');
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,`${a} != ${b}`),trains=require('./read_fleet.cjs')();
for(const type of ['side','both_sides','island','double_island','stacked_side','custom']){
 const cfg=L.preset(type),left=Math.min(...cfg.platforms.map(p=>p.offset_m-p.width_m/2)),right=Math.max(...cfg.platforms.map(p=>p.offset_m+p.width_m/2));near((left+right)/2,0);assert.deepEqual(L.issues(cfg),[]);
}
for(const count of [1,2,3,4,8,64]){const net=N.create({segments:[{length:4000}],track_layout:{count}}),rails=net.railsAt(500);near(rails.reduce((v,t)=>v+t.offset,0)/count,0);near(rails[0].offset+rails.at(-1).offset,0);}
assert.equal(C.recommend(trains.metro,4.5,0,80).length_m,210);assert.equal(C.recommend(trains.n700s,4.5,0,80).length_m,430);assert.ok(C.recommend(trains.n700s,4.5,0,300).length_m>430);
const cfg=L.ensure(L.preset('island'));cfg.stopping_tracks={forward:['T0'],backward:['T1']};cfg.active_tracks={forward:'T0',backward:'T1'};cfg.mainline_connections.track_links={T0:{start:'L1',end:'L2'},T1:{start:'L2',end:'L1'}};cfg.mainline_connections.transition_m=300;
const data={segments:[{length:6000}],track_layout:{count:2,forward_track:'L1',backward_track:'L2'},stations:[{name:'置中島式',center:3000,platform:240,station_scene:cfg}],track_crossovers:[{id:'X1',s:1000,length_m:210,from_track:'L1',to_track:'L2'}]};
const points=Array.from({length:601},(_,i)=>({s:i*10,x:0,y:i*10,z:0,ground:0,h:0,mode:'ground'})),forward=S.create(points,data.stations,{route:data}),reverse=S.create(points,data.stations,{route:data,direction:'backward'}),a=forward.platforms[0],b=reverse.platforms[0],f=a._connectionFrame,r=b._connectionFrame;
for(const tid of ['T0','T1'])for(const s of [f.start-f.before,f.start-f.before*.8,3000,f.end+f.after*.8,f.end+f.after])near(L.railPosition(a,tid,s,'forward',f).offset,-L.railPosition(b,tid,6000-s,'backward',r).offset);
near(L.railPosition(a,'T0',a._trackStart,'forward',f).offset,-2.25);near(L.railPosition(a,'T1',a._trackStart,'forward',f).offset,2.25);
near(L.railPosition(a,'T0',a._trackEnd,'forward',f).offset,2.25);near(L.railPosition(a,'T1',a._trackEnd,'forward',f).offset,-2.25);
near(forward.drivingPosition(a._trackStart).offset,-2.25);near(forward.drivingPosition(a._trackEnd).offset,-2.25);
assert.ok(a._accessLinks.length>0,'different entry/exit mainline choices keep a continuous approach');
const plan=P.build(data,points,trains.metro);near(plan.world(500,0).x,0);near(plan.world(500,0).y,500);near(plan.world(500,-2.25).x,-2.25);
const calls=[],ctx=new Proxy({fill(){calls.push(['fill',this.fillStyle]);},stroke(){calls.push(['stroke',this.strokeStyle]);}},{get:(o,k)=>o[k]||(()=>{})});const stats=P.render(ctx,plan,p=>({x:p.x*3+300,y:(p.y-2500)*.6}),{width:800,height:800});
assert.ok(stats.lines>100&&stats.platforms>0);assert.ok(calls.some(c=>c[1]==='#d1c8a4bb'));assert.ok(calls.some(c=>c[1]==='#ddadff'));
const curved=points.map(p=>({...p,x:300*(1-Math.cos(p.s/300)),y:300*Math.sin(p.s/300),h:p.s/300})),curvePlan=P.build({...data,stations:[],track_crossovers:[]},curved,trains.metro),s=100;
const center=curvePlan.world(s,0),left=curvePlan.world(s,-2.25),right=curvePlan.world(s,2.25);near((left.x+right.x)/2,center.x);near((left.y+right.y)/2,center.y);
L.ensure(cfg);cfg.tracks=[];L.ensure(cfg);assert.ok(!cfg.mainline_connections.track_links.T1);
const longCross={segments:[{length:20000}],track_layout:{count:2},stations:[],track_crossovers:[{id:'X',s:7000,length_m:3000,from_track:'L1',to_track:'L2'}]};assert.deepEqual(N.issues(longCross),[]);longCross.track_crossovers[0].length_m=10001;assert.ok(N.issues(longCross).length);
console.log('PASS centered presets, 1-64 track origin, vehicle estimates, independent endpoints, reverse physical identity, continuous access, actual plan rail/platform/crossover rendering and curved 0m alignment');
