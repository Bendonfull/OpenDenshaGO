import {mockGoogle} from './fixtures/mock_google_scene.mjs';
import {Window} from 'happy-dom';
import {fileURLToPath} from 'node:url';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../static/',import.meta.url));const w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})}, {get:(o,k)=>o[k]||(()=>{})});
w.HTMLCanvasElement.prototype.getContext=()=>ctx;
const overlayCanvas=w.document.getElementById('googleObjectsCanvas');
const overlayPaint=[], overlayText=[], overlayPath=[];
let cleared=0;
const overlayCtx=new Proxy({
 fill(){overlayPaint.push(this.fillStyle)},
 stroke(){overlayPaint.push(this.strokeStyle)},
 fillText(text){overlayText.push(text)},
 fillRect(_x,_y,width,height){assert.ok(width<850 && height<510,'overlay must not paint the whole viewport')},
 moveTo(x,y){overlayPath.push([x,y])},
 lineTo(x,y){overlayPath.push([x,y])},
 clearRect(){overlayPaint.length=overlayText.length=overlayPath.length=0;cleared++},
}, {get:(o,k)=>o[k]||(()=>{})});
overlayCanvas.getContext=()=>overlayCtx;
for(const el of w.document.querySelectorAll('canvas')){Object.defineProperty(el,'clientWidth',{get:()=>850});Object.defineProperty(el,'clientHeight',{get:()=>510});el.getBoundingClientRect=()=>({left:0,top:0,width:850,height:510});el.setPointerCapture=()=>{};el.hasPointerCapture=()=>false;el.releasePointerCapture=()=>{}}
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};
w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
w.localStorage.setItem('rail-render',JSON.stringify({backend:'canvas',fps:30}));
const fixture=JSON.parse(fs.readFileSync(new URL('ui_fixture.json',import.meta.url)));
w.fetch=async(url,options)=>({ok:true,json:async()=>url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')?structuredClone(fixture.state):({profile:[],length:0})});
const context=vm.createContext(w);for(const file of ['geometry.js','scenery.js','google_scene.js','app.js','elevation.js','editor.js','processing.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
await w.init();assert.equal(w.document.querySelector('#toast').textContent,'');


let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
vm.runInContext('let testFrame=0',context);
vm.runInContext("profile=[{s:0,x:0,y:0,z:0,ground:0,h:0,mode:'absolute'},{s:100,x:0,y:100,z:0,ground:0,h:0,mode:'absolute'},{s:200,x:0,y:200,z:0,ground:30,h:0,mode:'absolute'},{s:500,x:0,y:500,z:0,ground:30,h:0,mode:'absolute'},{s:600,x:0,y:600,z:0,ground:0,h:0,mode:'absolute'},{s:1000,x:0,y:1000,z:0,ground:0,h:0,mode:'absolute'}];state.service_stations=[];state.s=350;render(testFrame+=100)",context);
check('renderer loaded and tunnel shading active',()=>{assert.equal(w.document.querySelector('#tunnel').style.display,'block');assert.ok(+w.document.querySelector('#tunnel').style.opacity>0)});
const shade=+w.document.querySelector('#tunnel').style.opacity;
vm.runInContext('update();render(testFrame+=100)',context);
check('HUD polling does not replace distance-based fade',()=>assert.equal(+w.document.querySelector('#tunnel').style.opacity,shade));
vm.runInContext('state.s=580;render(testFrame+=100)',context);
check('near exit progressively removes gray',()=>assert.ok(+w.document.querySelector('#tunnel').style.opacity<shade));
vm.runInContext('state.s=700;render(testFrame+=100)',context);
check('outside clears overlay',()=>assert.equal(w.document.querySelector('#tunnel').style.display,'none'));
const google = mockGoogle(w);
await w.document.getElementById('realBtn').onclick();
vm.runInContext('state.s=350;render(testFrame+=100)',context);
check('Google keeps drawing a gray driving view underground',()=>{
 assert.equal(w.document.querySelector('#cesium').style.display,'block');
 assert.equal(w.document.querySelector('#viewport').classList.contains('googleTunnel'),true);
 assert.equal(google.renders,1);
});
const switches=[...w.document.querySelectorAll('[data-google-layer]')];
const followGround=w.document.getElementById('googleFollowGround');
const setFollowGround=enabled=>{
 followGround.checked=enabled;
 followGround.dispatchEvent(new w.Event('change'));
 assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).googleFollowGround,enabled);
};
const badge=w.document.getElementById('googleObjectsBadge');
const show=layer=>{
 for(const input of switches){
  input.checked=input.dataset.googleLayer===layer;
  input.dispatchEvent(new w.Event('change'));
 }
 vm.runInContext('render(testFrame+=100)',context);
};
check('Google simulation layers default to off',()=>{
 assert.equal(switches.length,5);
 assert.ok(switches.every(input=>!input.checked));
 assert.ok(overlayCanvas.hidden&&badge.hidden);
});
check('An older render preference defaults to independent Google ground height',()=>{
 assert.equal(followGround.checked,true);
});
vm.runInContext(`state.service_stations=[{name:'測試月台',center:425,platform:68,platform_side:'right'}];
state.wayside=[{kind:'signal',name:'出發號誌',side:'left',s:390,height:3,aspect:'green'},
 {kind:'sign',type:'speed_limit',side:'right',s:385,height:2,value:60}];`,context);
const colors={platforms:'#c6c3ad',tracks:'#d7dcd7',signals:'#57ff80',signs:'#ffffff',stopLines:'#ffdc78'};
for(const [layer,color] of Object.entries(colors))check('Google overlay isolates '+layer,()=>{
 const before=cleared;
 show(layer);
 assert.ok(!overlayCanvas.hidden&&!badge.hidden);
 assert.equal(cleared,before+1);
 assert.ok(overlayPaint.includes(color),overlayPaint.slice(0,20).join(', '));
 for(const other of Object.values(colors))if(other!==color)assert.ok(!overlayPaint.includes(other),other);
 assert.equal(JSON.parse(w.localStorage.getItem('rail-render')).googleLayers[layer],true);
});
check('Google background altitude and track overlay are independent in a tunnel',()=>{
 setFollowGround(false);
 const render=()=>vm.runInContext('render(testFrame+=100)',context);
 const datum=w.document.querySelector('#googleHeightDatum'), offset=w.document.querySelector('#googleHeightAdjust');
 const mode=w.document.querySelector('#googleViewMode');
 datum.value='ellipsoid';offset.value='0';
 show('signs');
 const before=JSON.stringify(overlayPath);
 assert.ok(overlayPath.length>0);
 assert.equal(google.lastPose.destination.height,33);
 assert.equal(w.document.querySelector('#tunnel').style.display,'none');
 offset.value='70';
 render();
 assert.equal(google.lastPose.destination.height,103);
 assert.equal(JSON.stringify(overlayPath),before);
 mode.value='surface';
 render();
 assert.equal(google.lastPose.orientation.pitch,-Math.PI/2);
 assert.ok(google.lastPose.destination.height>300);
 assert.equal(JSON.stringify(overlayPath),before);
 mode.value='auto';offset.value='0';
 vm.runInContext('profile=profile.map(p=>p.s===500?{...p,z:-12}:p)',context);
 render();
 assert.equal(google.lastPose.destination.height,33);
 assert.equal(vm.runInContext('getScenery().sample(350).z',context),-6);
 assert.notEqual(JSON.stringify(overlayPath),before,'a real track grade changes the projection');
 show('stopLines');
 assert.match(overlayText.join(' '),/停車線/);
});
check('Turning the simulation layers off removes the canvas and badge',()=>{
 show(null);
 assert.ok(overlayCanvas.hidden&&badge.hidden);
 assert.ok(Object.values(JSON.parse(w.localStorage.getItem('rail-render')).googleLayers).every(value=>!value));
});
vm.runInContext('state.s=700;render(testFrame+=100)',context);
check('Google view returns to color and uses the Google camera outside when unchecked',()=>{
 assert.equal(w.document.querySelector('#cesium').style.display,'block');
 assert.equal(w.document.querySelector('#viewport').classList.contains('googleTunnel'),false);
 assert.equal(w.document.querySelector('#tunnel').style.display,'none');
 const rail=vm.runInContext('getScenery().baseSample(380)',context);
 const position=vm.runInContext('googleScene.overlayProjection(route).toCamera(getScenery().baseSample(380))',context);
 assert.ok(Math.abs(position.y-(rail.z-3))<.01,'the tunnel approach preserves geometry below ground');
});
check('Surface and elevated overlays stay aligned with the cab when the Google ground height changes',()=>{
 const render=()=>vm.runInContext('render(testFrame+=100)',context);
 const offset=w.document.querySelector('#googleHeightAdjust');
 const mode=w.document.querySelector('#googleViewMode');
 setFollowGround(true);
 vm.runInContext(`state.s=400; state.service_stations=[{name:'測試月台',center:470,platform:100,platform_side:'right'}];
 profile=[0,300,600,1000].map(s=>({s,x:0,y:s,z:42,ground:42,h:0,mode:'absolute'}));`,context);
 show('platforms');
 const tracks=switches.find(input=>input.dataset.googleLayer==='tracks');
 tracks.checked=true;
 tracks.dispatchEvent(new w.Event('change'));
 render();
 const surfaceView=JSON.stringify(overlayPath);
 assert.ok(overlayPaint.includes(colors.platforms) && overlayPaint.includes(colors.tracks));
 assert.ok(overlayPath.length>0);
 assert.equal(google.lastPose.destination.height,45);
 assert.equal(w.document.querySelector('#viewport').classList.contains('googleTunnel'),false);
 vm.runInContext('profile=profile.map(p=>({...p,ground:41}))',context);
 render();
 assert.equal(google.lastPose.destination.height,44);
 assert.ok(JSON.stringify(overlayPath)===surfaceView,'surface track and platform projection is unchanged');
 vm.runInContext('profile=profile.map(p=>({...p,ground:12}))',context);
 render();
 assert.equal(google.lastPose.destination.height,15);
 const elevatedView=JSON.stringify(overlayPath);
 vm.runInContext('profile=profile.map(p=>({...p,ground:16}))',context);
 render();
 assert.equal(google.lastPose.destination.height,19);
 assert.ok(JSON.stringify(overlayPath)===elevatedView,'elevated track and platform projection is unchanged');
 offset.value='55';
 mode.value='surface';
 render();
 assert.equal(google.lastPose.destination.height,294);
 assert.equal(google.lastPose.orientation.pitch,-Math.PI/2);
 assert.ok(JSON.stringify(overlayPath)===elevatedView,'overhead affects only the background');
 offset.value='0';
 mode.value='auto';
 setFollowGround(false);
 render();
 assert.equal(google.lastPose.destination.height,45);
 assert.equal(vm.runInContext('typeof googleScene.overlayProjection(route).toCamera',context),'function');
});
check('scene instructions and version shown',()=>assert.ok(w.document.querySelector('#help').textContent.includes('場景與隧道')));
console.log(`${count} scenery DOM checks passed`);
for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
