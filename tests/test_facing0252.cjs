const assert=require('node:assert/strict'),S=require('../static/scenery.js');
function canvas(){const text=[];return new Proxy({text,createLinearGradient:()=>({addColorStop(){}}),fillText(t){text.push(t)}},{get:(o,k)=>o[k]||(()=>{})});}
const point=(s,x=0,y=s,h=0)=>({s,x,y,h,z:0,ground:0,mode:'ground'});
const straight=S.create([point(0),point(1200)],[]),reverse=S.create([point(0,0,1200,Math.PI),point(1200,0,0,Math.PI)],[]);
let checks=0;const check=(name,fn)=>{fn();checks++;console.log('PASS '+name)};
function draw(scene,direction,objects){const c=canvas();S.draw(c,960,540,scene,{s:100,service_direction:direction,train:{length:141},wayside:objects});return c.text;}
const sig=(direction,name='號誌')=>({kind:'signal',name,type:'block',s:200,direction,side:'left',height:3,aspect:'green'});
const sign=(direction,type='speed_limit',value=60)=>({kind:'sign',type,value,s:250,direction,side:'right',height:2});
check('forward view hides reverse signal and speed sign text',()=>{const text=draw(straight,'forward',[sig('backward','不可見'),sign('backward')]);assert.ok(!text.includes('不可見'));assert.ok(!text.includes('60 限速'));});
check('reverse view hides forward signal and speed sign text',()=>{const text=draw(reverse,'backward',[sig('forward','不可見'),sign('forward')]);assert.ok(!text.includes('不可見'));assert.ok(!text.includes('60 限速'));});
check('applicable forward and both-way objects remain readable',()=>{const text=draw(straight,'forward',[sig('forward','順向'),sig('both','雙向'),sign('forward'),sign('both','kilometer',2)]);for(const t of ['順向','雙向','60 限速','2 km'])assert.ok(text.includes(t));});
check('applicable reverse and both-way objects remain readable',()=>{const text=draw(reverse,'backward',[sig('backward','逆向'),sig('both','雙向'),sign('backward')]);for(const t of ['逆向','雙向','60 限速'])assert.ok(text.includes(t));});
check('single-faced sign seen from behind on a returning curve has no text',()=>{
 const curve=S.create([point(0,0,0,0),point(100,0,100,0),point(500,200,300,Math.PI/2),point(900,0,250,Math.PI)],[]);
 const c=canvas();S.draw(c,960,540,curve,{s:100,service_direction:'forward',train:{length:141},wayside:[{...sig('forward','彎道背面'),s:900},{...sign('forward'),s:900}]});
 assert.ok(!c.text.includes('彎道背面'));assert.ok(!c.text.includes('60 限速'));
});
check('legacy objects without direction retain forward label behavior',()=>{const a=sig('forward','舊號誌');delete a.direction;assert.ok(draw(straight,'forward',[a]).includes('舊號誌'));});
console.log(`${checks} direction and facing checks passed`);
