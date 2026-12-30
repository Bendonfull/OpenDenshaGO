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
const run=code=>vm.runInContext(code,context);
const selected=()=>Array.from(run('[...selectedSegments].sort((a,b)=>a-b)'));
const enter=(id,value)=>{const el=w.document.getElementById(id);el.value=String(value);el.dispatchEvent(new w.Event('input',{bubbles:true}));};
const range=(a,b)=>{enter('segmentRangeStart',a);enter('segmentRangeEnd',b);};
await w.tab('editor');
run("draft.segments=Array.from({length:250},()=>({length:20,radius:0,mode:'ground',offset:0}));draft.terrain=[[0,0],[5000,0]];selectedSegments.clear();renderTables()");
range(20,40);
check('inclusive 20 to 40 replaces selection',()=>{
 assert.deepEqual(selected(),Array.from({length:21},(_,i)=>i+19));
 assert.equal(w.document.querySelector('#segmentSelectionCount').textContent,'已選 21 段');
 assert.equal(w.document.querySelectorAll('[data-select-seg]:checked').length,21);
});
range(95,105);
check('selection crosses pages',()=>{
 assert.deepEqual(selected(),Array.from({length:11},(_,i)=>i+94));
 w.document.querySelector('#segmentNext').click();
 assert.equal(w.document.querySelectorAll('[data-select-seg]:checked').length,5);
 assert.deepEqual(selected(),Array.from({length:11},(_,i)=>i+94));
});
range(20,40);w.document.querySelector('#batchHeightMode').value='underground';
w.document.querySelector('#batchHeightMode').dispatchEvent(new w.Event('change',{bubbles:true}));
w.document.querySelector('#batchOffset').value='-15';w.document.querySelector('#applyHeightMode').click();
check('batch mode applies only to numeric range',()=>{
 const segs=JSON.parse(run('JSON.stringify(draft.segments)'));
 segs.forEach((s,i)=>{assert.equal(s.mode,i>=19&&i<=39?'underground':'ground');if(i>=19&&i<=39)assert.equal(s.offset,-15);});
});
check('invalid and incomplete input cannot retain old selection',()=>{
 for(const [a,b] of [[0,40],[20,251],[40,20],[20.5,40],['',40],[20,'']]){
  range(a,b);assert.equal(selected().length,0);assert.ok(w.document.querySelector('#segmentRangeStatus').textContent.length>0);
 }
});
range(250,250);
check('last segment and identical endpoints supported',()=>assert.deepEqual(selected(),[249]));
w.document.querySelector('#clearSegments').click();
check('clear resets range and grade endpoints',()=>{
 assert.deepEqual(selected(),[]);
 for(const id of ['segmentRangeStart','segmentRangeEnd','uniformStart','uniformEnd'])assert.equal(w.document.getElementById(id).value,'');
});
range(20,40);w.document.querySelector('#selectAllSegments').click();
check('select all resets range and selects all pages',()=>{
 assert.equal(selected().length,250);assert.equal(w.document.querySelector('#segmentRangeStart').value,'');
});
range(20,40);run('editorAccepted();renderTables()');
check('new route or accepted service clears stale range',()=>{
 assert.deepEqual(selected(),[]);assert.equal(w.document.querySelector('#segmentRangeStart').value,'');
});
run("state.service_direction='backward';state.service_start_time=28800;state.service_stations=[{name:'南港展覽館',arrival:null,stop_enabled:true},{name:'南港',arrival:100,stop_enabled:true}];renderServiceSchedule()");
check('reverse origin displays 08:00:00 and origin label',()=>{
 const rows=w.document.querySelectorAll('#serviceSchedule tbody tr');
 assert.deepEqual(Array.from(rows[0].querySelectorAll('td'),td=>td.textContent).slice(0,3),['南港展覽館','起始站','08:00:00']);
 assert.equal(rows[1].children[2].textContent,'08:01:40');
 assert.ok(!w.document.querySelector('#serviceSchedule').textContent.includes('08:49:05'));
});
run('state.service_start_time=32400;renderServiceSchedule()');
check('origin follows actual service start including continuation',()=>assert.equal(w.document.querySelector('#serviceSchedule tbody tr').children[2].textContent,'09:00:00'));
console.log(`${count} 0.2.2 DOM checks passed`);
for(let i=0;i<30;i++)await Promise.resolve();await w.happyDOM.close();
