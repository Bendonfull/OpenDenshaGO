'use strict';
const assert=require('node:assert/strict');let uploads=[],projection=[],mode=0,bound=null,current=[],serial=0,lostHandlers={},copied=0;
const gl=new Proxy({VERTEX_SHADER:35633,FRAGMENT_SHADER:35632,COMPILE_STATUS:35713,LINK_STATUS:35714,FLOAT:5126,ARRAY_BUFFER:34962,DYNAMIC_DRAW:35048,TRIANGLES:4,TEXTURE_2D:3553,RGBA:6408,UNSIGNED_BYTE:5121,TEXTURE_MIN_FILTER:10241,TEXTURE_MAG_FILTER:10240,LINEAR:9729,TEXTURE_WRAP_S:10242,TEXTURE_WRAP_T:10243,CLAMP_TO_EDGE:33071,DEPTH_TEST:2929,LEQUAL:515,CULL_FACE:2884,BLEND:3042,COLOR_BUFFER_BIT:16384,DEPTH_BUFFER_BIT:256,SRC_ALPHA:770,ONE_MINUS_SRC_ALPHA:771,
 createShader:()=>({}),getShaderParameter:()=>true,createProgram:()=>({}),getProgramParameter:()=>true,createBuffer:()=>({}),getUniformLocation:(_,n)=>n,getAttribLocation:(_,n)=>['position','color','texcoord'].indexOf(n),createTexture:()=>++serial,
 uniform4f:(_,a,b,c,d)=>projection=[a,b,c,d],uniform1f:(_,v)=>mode=v,bindTexture:(_,t)=>bound=t,bufferData:(_,data)=>{
  if(mode){current=Array.from(data);return}
  // Expand the packed stream for the original projection and lamp checks.
  assert.ok(data instanceof Uint8Array);
  const src=new Float32Array(data.buffer,data.byteOffset,data.length/4);
  current=[];
  for(let i=0;i<data.length;i+=16){
   current.push(src[i/4],src[i/4+1],src[i/4+2],data[i+12]/255,data[i+13]/255,data[i+14]/255,data[i+15]/255,0,0);
  }
 },drawArrays:()=>uploads.push({data:current,texture:mode?bound:null}),texImage2D:()=>{},
},{get:(o,k)=>o[k]??(()=>{})});
let requested=[],getCount=0;global.document={createElement:()=>({width:960,height:540,getContext:(type,attr)=>type==='webgl'?(requested.push(attr),getCount++,gl):null,addEventListener:(n,f)=>lostHandlers[n]=f})};require('../static/scenery_webgl.js');
const c={canvas:{width:960},drawImage(){copied++}},items=[{type:'face',vs:[{x:-1,y:-1,z:8},{x:1,y:-1,z:8},{x:1,y:1,z:8},{x:-1,y:1,z:8}],color:'#ff0000',depth:8},{type:'face',vs:[{x:-1,y:-1,z:4},{x:1,y:-1,z:4},{x:1,y:1,z:4},{x:-1,y:1,z:4}],color:'#00ff00',depth:4,depthBias:.0001}];
assert.equal(RailWebGL.draw(c,960,540,items,{f:768,horizon:216,tint:c=>c}),true);assert.equal(copied,1);assert.ok(uploads[0].data[56]<4&&uploads[0].data[56]>3.99,'lamp faces stay ahead of the shell in the depth buffer');assert.equal(uploads[0].data.length,108);assert.ok(uploads[0].data.every(Number.isFinite));assert.ok(projection.every(Number.isFinite));
assert.equal(RailWebGL.draw(c,960,540,items,{f:768,horizon:216,tint:c=>c}),true);assert.equal(getCount,1,'reuse GL context');lostHandlers.webglcontextlost({preventDefault(){}});assert.equal(RailWebGL.draw(c,960,540,items,{f:768,horizon:216,tint:c=>c}),false);lostHandlers.webglcontextrestored();assert.equal(RailWebGL.draw(c,960,540,items,{f:768,horizon:216,tint:c=>c}),true);assert.equal(getCount,2);
assert.deepEqual(uploads[0].data.slice(3,7),[1,0,0,1]);
assert.deepEqual(uploads[0].data.slice(57,61),[0,1,0,1]);
const opts={f:768,horizon:216,tint:c=>c,power:'high-performance',antialias:false};
assert.ok(RailWebGL.draw(c,960,540,items,opts));
assert.equal(requested.at(-1).powerPreference,'high-performance');
assert.equal(requested.at(-1).antialias,false);
const before=getCount;assert.ok(RailWebGL.draw(c,960,540,items,opts));
assert.equal(getCount,before);
assert.ok(RailWebGL.draw(c,960,540,items,{...opts,power:'low-power'}));
assert.equal(requested.at(-1).powerPreference,'low-power');
global.document.createElement=()=>({getContext:()=>null});assert.equal(RailWebGL.draw({drawImage(){}},960,540,items,{f:768,horizon:216,tint:c=>c}),false);
console.log('PASS WebGL batch buffers, finite projection, context reuse, context loss/restoration and unavailable-GPU fallback');
if(process.env.GL_PACKET)require('fs').writeFileSync(process.env.GL_PACKET,JSON.stringify({projection,uploads}));
