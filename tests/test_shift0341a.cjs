'use strict';
// Run the real command, update, scene, landscape and Canvas paths. The worker
// returns one synthetic building only once, so a lost scene cannot hide a gap.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const workers=[],nodes=new Map(),colors=[];
const noop=()=>{};
const canvas=new Proxy({createLinearGradient:()=>({addColorStop:noop}),fill(){colors.push(this.fillStyle);}},
 {get:(o,k)=>o[k]??noop});
function element(id){
 if(!nodes.has(id))nodes.set(id,{id,clientWidth:800,clientHeight:450,getContext:()=>canvas,
  style:{setProperty:noop},classList:{toggle:noop},setAttribute:noop,querySelector:element});
 return nodes.get(id);
}
class Worker{
 constructor(){workers.push(this);this.jobs=[];}
 postMessage(job){this.jobs.push(job);}
 terminate(){this.closed=true;}
}
const station={station_id:'b',name:'乙站',center:1250,platform:135,stop_enabled:true,platform_side:'left'};
const calls=[];
const sandbox={Worker,performance,devicePixelRatio:1,requestAnimationFrame:noop,addEventListener:noop,
 localStorage:{getItem:()=>null,setItem:noop},document:{getElementById:element,querySelectorAll:()=>[],
  body:element('body'),querySelector:element,addEventListener:noop},
 fetch:async(url,request)=>{
  assert.equal(url,'/api/command');
  const body=JSON.parse(request.body);
  calls.push(body);
  const result=JSON.parse(run('JSON.stringify(state)'));
  result.service_stations=body.include_stations===false?[]:[{...station,arrival:100+calls.length}];
  result.notch=({power:1,brake:-1,coast:0,release:-1,emergency:-8})[body.command]??result.notch;
  result.service_station_updates=[];
  return {ok:true,json:async()=>result};
 }};
sandbox.window=sandbox;
const ctx=vm.createContext(sandbox),run=s=>vm.runInContext(s,ctx);
for(const script of ['landscape','scenery','app']){
 const file=path.join(__dirname,'../static',script+'.js');
 vm.runInContext(fs.readFileSync(file,'utf8'),ctx,{filename:file});
}
run(`
 renderSettings.lighting="flat"; // This assertion uses the unlit roof material as its marker.
 toast=message=>{throw Error(message)};
 updatePredictionVisibility=updateRadar=updateAssistance=renderServiceSchedule=()=>{};
 route={lat:25,lon:121,landscape:{enabled:true}};
 profile=[0,1500].map(s=>({s,x:0,y:s,h:0,ground:0,z:0,mode:'ground'}));
 state={service_stations:[${JSON.stringify(station)}],session_id:'run-1',s:0,notch:0,
  point:profile[0],train:{length:105},clock:28800,speed:45,overspeed:0,limit:90,service_direction:'forward'};
`);
const pt=(x,y)=>({x,y,s:y,d:x});
let time=0;
function frame(){colors.length=0;time+=40;run('render('+time+')');return colors.includes('#848883');}
(async()=>{
 assert.equal(frame(),false);
 const worker=workers[0];
 worker.onmessage({data:{id:worker.jobs[0].id,maps:1,dem:1,total:2,samples:[],shapes:[
  {kind:'building',value:12,p:pt(31,108),box:[pt(25,100),pt(37,100),pt(37,116),pt(25,116)]}
 ]}});
 assert(frame(),'initial building must be visible');
 const original=run('getScenery()');
 for(const name of ['power','brake','coast','emergency','release','horn','pause','doors']){
  await run('command("'+name+'")');
  assert(frame(),name+' lost the building on the very next frame');
  assert.equal(run('getScenery()')===original,true);
  assert.equal(run('state.service_stations.length'),1);
  assert.equal(workers.length,1);assert.equal(worker.jobs.length,1);assert(!worker.closed);
 }
 assert.equal(calls[0].include_stations,false);
 assert.equal(run('state.service_stations[0].arrival'),108);
 run('state.service_station_updates=[{center:1250,track_revision:1,stop_enabled:false}];update()');
 const changed=run('getScenery()');
 assert(changed!==original&&changed.platforms[0].stop_enabled===false);
 run('update()');assert(run('getScenery()')===changed);
 run('state.service_direction="backward"');const reversed=run('getScenery()');
 assert(reversed!==changed);
 run('state.session_id="new-service"');assert(run('getScenery()')!==reversed);
 console.log('PASS continuous building frames across controls, full station replies, real track and service invalidation');
})().catch(e=>{console.error(e);process.exitCode=1;});
