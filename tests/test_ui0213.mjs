import readFleet from './read_fleet.cjs';
import {Window} from 'happy-dom';
import {fileURLToPath} from 'node:url';import vm from 'node:vm';import fs from 'node:fs';import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../static/',import.meta.url));const w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(fs.readFileSync(root+'index.html','utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})}, {get:(o,k)=>o[k]||(()=>{})});
w.HTMLCanvasElement.prototype.getContext=()=>ctx;
for(const el of w.document.querySelectorAll('canvas')){Object.defineProperty(el,'clientWidth',{get:()=>850});Object.defineProperty(el,'clientHeight',{get:()=>510});el.getBoundingClientRect=()=>({left:0,top:0,width:850,height:510});el.setPointerCapture=()=>{};el.hasPointerCapture=()=>false;el.releasePointerCapture=()=>{}}
w.Option=function(text,value){const o=w.document.createElement('option');o.textContent=text;o.value=value;return o};
w.requestAnimationFrame=()=>0;w.setTimeout=()=>1;w.clearTimeout=()=>{};w.confirm=()=>true;
const fixture=JSON.parse(fs.readFileSync(new URL('ui_fixture.json',import.meta.url)));
w.fetch=async(url,options)=>({ok:true,json:async()=>url.endsWith('/init')?structuredClone(fixture):url.endsWith('/state')?structuredClone(fixture.state):({profile:[],length:0})});
const context=vm.createContext(w);for(const file of ['geometry.js','scenery.js','app.js','elevation.js','editor.js','processing.js'])vm.runInContext(fs.readFileSync(root+file,'utf8'),context,{filename:file});
await w.init();assert.equal(w.document.querySelector('#toast').textContent,'');




vm.runInContext("updateRadar({restrictions:[{distance:1303,limit:80,release:true}],target:null})",context);
let radar=w.document.querySelector('#radar');
assert.ok(radar.textContent.includes('1303 m'));
assert.ok(radar.textContent.includes('可提速點（已含車長）'));
assert.equal(Number(radar.querySelector('circle').getAttribute('cy')),240-1303/5000*220);
console.log('PASS release label and marker use already shifted distance');
vm.runInContext("updateRadar({restrictions:[{distance:1795,limit:40,release:false}],target:null})",context);
assert.ok(radar.textContent.includes('1795 m'));
assert.ok(!radar.textContent.includes('已含車長'));
console.log('PASS reduction keeps original distance');
assert.ok(w.document.querySelector('.brand').textContent.includes(JSON.parse(fs.readFileSync(new URL('../package.json',import.meta.url))).version));
assert.ok(w.document.querySelector('#help').textContent.includes('不必另加車長'));
console.log('PASS version and help updated');
const trainData=readFleet();
for(const [key,bands] of [['metro',[400,1000,2500]],['hsr',[5625,14062.5,35156.25]]]){
 const train={...trainData[key],name:trainData[key].model};
 vm.runInContext('state.train='+JSON.stringify(train)+';state.curve_group_boundaries_m='+JSON.stringify(bands)+';renderTrainSpecs()',context);
 const text=w.document.querySelector('#trainSpecs').textContent;
 assert.ok(text.includes('彎道分組半徑分界'));
 assert.ok(text.includes(bands.map(r=>r.toLocaleString('zh-TW',{maximumFractionDigits:2})).join(' / ')));
 console.log('PASS current '+key+' grouping thresholds shown');
}
for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
