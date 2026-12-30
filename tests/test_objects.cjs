const assert=require('node:assert/strict'),O=require('../static/objects.js'),G=require('../static/geometry.js'),S=require('../static/scenery.js');
let checks=0;const check=(name,fn)=>{fn();checks++;console.log('PASS '+name)};
const make=()=>O.ensure({lat:25,lon:121,heading:0,terrain:[[0,0],[4000,0]],segments:[{id:'a',length:1000,radius:0,mode:'ground'},{id:'b',length:2000,radius:0,mode:'ground'}],stations:[],objects:[{id:'sig',name:'號誌',kind:'signal',type:'block',s:1500,direction:'both',side:'left',height:3,aspect:'red',control:'manual'}]});
check('identity survives JSON roundtrip and repeated normalization',()=>{const d=make(),copy=JSON.parse(JSON.stringify(d));assert.deepEqual(O.ensure(copy),d)});
check('length changes follow local proportion and earlier segment shifts',()=>{const before=make(),after=structuredClone(before);after.segments[0].length=1500;after.segments[1].length=3000;O.reconcile(before,after);assert.equal(after.objects[0].s,2250);assert.equal(after.objects[0].id,'sig')});
check('prepend straight and signed arcs preserve geographic object position',()=>{for(const radius of [0,400,-400]){const before=make(),after=G.prepend(before,200,radius);O.reconcile(before,after);assert.equal(after.objects[0].s,1700);const a=G.profile(before).find(p=>p.s===1500),points=G.profile(after);let b=points.find(p=>p.s===1700);if(!b){const piece=G.geometry(after).pieces[2];b={...G.at(piece,500)};b.lat=after.lat+b.y/111320;b.lon=after.lon+b.x/(111320*Math.cos(after.projection_lat*Math.PI/180));}assert.ok(Math.abs(a.lat-b.lat)<1e-9);assert.ok(Math.abs(a.lon-b.lon)<1e-9);}});
check('deleted anchor becomes orphan and remains orphan on later edit',()=>{const a=make(),b=structuredClone(a);b.segments.pop();O.reconcile(a,b);assert.equal(b.objects[0].anchor.orphaned,true);const c=structuredClone(b);c.name='other';O.reconcile(b,c);assert.equal(c.objects[0].anchor.orphaned,true)});
check('explicit movement overrides old anchor',()=>{const a=make(),b=structuredClone(a);b.objects[0].s=200;O.reconcile(a,b);assert.equal(b.objects[0].anchor.segment_id,'a');assert.equal(b.objects[0].anchor.offset_m,200)});
check('split result already mapped to new segment IDs stays at correct chainage',()=>{const a=make(),b=structuredClone(a);b.segments=[{...a.segments[0]},{id:'left',length:700,radius:0,mode:'ground'},{id:'right',length:1300,radius:0,mode:'ground'}];b.objects[0].anchor=O.anchorAt(b,b.objects[0].s);O.reconcile(a,b);assert.equal(b.objects[0].s,1500);assert.equal(b.objects[0].anchor.segment_id,'left')});
check('end extension does not shift earlier objects',()=>{const a=make(),b=structuredClone(a);b.segments.push({id:'end',length:500,radius:0,mode:'ground'});O.reconcile(a,b);assert.equal(b.objects[0].s,1500)});
check('future schema rejected',()=>assert.throws(()=>O.ensure({...make(),schema_version:99})));
function canvas(){const commands=[];let path=[];return {commands,createLinearGradient:()=>({addColorStop(){}}),fillRect(...xy){commands.push({type:'rect',color:this.fillStyle,xy})},beginPath(){path=[]},moveTo(...xy){path.push(xy)},lineTo(...xy){path.push(xy)},closePath(){},fill(){commands.push({type:'poly',color:this.fillStyle,xy:path.flat()})},stroke(){commands.push({type:'line',color:this.strokeStyle,xy:path.flat()})},fillText(text,...xy){commands.push({type:'text',text,xy})},save(){},restore(){},rect(){},clip(){},transform(){}};}
check('all seven aspects render finite colored lamps and signs in scene',()=>{const points=[0,1500].map(s=>({s,x:0,y:s,z:0,ground:0,h:0,mode:'ground'})),scene=S.create(points,[]);for(const [aspect] of Object.entries(O.aspects)){const c=canvas();S.draw(c,960,540,scene,{s:100,train:{length:141},wayside:[{kind:'signal',name:'號誌',s:180,side:'left',height:3,aspect},{kind:'sign',type:'speed_limit',s:220,side:'right',height:2,value:60}]});assert.ok(c.commands.some(x=>x.text==='60 限速'));for(const item of c.commands)assert.ok(item.xy.every(Number.isFinite));if(aspect==='red')assert.ok(c.commands.some(x=>x.color==='#ff3434'));if(aspect==='green')assert.ok(c.commands.some(x=>x.color==='#57ff80'));}});
check('release board displays the numeric speed in both renderer inputs',()=>{
 const points=[0,1500].map(s=>({s,x:0,y:s,z:0,ground:0,h:0,mode:'ground'})),scene=S.create(points,[]),c=canvas();
 const state={s:100,train:{length:141},wayside:[{kind:'sign',type:'speed_release',s:190,side:'right',height:2,value:120}]};
 S.draw(c,960,540,scene,state,{backend:'canvas'});
 assert.ok(c.commands.some(x=>x.text==='120'));
 assert.ok(!c.commands.some(x=>x.text?.includes('解除')));
 global.RailWebGL={draw(_c,_w,_h,items){
  assert.ok(items.some(item=>item.type==='face'&&item.text==='120'));
  return true;
 }};
 try{assert.equal(S.draw(c,960,540,scene,state,{backend:'auto'}).backend,'webgl');}
 finally{delete global.RailWebGL;}
});
console.log(`${checks} object geometry/scene checks passed`);
