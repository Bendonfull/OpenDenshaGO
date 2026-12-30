// OpenMapTiles layers used by the built-in scenery. Runs in a worker.
// Geographic coordinates stay in XYZ units until the final corridor query.
(function(root){
'use strict';
const decoder=new TextDecoder();
function reader(b){
 let p=0;
 function integer(){
  let v=0;
  for(let k=0;k<70 && p<b.length;k+=7){
   const c=b[p++];v+=(c&127)*2**k;if(c<128)return v;
  }
  throw Error('Invalid varint');
 }
 function fields(fn){
  while(p<b.length){
   const t=integer(),wire=t%8;
   if(wire===0){fn(t>>>3,integer());continue;}
   const n=wire===2?integer():wire===1?8:wire===5?4:-1;
   if(n<0||p+n>b.length)throw Error('Invalid field');
   const bytes=b.subarray(p,p+n);p+=n;
   const view=wire===2?null:new DataView(bytes.buffer,bytes.byteOffset,n);
   fn(t>>>3,wire===2?bytes:wire===5?view.getFloat32(0,true):view.getFloat64(0,true));
  }
 }
 return {integer,fields,more:()=>p<b.length};
}
const signed=v=>(v>>>1)^-(v&1);
function paths(bytes,extent){
 const r=reader(bytes),result=[];let x=0,y=0,path;
 while(r.more()){
  const c=r.integer(),type=c&7,n=c>>>3;
  if(type===7)continue;
  if(!n||!(type===1||type===2))throw Error('Invalid geometry');
  for(let i=0;i<n;i++){
   if(type===1){path=[];result.push(path);}
   x+=signed(r.integer());y+=signed(r.integer());
   path.push([x/extent,y/extent]);
  }
 }
 return result;
}
const roadWidth={motorway:15,trunk:13,primary:11,secondary:9,tertiary:8,minor:6,service:4,residential:6,street:6,track:3};
function classify(layer,t){
 if(t.brunnel==='tunnel'||+t.layer<0)return;
 const c=t.class;
 if(layer==='building')return ['building',Math.max(3,Math.min(320,+t.render_height||+t.height||7))];
 if(layer==='water')return ['water',7];
 if(layer==='waterway')return ['stream',c==='river'?15:c==='canal'?7:3];
 if(layer==='transportation')return Object.hasOwn(roadWidth,c)?['road',roadWidth[c]]:null;
 if(layer==='landuse'||layer==='landcover'||layer==='park'){
  if(['wood','forest'].includes(c))return ['forest',5];
  if(['grass','grassland','park','meadow','recreation_ground','scrub','garden','village_green'].includes(c))return ['grass',4];
  if(['farmland','farmyard','orchard','vineyard','plant_nursery','farm'].includes(c))return ['farm',3];
  if(['industrial','commercial','railway','retail'].includes(c))return ['urban',2];
  if(['residential','suburb','neighbourhood'].includes(c))return ['town',1];
  if(['rock','bare_rock','sand','beach','quarry','construction','brownfield'].includes(c))return ['soil',6];
 }
}
function decode(b,emit){
 reader(b).fields((id,layer)=>{
  if(id!==3)return;
  let name,extent=4096;const keys=[],values=[],features=[];
  reader(layer).fields((k,v)=>{
   if(k===1)name=decoder.decode(v);
   if(k===5)extent=v;
   if(k===2)features.push(v);
   if(k===3)keys.push(decoder.decode(v));
   if(k===4)reader(v).fields((f,a)=>values.push(f===1?decoder.decode(a):f===6?signed(a):a));
  });
  if(!['building','landcover','landuse','water','waterway','transportation','park'].includes(name)||!extent)return;
  for(const bytes of features){
   let geometry,type;const tag=Object.create(null);
   reader(bytes).fields((k,v)=>{
    if(k===2){
     const r=reader(v);
     while(r.more())tag[keys[r.integer()]]=values[r.integer()];
    }
    if(k===3)type=v;
    if(k===4)geometry=v;
   });
   const style=classify(name,tag);
   if(style&&geometry&&type===(['road','stream'].includes(style[0])?2:3))emit(...style,paths(geometry,extent));
  }
 });
}
function project(lat,lon,z){
 const n=2**z;
 return [(lon+180)/360*n,(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2*n];
}
function origin(route){
 const east=111320*Math.cos((route.projection_lat??route.lat)*Math.PI/180);
 return {
  tile:(x,y,z)=>project(+route.lat+y/111320,+route.lon+x/east,z),
  local:(a,b,z)=>[(a/2**z*360-180-route.lon)*east,
   (Math.atan(Math.sinh(Math.PI*(1-2*b/2**z)))*180/Math.PI-route.lat)*111320]
 };
}
function height(bytes,u,v){
 const pixel=(x,y)=>{
  const k=4*(Math.max(0,Math.min(255,x))+256*Math.max(0,Math.min(255,y)));
  return bytes[k]*256+bytes[k+1]+bytes[k+2]/256-32768;
 };
 const a=u*256-.5,b=v*256-.5,x=Math.floor(a),y=Math.floor(b),i=a-x,j=b-y;
 const z=(pixel(x,y)*(1-i)+pixel(x+1,y)*i)*(1-j)+(pixel(x,y+1)*(1-i)+pixel(x+1,y+1)*i)*j;
 return z>=-500&&z<=9000?z:null;
}
root.LandTiles={decode,origin,height,classify};
if(typeof module!=='undefined')module.exports=root.LandTiles;
})(globalThis);
