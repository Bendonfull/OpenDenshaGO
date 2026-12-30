const assert=require('node:assert/strict'),S=require('../static/scenery.js');
const {execFileSync}=require('node:child_process');
const weather=JSON.parse(execFileSync('python',['-c',"import json;from environment import WEATHER;print(json.dumps(WEATHER))"],{cwd:require('node:path').join(__dirname,'..'),encoding:'utf8'}));
function canvas(){const commands=[];let path=[];return{commands,createLinearGradient(){return{stops:[],addColorStop(at,color){this.stops.push([at,color]);}}},fillRect(...coords){commands.push({type:'rect',coords,color:this.fillStyle});},beginPath(){path=[];},moveTo(...p){path.push(p);},lineTo(...p){path.push(p);},closePath(){},fill(){commands.push({type:'poly',coords:path.slice(),color:this.fillStyle});},stroke(){commands.push({type:'line',coords:path.slice(),color:this.strokeStyle});},fillText(text,x,y){commands.push({type:'text',text,coords:[x,y],color:this.fillStyle});},save(){},restore(){},rect(){},clip(){},transform(){}};}
const points=[0,1000,2000].map(s=>({s,x:0,y:s,z:12,ground:0,h:0,mode:'elevated'}));
const scene=S.create(points,[]),state={s:100,train:{length:141},wayside:[{kind:'signal',type:'block',id:'far',name:'遠方號誌',s:700,side:'left',height:3,aspect:'green',control:'fixed'}]};
function draw(environment,model=scene){const c=canvas(),result=S.draw(c,960,540,model,{...state,environment},{quality:'balanced'});return{commands:JSON.parse(JSON.stringify(c.commands)),result};}
const original=draw();
assert.deepEqual(draw({enabled:false,...weather.fog}).commands,original.commands);
console.log('PASS disabled weather preserves every original drawing command');
const fog=draw({enabled:true,weather:'fog',...weather.fog});
assert.ok(fog.result.cells<original.result.cells);assert.ok(fog.result.faces<original.result.faces);
assert.notDeepEqual(fog.commands,original.commands);
console.log('PASS core fog uses coarser distant geometry and fades scenery colors');
for(const [key,w] of Object.entries(weather)){const view=draw({enabled:true,weather:key,...w});for(const cmd of view.commands){assert.ok(cmd.coords.flat().every(Number.isFinite));if(typeof cmd.color==='string')assert.ok(!cmd.color.includes('NaN'));}}
console.log('PASS five weather profiles produce finite scene geometry');
const tunnel=S.create(points.map(p=>({...p,z:-12,mode:'underground'})),[]);
assert.deepEqual(draw({enabled:true,weather:'fog',...weather.fog},tunnel).commands,draw(undefined,tunnel).commands);
console.log('PASS tunnel scenery keeps its original interior visibility');
