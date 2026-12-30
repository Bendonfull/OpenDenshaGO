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
check('lit lamps remain visible after shell drawing on straight/curved forward and reverse views',()=>{
 for(const radius of [0,180,-180,420,-420,1200])for(const heading of [0,.37,2.1,Math.PI])for(const side of ['left','right'])for(const direction of ['forward','backward']){
  const {scene,state}=fixture({radius,heading,side,direction}),c=canvas();S.draw(c,960,540,scene,state,{quality:'balanced'});
  assert.equal(colorAt(c,lampCenter(scene,state,2)),'#57ff80',JSON.stringify({radius,heading,side,direction}));
 }
});
check('all six illuminated aspects survive the final scene composition at every quality',()=>{
 for(const quality of ['performance','balanced','high'])for(const [aspect,lit] of Object.entries(patterns))for(const mode of ['ground','underground']){
  const {scene,state}=fixture({radius:-420,heading:.37,side:'right',aspect,mode}),c=canvas();S.draw(c,960,540,scene,state,{quality});
  for(const [index,color] of lit)assert.equal(colorAt(c,lampCenter(scene,state,index)),color,`${quality} ${aspect} ${mode}`);
 }
});
check('explicit off is the only aspect with all four lamp centers unlit',()=>{
 const {scene,state}=fixture({aspect:'off',radius:420,heading:2.1}),c=canvas();S.draw(c,960,540,scene,state);
 for(let i=0;i<4;i++)assert.equal(colorAt(c,lampCenter(scene,state,i)),'#344044');
});
check('a stopped departure can redraw red to permissive and back without camera movement',()=>{
 const {scene,state}=fixture({type:'departure',aspect:'red',radius:180,heading:Math.PI});
 for(const aspect of ['red','yellow','double_yellow','yellow_green','green','red']){
  state.wayside[0].aspect=aspect;const c=canvas();S.draw(c,960,540,scene,state);
  for(const [index,color] of patterns[aspect])assert.equal(colorAt(c,lampCenter(scene,state,index)),color,aspect);
 }
});
check('nearer signal heads still occlude farther lamps and quality distance culling remains active',()=>{
 const pts=[{s:0,x:0},{s:100,x:0},{s:120,x:0},{s:140,x:-3.1},{s:1500,x:-3.1}].map(p=>({...p,y:p.s,z:0,ground:0,h:0,mode:'ground'}));
 const blocked=S.create(pts),bs={s:100,train:{length:141},wayside:[{kind:'signal',s:140,name:'far',side:'left',height:3,aspect:'green'},{kind:'signal',s:120,name:'near',side:'left',height:3,aspect:'off'}]},bc=canvas();
 S.draw(bc,960,540,blocked,bs);assert.ok(['#182528','#344044'].includes(colorAt(bc,lampCenter(blocked,bs,2))));
 const {scene,state}=fixture({s:1250}),c=canvas();S.draw(c,960,540,scene,state,{quality:'performance'});
 assert.ok(!c.faces.some(f=>['#ff3434','#57ff80','#ffdf36'].includes(f.color)));
});
console.log(`${count} 0.2.5.3b composed-signal checks passed`);
