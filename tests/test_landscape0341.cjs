'use strict';
const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm'),path=require('path');
const tiles=require('../static/landscape_tiles.js'),view=require('../static/landscape.js');
const geo=tiles.origin({lat:25,lon:121,projection_lat:25});
for(const [x,y] of [[0,0],[10370,123456],[20,-450]]){
 const q=geo.local(...geo.tile(x,y,14),14);
 assert(Math.hypot(q[0]-x,q[1]-y)<.00001);
}
const pixels=new Uint8Array(256*256*4);
for(let i=0;i<pixels.length;i+=4)pixels.set([128,32,128,255],i);
assert.equal(tiles.height(pixels,.33,.11),32.5);
for(const [k,name] of [['wood','forest'],['grass','grass'],['farmland','farm'],['industrial','urban']])
 assert.equal(tiles.classify('landcover',{class:k})[0],name);
assert.equal(tiles.classify('water',{class:'lake'})[0],'water');
assert.equal(tiles.classify('waterway',{class:'stream'})[0],'stream');
assert.equal(tiles.classify('transportation',{class:'primary'})[0],'road');
assert(!tiles.classify('transportation',{class:'primary',brunnel:'tunnel'}));
function num(n){return n<128?[n]:[128+(n%128),...num(n>>>7)];}
function field(k,v){return typeof v==='number'?[...num(k*8),...num(v)]:[...num(k*8+2),...num(v.length),...v];}
const str=t=>Array.from(Buffer.from(t));
function layer(name,key,value,coords,type){
 const feature=[...field(2,[0,0]),...field(3,type),...field(4,coords.flatMap(num))];
 return field(3,[...field(15,2),...field(1,str(name)),...field(2,feature),...field(3,str(key)),
  ...field(4,typeof value==='number'?field(4,value):field(1,str(value))),...field(5,4096)]);
}
const [X,Y]=geo.tile(30,100,14),x=Math.round(X%1*4096),y=Math.round(Y%1*4096);
const mvt=Uint8Array.from([
 ...layer('building','render_height',35,[9,x*2,y*2,26,48,0,0,48,47,0,15],3),
 ...layer('transportation','class','primary',[9,x*2,y*2,10,0,180],2)
]);
const out=[];tiles.decode(mvt,(...f)=>out.push(f));
assert.equal(out[0][1],35);assert.equal(out[0][2][0].length,4);assert.equal(out[1][0],'road');
const route={landscape:{enabled:true},terrain_sides:{count:16,rows:[[0,50,40,30,20,5,8,9,13],[800,60,50,40,30,15,18,19,23]]}};
const scene={first:0,last:800,tunnelAt:()=>false};
const forward=view.create(scene,route,'forward'),back=view.create(scene,route,'backward');
assert.equal(forward.profile({s:200,ground:1}).height(-80),32.5);
assert.equal(back.profile({s:600,ground:1}).height(80),32.5);
assert.equal(back.profile({s:600,ground:1}).height(-30),7.5);
assert.equal(view.create(scene,{},'forward'),undefined);
// Low-alpha edge pixels may round past the last palette entry.
const edgeCase=view.create(scene,{landscape:{enabled:true}},'forward');
edgeCase.install({samples:[0,20].map(s=>({s,z:Array(8).fill(45),cover:new Uint8Array(201).fill(9)}))});
const point=s=>({s,ground:0,z:0,ch:1,sh:0,radius:0});
edgeCase.surface(point(0),point(20),3,3,1,(p,d,z)=>({z}),
 (_v,color)=>assert.match(color,/^#[0-9a-f]{6}$/),'balanced',0);
const cache=new Map();
let data,requests=0;
const context={self:{},LandTiles:tiles,importScripts(){},postMessage(r){data=r;},location:{href:'http://localhost:8000/landscape_worker.js'},
 URL,AbortController,TextDecoder,setTimeout,clearTimeout,Response,Blob,
 fetch:async url=>{
  requests++;
  if(url.endsWith('planet'))return Response.json({tiles:['https://tiles.openfreemap.org/mock/{z}/{x}/{y}.pbf']});
  if(url.endsWith('.png'))return new Response(new Uint8Array([1]));
  return new Response(mvt);
 },
 caches:{open:async()=>({match:async u=>cache.get(u)?.clone(),put:async(u,r)=>cache.set(u,r),keys:async()=>[...cache.keys()]})},
 createImageBitmap:async()=>({width:256,height:256,close(){}}),
 OffscreenCanvas:class{constructor(n){this.n=n;}getContext(){return {drawImage(){},getImageData:()=>({data:this.n===256?pixels:new Uint8Array(1024**2*4)})};}}
};
function startWorker(){
 const ctx=vm.createContext({...context,self:{}});
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/landscape_worker.js'),'utf8'),ctx);
 return ctx.self;
}
const job={lat:25,lon:121,mode:'online',id:1,rows:Array.from({length:50},(_,i)=>({s:12*i,x:0,y:12*i,h:0,left:-4,right:4}))};
(async()=>{
 await startWorker().onmessage({data:job});
 assert.equal(data.dem+data.maps,data.total);assert(data.maps&&data.dem);
 assert.equal(data.samples[0].z[2],32.5);
 assert(data.shapes.some(f=>f.kind==='building'&&Math.abs(f.p.d-36)<3));
 assert(data.shapes.some(f=>f.kind==='road'));
 const initial=requests;
 await startWorker().onmessage({data:{...job,id:2,mode:'offline'}});
 assert.equal(data.id,2);assert(data.shapes.length);
 assert.equal(requests,initial);
 const online=view.create(scene,{landscape:{enabled:true}},'forward');
 online.install(data);const faces=[];
 online.objects(0,600,'high',(vs,color)=>faces.push(color),()=>{},s=>({s,ground:20}),()=>({edges:[{x:-4},{x:4}]}));
 assert(faces.includes('#686e72')&&faces.includes('#848883'));
 cache.clear();context.fetch=async()=>{throw Error('no network');};
 await startWorker().onmessage({data:job});
 assert.equal(data.maps+data.dem,0);assert(!data.shapes.length);
 // A cold browser and no external network can still draw both terrain and buildings.
 let local=0,external=0;
 context.fetch=async url=>{
  if(!url.startsWith('/api/packs/tile/')){external++;throw Error('network disabled');}
  local++;
  return new Response(url.includes('/13/')?new Uint8Array([1]):mvt);
 };
 for(const mode of ['offline','online']){
  await startWorker().onmessage({data:{...job,mode,localPacks:true}});
  assert.equal(data.packed,data.total);
  assert(data.samples[1].z.every(z=>z===32.5));
  assert(data.shapes.some(f=>f.kind==='building'));
 }
 assert(local>0&&external===0);
 console.log('PASS DEM and MVT decoding, projection, reverse, worker, local cache, buildings and roads, offline fallback');
})().catch(err=>{console.error(err);process.exitCode=1;});
