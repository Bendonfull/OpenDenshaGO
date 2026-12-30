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



let count=0;const check=(name,fn)=>{fn();count++;console.log('PASS '+name)};
await w.tab('editor');
vm.runInContext("draft.start_station={name:'S',center:100,platform_side_forward:'left',platform_side_backward:'random'};draft.stations=[{name:'A',center:500,platform:null,dwell:20,arrival:100,platform_side_forward:'both',platform_side_backward:'right'}];fillEditor()",context);
check('origin selectors load separately',()=>{assert.equal(w.document.querySelector('#originSideForward').value,'left');assert.equal(w.document.querySelector('#originSideBackward').value,'random')});
const el=w.document.querySelector('[data-st="0"][data-key="platform_side_backward"]');el.value='left';el.dispatchEvent(new w.Event('change',{bubbles:true}));
check('station select saves string and preserves other direction',()=>{assert.equal(vm.runInContext('draft.stations[0].platform_side_backward',context),'left');assert.equal(vm.runInContext('draft.stations[0].platform_side_forward',context),'both')});
w.document.querySelector('#originName').value='Renamed';w.document.querySelector('#originName').dispatchEvent(new w.Event('change',{bubbles:true}));
check('origin rename preserves side settings',()=>assert.equal(vm.runInContext('draft.start_station.platform_side_backward',context),'random'));
vm.runInContext("state.doors=false;state.target={...state.target,platform_side:'left'};update()",context);
check('HUD shows upcoming platform side',()=>assert.ok(w.document.querySelector('#platformSide').textContent.includes('左側')));
vm.runInContext("state.doors=true;state.door_side='both';update()",context);
check('HUD opening side independent of next target',()=>assert.equal(w.document.querySelector('#platformSide').textContent,'車門開啟：兩側'));
const serialized=vm.runInContext('JSON.stringify(draft)',context);vm.runInContext('draft=JSON.parse('+JSON.stringify(serialized)+');fillEditor()',context);
check('JSON round trip retains platform choices',()=>assert.equal(w.document.querySelector('[data-st="0"][data-key="platform_side_forward"]').value,'both'));
console.log(`${count} platform DOM checks passed`);
for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
