const assert=require('node:assert/strict'),S=require('../static/scenery.js');
function canvas(){const commands=[];let path=[];return {commands,fillStyle:'',strokeStyle:'',lineWidth:1,createLinearGradient(){return {stops:[],addColorStop(at,color){this.stops.push([at,color])}}},fillRect(x,y,w,h){commands.push({type:'rect',coords:[x,y,w,h],color:this.fillStyle})},beginPath(){path=[]},moveTo(x,y){path.push([x,y])},lineTo(x,y){path.push([x,y])},closePath(){},fill(){commands.push({type:'poly',coords:path.slice(),color:this.fillStyle})},stroke(){commands.push({type:'line',coords:path.slice(),color:this.strokeStyle,width:this.lineWidth})},fillText(text,x,y){commands.push({type:'text',text,coords:[x,y],color:this.fillStyle})},save(){},restore(){},rect(){},clip(){}};}

let count=0;
for(const underground of [false,true])for(const side of ['left','right','both']){
 const points=[0,1000].map(s=>({s,x:0,y:s,z:0,ground:underground?20:0,h:0,mode:underground?'underground':'ground'}));
 const st={name:'Station',center:350,platform:200,platform_side:side};const c=canvas();S.draw(c,960,540,S.create(points,[st]),{s:300,train:{length:141}});
 const faces=c.commands.filter(x=>x.type==='poly'&&x.color==='#c6c3ad');assert.ok(faces.length>0);
 const centers=faces.map(x=>x.coords.reduce((s,p)=>s+p[0],0)/x.coords.length);
 if(side==='left')assert.ok(centers.every(x=>x<480));if(side==='right')assert.ok(centers.every(x=>x>480));if(side==='both')assert.ok(centers.some(x=>x<480)&&centers.some(x=>x>480));
 console.log('PASS '+(underground?'underground ':'surface ')+side);count++;
}
console.log(`${count} platform geometry checks passed`);
