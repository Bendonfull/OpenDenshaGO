const assert=require('node:assert/strict'),S=require('../static/scenery.js');
let checks=0;const check=(name,fn)=>{fn();checks++;console.log('PASS '+name)};
function canvas(){
 const commands=[],stack=[];let path=[],matrix=[1,0,0,1,0,0];
 const c={commands,fillStyle:'',strokeStyle:'',createLinearGradient:()=>({addColorStop(){}}),
  beginPath(){path=[]},moveTo(x,y){path.push([x,y])},lineTo(x,y){path.push([x,y])},closePath(){},
  rect(x,y,w,h){path=[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]},
  fillRect(...coords){commands.push({type:'rect',color:this.fillStyle,coords})},
  fill(){commands.push({type:'face',color:this.fillStyle,path:structuredClone(path)})},
  stroke(){commands.push({type:'line',color:this.strokeStyle,path:structuredClone(path)})},
  clip(){this.clipPath=structuredClone(path)},
  save(){stack.push({matrix:[...matrix],fillStyle:this.fillStyle,strokeStyle:this.strokeStyle,clipPath:this.clipPath})},
  restore(){const x=stack.pop();matrix=x.matrix;Object.assign(this,x);delete this.matrix},
  transform(a,b,c,d,e,f){const [A,B,C,D,E,F]=matrix;matrix=[A*a+C*b,B*a+D*b,A*c+C*d,B*c+D*d,A*e+C*f+E,B*e+D*f+F]},
  fillText(text,x,y,maxWidth){const [a,b,c,d,e,f]=matrix;commands.push({type:'text',text,color:this.fillStyle,p:[a*x+c*y+e,b*x+d*y+f],clip:this.clipPath,matrix:[...matrix],maxWidth})}
 };return c;
}
const point=(s,h=0)=>({s,x:0,y:s,z:0,ground:0,h,mode:'ground'});
const scene=S.create([point(0),point(1500)],[]),state={s:100,service_direction:'forward',train:{length:141}};
const sign=(type,value)=>({kind:'sign',type,value,s:120,direction:'forward',side:'right',height:3});
function draw(objects,quality='high',model=scene,s=state){const c=canvas(),result=S.draw(c,960,540,model,{...s,wayside:objects},{quality});return {c,result};}
check('all ten sign types paint black lettering clipped to the white or construction face',()=>{
 for(const [type,value] of [['speed_limit',60],['speed_warning',50],['speed_release',80],['kilometer',17],['hectometer',300],['gradient',12],['stop_position'],['whistle'],['station_boundary'],['construction']]){
  const {c}=draw([sign(type,value)]),text=c.commands.find(x=>x.type==='text');assert.ok(text,type);assert.equal(text.color,'#000000');assert.equal(text.clip.length,4);assert.ok(text.matrix.some((v,i)=>v!==[1,0,0,1,0,0][i]));
  const xs=text.clip.map(p=>p[0]),ys=text.clip.map(p=>p[1]);assert.ok(text.p[0]>=Math.min(...xs)&&text.p[0]<=Math.max(...xs));assert.ok(text.p[1]>=Math.min(...ys)&&text.p[1]<=Math.max(...ys));
  assert.ok(!c.commands.some(x=>x.type==='rect'&&x.color==='#244047'));
 }
});
check('supports stop at the bottom edge on either side of the track',()=>{
 for(const side of ['left','right'])for(const kind of ['sign','signal']){
  const {c}=draw([{...sign('speed_limit',60),kind,side,name:'出發',aspect:'green'}]);
  const support=c.commands.find(x=>x.type==='line'&&x.color==='#aeb8b8');assert.ok(support);
  const face=c.commands.find(x=>x.type==='face'&&x.color===(kind==='sign'?'#ffffff':'#182528'));assert.ok(face);
  assert.ok(Math.abs(support.path.at(-1)[1]-Math.max(...face.path.map(p=>p[1])))<1e-8);
 }
});
check('signal names retain their upper label and lamp geometry',()=>{
 const {c}=draw([{...sign('block'),kind:'signal',name:'出發號誌',aspect:'green'}]),label=c.commands.find(x=>x.type==='text');
 assert.equal(label.text,'出發號誌');assert.equal(label.color,'#bfffd2');assert.ok(c.commands.some(x=>x.type==='rect'&&x.color==='#244047'));assert.ok(c.commands.some(x=>x.type==='face'&&x.color==='#57ff80'));
});
check('the physical text scales with distance instead of becoming a floating minimum-size label',()=>{
 const near=draw([sign('speed_limit',60)]).c.commands.find(x=>x.type==='text');
 const far=draw([{...sign('speed_limit',60),s:180}]).c.commands.find(x=>x.type==='text');assert.ok(Math.abs(near.matrix[0])>Math.abs(far.matrix[0])*3.9);
});
check('opposite-direction and single-faced backs remain blank',()=>{
 assert.ok(!draw([{...sign('speed_limit',60),direction:'backward'}]).c.commands.some(x=>x.type==='text'));
 const back=S.create([point(0),{...point(120),h:Math.PI}, {...point(1500),h:Math.PI}],[]);
 assert.ok(!draw([sign('speed_limit',60)],'high',back).c.commands.some(x=>x.type==='text'));
});
check('quality presets reduce geometry while retaining nearby signs and station/portal boundaries',()=>{
 const results={};for(const quality of ['high','balanced','performance']){const {c,result}=draw([sign('speed_limit',60)],quality);results[quality]=result;assert.ok(c.commands.some(x=>x.text==='60 限速'));}
 assert.ok(results.performance.cells<results.balanced.cells);assert.ok(results.balanced.cells<results.high.cells);assert.ok(results.performance.primitives<results.high.primitives);
 const tunnel=S.create([point(0),{...point(240),mode:'underground'},{...point(780),mode:'underground'},point(900),point(1500)],[{center:400,platform:150,platform_side:'both',name:'站'}]);
 for(const quality of ['high','balanced','performance']){const {c}=draw([sign('kilometer',17)],quality,tunnel);for(const cmd of c.commands)for(const p of cmd.path||[])assert.ok(p.every(Number.isFinite));assert.ok(c.commands.some(x=>x.color==='#aab9b7'));}
});
console.log(`${checks} 0.2.5.3a scenery checks passed`);
