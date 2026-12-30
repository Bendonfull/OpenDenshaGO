// Run with Node. The optional argument is an extracted OpenDenshaGO directory.
// GPU calls are stubbed to measure JS scene preparation, not GPU or screen FPS.
const path=require('node:path');
const root=path.resolve(process.argv[2]||path.join(__dirname,'..')),base=path.join(root,'static')+path.sep;
const L=require(base+'station_layout.js');
require(base+'station_objects.js');require(base+'station_structures.js');require(base+'landscape.js');
const S=require(base+'scenery.js');
let bytes=0;
const gl=new Proxy({createShader:()=>({}),getShaderParameter:()=>true,createProgram:()=>({}),getProgramParameter:()=>true,createBuffer:()=>({}),getUniformLocation:(_,n)=>n,getAttribLocation:(_,n)=>['position','color','texcoord'].indexOf(n),createTexture:()=>({}),bufferData:(_,data)=>{bytes+=data.byteLength},getExtension:()=>null},{get:(o,k)=>o[k]??(()=>{})});
const fake=new Proxy({canvas:{width:1200},createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]??(()=>{})});
global.document={createElement:()=>({width:1200,height:440,getContext:type=>type==='webgl'?gl:fake,addEventListener(){}})};require(base+'scenery_webgl.js');
function run(station,dense){
 const points=[0,1800].map(s=>({s,x:0,y:s,h:0,z:0,ground:0,mode:'ground'}));
 const layout=L.ensure(L.preset('island','right','open'));
 layout.structure={type:'auto',access:'both',lighting:'auto',platform_doors:true};
 layout.stopping_tracks={forward:['T0','T1'],backward:['T0','T1']};
 layout.active_tracks.forward=layout.active_tracks.backward='T0';
 const st={name:'品川',center:700,platform:400,station_id:1,station_scene:layout,platform_side:L.sideForTrack(layout,'T0','forward')};
 const scene=S.create(points,station?[st]:[],{direction:'forward',route:{landscape:{enabled:true}}});
 let shapes=[];
 if(dense)for(let i=0;i<800;i++){
  const y=425+Math.floor(i/8)*10,x=(20+(i>>1)%4*16)*(i%2?1:-1);
  const p=(x,y)=>({x,y,s:y,d:x});
  shapes.push({kind:'building',p:p(x,y),value:25+i%24,box:[p(x-5,y-4),p(x+5,y-4),p(x+5,y+4),p(x-5,y+4)]});
 }
 scene.landscape.install({shapes});
 const times=[];let last;
 for(let i=-18;i<70;i++){
  bytes=0;
  const state={s:442+(i+18)*1.2,clock:34500+i,train:{length:200},elapsed:i+20,wayside:[],environment:{enabled:true,visibility_m:3400}};
  const start=performance.now();
  last=S.draw(fake,1200,440,scene,state,{quality:'balanced',lighting:'dynamic'});
  if(last.backend!=='webgl')throw Error('gl failed');
  if(i>=0)times.push(performance.now()-start);
 }
 times.sort((a,b)=>a-b);
 console.log(JSON.stringify({station,dense,primitives:last.primitives,bytes,median_ms:+times[35].toFixed(2),p90_ms:+times[63].toFixed(2)}));
}
run(true,false);run(false,true);run(true,true);
