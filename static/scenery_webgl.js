/* 0.3.2.3c: depth-buffered rasterizer for the built-in Canvas scene. No external assets. */
(function(root){
'use strict';
const states=new WeakMap();
function gpuName(gl){
 try{
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  return (ext&&gl.getParameter(ext.UNMASKED_RENDERER_WEBGL))||gl.getParameter(gl.RENDERER)||'瀏覽器未提供名稱';
 }catch{return '瀏覽器未提供名稱'}
}
function release(c){
 const old=states.get(c);states.delete(c);
 if(!old)return;
 old.retired=true;
 try{old.gl.getExtension('WEBGL_lose_context')?.loseContext()}catch{}
}
const vertex=`attribute vec3 position;attribute vec4 color;attribute vec2 texcoord;uniform vec4 projection;varying vec4 vColor;varying vec2 vUV;void main(){float z=position.z;gl_Position=vec4(position.x*projection.x,position.y*projection.y+projection.z*z,1.000100005*z-.300015001,z);vColor=color;vUV=texcoord;}`;
const fragment=`precision mediump float;varying vec4 vColor;varying vec2 vUV;uniform sampler2D image;uniform float textured;void main(){vec4 c=vColor;if(textured>0.5)c*=texture2D(image,vUV);if(c.a<0.05)discard;gl_FragColor=c;}`;
function create(powerPreference,antialias){
 const canvas=root.document.createElement('canvas'),gl=canvas.getContext('webgl',{alpha:true,antialias,powerPreference,premultipliedAlpha:true});
 if(!gl||typeof gl.createShader!=='function')return null;
 const shader=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('shader');return s;};
 const vs=shader(gl.VERTEX_SHADER,vertex),fs=shader(gl.FRAGMENT_SHADER,fragment),program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);gl.deleteShader(vs);gl.deleteShader(fs);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('program');
 const state={canvas,gl,program,buffer:gl.createBuffer(),textures:new Map(),lost:false,name:gpuName(gl),powerPreference,antialias,bytes:new Uint8Array(262144),decal:new Float32Array(54)};
 canvas.addEventListener('webglcontextlost',e=>{if(!state.retired)e.preventDefault();state.lost=true;if(!state.retired&&root.dispatchEvent)root.dispatchEvent(new Event('rail-gpu-change'));});canvas.addEventListener('webglcontextrestored',()=>{state.rebuild=true;if(!state.retired&&root.dispatchEvent)root.dispatchEvent(new Event('rail-gpu-change'));});
 state.projection=gl.getUniformLocation(program,'projection');state.textured=gl.getUniformLocation(program,'textured');state.image=gl.getUniformLocation(program,'image');
 state.attributes=['position','color','texcoord'].map(n=>gl.getAttribLocation(program,n));return state;
}
function draw(c,w,h,items,view){
 let s=states.get(c);
 try{
  const power=view.power||'default',aa=view.antialias!==false;
  if(s&&(s.rebuild||s.powerPreference!==power||s.antialias!==aa)){release(c);s=undefined}
  if(s===undefined){s=create(power,aa);states.set(c,s);}
  if(!s||s.lost||w<=0||h<=0)return false;
  const {gl,canvas}=s,dpr=Math.min(2,(c.canvas?.width||w)/w);
  const W=Math.max(1,Math.round(w*dpr)),H=Math.max(1,Math.round(h*dpr));if(canvas.width!==W)canvas.width=W;if(canvas.height!==H)canvas.height=H;
  gl.viewport(0,0,canvas.width,canvas.height);gl.useProgram(s.program);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.depthMask(true);gl.disable(gl.CULL_FACE);gl.disable(gl.BLEND);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.uniform4f(s.projection,2*view.f/w,2*view.f/h,1-2*view.horizon/h,0);gl.uniform1i(s.image,0);gl.bindBuffer(gl.ARRAY_BUFFER,s.buffer);
  // Opaque geometry needs only xyz and normalized RGBA. Keep UVs in the
  // small, separate decal stream. Reuse the staging area across frames.
  const [pos,col,uv]=s.attributes;
  gl.enableVertexAttribArray(pos);gl.vertexAttribPointer(pos,3,gl.FLOAT,false,16,0);
  gl.enableVertexAttribArray(col);gl.vertexAttribPointer(col,4,gl.UNSIGNED_BYTE,true,16,12);
  gl.disableVertexAttribArray(uv);gl.vertexAttrib2f(uv,0,0);
  let bytes=s.bytes,points=new Float32Array(bytes.buffer),count=0;
  const decals=[];
  const ink=view.tintRGB||((color,...args)=>{
   const c=view.tint(color,...args);
   return /^#[a-f0-9]{6}$/i.test(c)?parseInt(c.slice(1),16):0xffffff;
  });
  function reserve(n){
   if(count+n<=points.length)return;
   const next=new Uint8Array(Math.max(bytes.length*2,4*(count+n)));
   next.set(bytes);bytes=s.bytes=next;points=new Float32Array(next.buffer);
  }
  function vertex(x,y,z,color){
   points[count++]=x;points[count++]=y;points[count++]=z;
   const b=count++*4;
   bytes[b]=color>>16;bytes[b+1]=color>>8;bytes[b+2]=color;bytes[b+3]=255;
  }
  function put(p,k,color){vertex(p.x*k,p.y*k,p.z*k,color)}
  function emit(vs,color,k){
   reserve(12*(vs.length-2));
   if(vs.length<=4){
    put(vs[0],k,color);put(vs[1],k,color);put(vs[2],k,color);
    if(vs.length===4){put(vs[0],k,color);put(vs[2],k,color);put(vs[3],k,color)}
   }else{
    const indices=[];
    // Portal mountain masks are concave; a triangle fan would seal the opening.
    const pts=vs.map(v=>[v.x/v.z,v.y/v.z]),cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    let area=0;for(let i=0;i<pts.length;i++){const a=pts[i],b=pts[(i+1)%pts.length];area+=a[0]*b[1]-b[0]*a[1];}const sign=area>=0?1:-1,remaining=vs.map((_,i)=>i);
    for(let limit=vs.length*vs.length;remaining.length>2&&limit-->0;){let found=false;for(let k=0;k<remaining.length;k++){const a=remaining[(k+remaining.length-1)%remaining.length],b=remaining[k],c=remaining[(k+1)%remaining.length];if(sign*cross(pts[a],pts[b],pts[c])<=1e-12)continue;const inside=remaining.some(j=>j!==a&&j!==b&&j!==c&&sign*cross(pts[a],pts[b],pts[j])>1e-12&&sign*cross(pts[b],pts[c],pts[j])>1e-12&&sign*cross(pts[c],pts[a],pts[j])>1e-12);if(inside)continue;indices.push([a,b,c]);remaining.splice(k,1);found=true;break;}if(!found)break;}
    for(const triangle of indices)for(const j of triangle)put(vs[j],k,color);
   }
  }
  function face(item){
   emit(item.vs,ink(item.color,item.depth,item.glow?.45:item.wayside?.75:1,item.glow),1-(item.depthBias||0));
   if(item.text&&item.board?.every(p=>p.z>.15))decals.push({text:item.text,board:item.board,boardText:true,depth:item.depth});
  }
  for(const item of items){
   if(item.type==='face')face(item);
   else if(item.type==='signal')item.parts.forEach(face);
   else if(item.type==='line'){
    const {a,b}=item,dx=b.x/b.z-a.x/a.z,dy=b.y/b.z-a.y/a.z,length=Math.hypot(dx,dy)||1,half=Math.max(.5,Math.min(14,view.f*item.width/Math.max(1,item.depth)))/2/view.f;
    const nx=-dy/length*half,ny=dx/length*half;
    const color=ink(item.color,item.depth,item.wayside?.75:1);
    const ax=a.x+nx*a.z,ay=a.y+ny*a.z,bx=b.x+nx*b.z,by=b.y+ny*b.z;
    const cx=b.x-nx*b.z,cy=b.y-ny*b.z,dx2=a.x-nx*a.z,dy2=a.y-ny*a.z;
    reserve(24);
    vertex(ax,ay,a.z,color);vertex(bx,by,b.z,color);vertex(cx,cy,b.z,color);
    vertex(ax,ay,a.z,color);vertex(cx,cy,b.z,color);vertex(dx2,dy2,a.z,color);
   }else if(item.p)decals.push(item);
  }
  gl.uniform1f(s.textured,0);
  gl.bufferData(gl.ARRAY_BUFFER,bytes.subarray(0,count*4),gl.DYNAMIC_DRAW);
  gl.drawArrays(gl.TRIANGLES,0,count/4);
  if(decals.length){
   decals.sort((a,b)=>b.depth-a.depth);
   gl.enableVertexAttribArray(uv);
   gl.vertexAttribPointer(pos,3,gl.FLOAT,false,36,0);
   gl.vertexAttribPointer(col,4,gl.FLOAT,false,36,12);
   gl.vertexAttribPointer(uv,2,gl.FLOAT,false,36,28);
   gl.uniform1f(s.textured,1);
  }
  gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
  for(const item of decals){
   const key=(item.boardText?'board:':item.centered?'rail:':'label:')+item.text+':'+(item.color||'black');let texture=s.textures.get(key);
   if(!texture){
    if(s.textures.size>=128){const oldest=s.textures.keys().next().value;gl.deleteTexture(s.textures.get(oldest).id);s.textures.delete(oldest);}
    const image=root.document.createElement('canvas');image.width=item.boardText?320:item.centered?item.labelWidth*2.4:Math.min(1024,Math.max(128,item.text.length*32+16));image.height=item.boardText?210:48;
    const x=image.getContext('2d');if(!x)continue;
    x.fillStyle=item.boardText?'#ffffff':item.centered?'#192f38':'#244047';x.fillRect(0,0,image.width,image.height);x.fillStyle=item.boardText?'#000000':item.color;x.font=item.boardText?'bold 84px sans-serif':'28px sans-serif';x.textBaseline='middle';x.textAlign=item.boardText||item.centered?'center':'left';x.fillText(item.text,item.boardText?160:item.centered?image.width/2:6,image.height/2,image.width-12);
    const id=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,id);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);texture={id,width:image.width};s.textures.set(key,texture);
   }
   gl.bindTexture(gl.TEXTURE_2D,texture.id);let board=item.board;
   if(!board){const p=item.p,pixel=Math.max(9,Math.min(22,view.f*.22/item.depth)),scale=p.z/view.f,bw=(item.labelWidth||Math.min(220,texture.width/28*pixel))*scale,bh=20*scale,x=item.centered?p.x-bw/2:p.x;board=[{x,y:p.y-6*scale,z:p.z},{x:x+bw,y:p.y-6*scale,z:p.z},{x:x+bw,y:p.y+bh-6*scale,z:p.z},{x,y:p.y+bh-6*scale,z:p.z}];}
   const data=s.decal;
   let at=0;
   for(const j of [0,1,2,0,2,3]){
    const p=board[j];
    data[at++]=p.x*.99999;data[at++]=p.y*.99999;data[at++]=p.z*.99999;
    data[at++]=1;data[at++]=1;data[at++]=1;data[at++]=1;
    data[at++]=j===1||j===2?1:0;data[at++]=j<2?1:0;
   }
   gl.bufferData(gl.ARRAY_BUFFER,data,gl.DYNAMIC_DRAW);gl.drawArrays(gl.TRIANGLES,0,6);
  }
  gl.depthMask(true);c.drawImage(canvas,0,0,w,h);return true;
 }catch(e){release(c);states.set(c,null);return false;}
}
root.RailWebGL={draw,release,renderer:c=>states.get(c)?.name};
})(typeof window==='undefined'?globalThis:window);
