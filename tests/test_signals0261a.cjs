const assert=require('node:assert/strict'),S=require('../static/scenery.js');
let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
function canvas(){
 const faces=[];let path=[];return {faces,createLinearGradient:()=>({addColorStop(){}}),fillRect(){},beginPath(){path=[]},moveTo(x,y){path.push([x,y])},lineTo(x,y){path.push([x,y])},closePath(){},fill(){faces.push({color:this.fillStyle,path:structuredClone(path)})},stroke(){},fillText(){},save(){},restore(){},rect(){},clip(){},transform(){}};
}
function contains(poly,[x,y]){let inside=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){const a=poly[i],b=poly[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])inside=!inside}return inside;}
function points(radius=0,heading=0,mode='ground'){
 return Array.from({length:251},(_,i)=>{const s=i*6,a=radius?s/radius:0,x=radius?radius*(1-Math.cos(a)):0,y=radius?radius*Math.sin(a):s;return {s,x:234.567+x*Math.cos(heading)+y*Math.sin(heading),y:98765.432-x*Math.sin(heading)+y*Math.cos(heading),z:0,ground:mode==='underground'?20:0,h:heading+a,mode}});
}
function fixture({radius=0,heading=0,side='left',mode='ground',aspect='green',s=130,direction='forward',type='block'}={}){
 const scene=S.create(points(radius,heading,mode)),state={s:100,service_direction:direction,train:{length:141},wayside:[{kind:'signal',type,name:'號誌',s,side,height:3,aspect,direction}]};return {scene,state};
}
function lampCenter(scene,state,index){const obj=state.wayside[0],q=scene.sample(obj.s),eye=scene.sample(state.s),side=(obj.side==='left'?-1:1)*(scene.tunnelAt(obj.s)?2.65:3.1),dx=q.x+Math.cos(q.h)*side-eye.x,dy=q.y-Math.sin(q.h)*side-eye.y,z=dx*Math.sin(eye.h)+dy*Math.cos(eye.h);return [480+768*(dx*Math.cos(eye.h)-dy*Math.sin(eye.h))/z,216-768*(q.z+obj.height+.35-index*.25-eye.z-3)/z];}
function colorAt(c,p){return c.faces.findLast(f=>contains(f.path,p))?.color;}
const patterns={red:[[0,'#ff3434']],yellow:[[1,'#ffdf36']],double_yellow:[[1,'#ffdf36'],[3,'#ffdf36']],green:[[2,'#57ff80']],yellow_green:[[1,'#ffdf36'],[2,'#57ff80']],white:[[2,'#ffffff']]};

const {execFileSync}=require('node:child_process'),path=require('node:path');
const root=path.resolve(__dirname,'..');
const python=process.env.PYTHON||(process.platform==='win32'?'python':'python3');
const payload=JSON.parse(execFileSync(python,['-c',"import sys,json;sys.path.insert(0,'tests');from test_v0261a import render_fixture;print(json.dumps(render_fixture()))"],{cwd:root,encoding:'utf8',maxBuffer:8*1024*1024}));
const scene=S.create(payload.profile);
check('real engine pending -> active -> restored snapshots paint green -> yellow -> green',()=>{
 for(const [phase,aspect,index,color] of [['before','green',2,'#57ff80'],['active','yellow',1,'#ffdf36'],['restored','green',2,'#57ff80']]){
  const state=payload[phase];assert.equal(state.wayside[0].aspect,aspect);
  for(const quality of ['performance','balanced','high']){
   const c=canvas();S.draw(c,960,540,scene,state,{quality});
   assert.equal(colorAt(c,lampCenter(scene,state,index)),color,`${phase} ${quality}`);
  }
 }
 assert.equal(payload.active.wayside[0].aspect_source,'incident');
 assert.match(payload.active.wayside[0].aspect_reason,/限速 40/);
 assert.equal(payload.restored.wayside[0].aspect_source,'fixed');
});
check('real engine fault snapshot paints all four lamps dark',()=>{
 const state=payload.fault,c=canvas();assert.equal(state.wayside[0].aspect,'off');S.draw(c,960,540,scene,state);
 for(let i=0;i<4;i++)assert.equal(colorAt(c,lampCenter(scene,state,i)),'#344044');
});
check('real engine obstruction snapshot paints red before the player applies EB',()=>{
 const state=payload.obstacle,c=canvas();assert.equal(state.emergency,false);assert.equal(state.wayside[0].aspect,'red');
 S.draw(c,960,540,scene,state);assert.equal(colorAt(c,lampCenter(scene,state,0)),'#ff3434');
 assert.match(state.wayside[0].aspect_reason,/軌道異物/);
});
console.log(`${count} 0.2.6.1a engine-to-canvas signal checks passed`);
