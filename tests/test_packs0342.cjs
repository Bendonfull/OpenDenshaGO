// Real workshop controls with a deterministic local API and a manual poll clock.
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes={},calls=[],downloads=[],alerts=[];
function $(id){return nodes[id]??={dataset:{},classList:{toggle(){}},parentElement:{classList:{toggle(){}}},
 addEventListener(){},value:id==='packLayer'?'both':'',disabled:false};}
let p={name:'試驗線',token:'example',length:23000,state:'ready',size:0,maps:7,dem:3,heights:0,vectors:0,done:0,total:10};
let timer,refreshes=0;
const context={$,draft:{name:'試驗線',lat:25,lon:121,segments:[{length:23000,radius:0}],terrain:[[0,15],[23000,15]]},
 toast:m=>alerts.push(m),mutate:fn=>{fn();return true;},
 setTimeout:fn=>{timer=fn;return 1;},clearTimeout:()=>{timer=null;},
 document:{body:{append(){}},createElement:()=>({click(){downloads.push(this.href);},remove(){}})},
 window:{RailLandscape:{refreshPacks(){refreshes++;}}},
 api:async(endpoint,body)=>{
  calls.push(endpoint);
  if(endpoint==='packs/plan'){
   assert(!body.route.terrain);
   assert.equal(body.route.segments[0].length,23000);
  }
  if(endpoint==='packs/start'){
   assert.equal(body.layer,'both');
   p.state='running';
  }
  if(endpoint==='packs/pause')p.state='paused';
  return {...p};
 },
 fetch:async(url,args)=>{
  assert.equal(url,'/api/packs/import/example');
  assert.equal(args.method,'POST');
  return {ok:true,json:async()=>({...p,done:10,vectors:7,heights:3,state:'done'})};
 }};
vm.runInNewContext(fs.readFileSync(__dirname+'/../static/environment_packs.js','utf8'),context);
(async()=>{
 assert.equal(calls.length,0);
 await $('packCheck').onclick();
 assert.deepEqual(calls,['packs/plan']);
 await $('packStart').onclick();
 assert(context.draft.landscape.enabled);
 assert(!$('packPause').hidden);
 assert($('packStart').disabled);
 p.done=2;p.heights=1;p.vectors=1;p.size=524000;
 await timer();
 assert.equal($('packBar').value,2);
 await $('packPause').onclick();
 assert.equal(timer,null);
 assert.equal($('packStart').textContent,'續傳／補齊');
 await $('packExport').onclick();
 assert.deepEqual(downloads,['/api/packs/export/example']);
 await $('packStart').onclick();
 p.state='batch';
 await timer();
 assert.equal(timer,null);
 assert.equal($('packStart').textContent,'下載下一批');
 assert.equal(calls.filter(x=>x==='packs/start').length,2);
 $('packImport').files=[{size:32000}];
 await $('packImport').onchange();
 assert.equal($('packBar').value,10);
 assert.equal($('packState').textContent,'全線備妥');
 assert($('packStart').disabled);
 assert(refreshes>0);
 context.draft.segments[0].length++;
 context.window.packDraftChanged();
 assert($('packExport').disabled);
 assert(!$('packStart').disabled);
 assert.deepEqual(alerts,['已在草稿啟用沿線環境，另存路線 JSON 可保留設定。']);
 p={...p,done:10,vectors:7,heights:3,state:'done'};
 context.draft.landscape.enabled=false;
 context.draft.segments[0].length--;
 await $('packCheck').onclick();
 assert.equal($('packStart').textContent,'啟用本機環境');
 await $('packStart').onclick();
 assert(context.draft.landscape.enabled);
 assert.equal(calls.filter(x=>x==='packs/start').length,2);
 console.log('PASS workshop offline controls, explicit batches, pause, progress, import/export, draft change');
})().catch(e=>{console.error(e);process.exitCode=1;});
