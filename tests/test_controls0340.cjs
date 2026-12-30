// Lightweight DOM harness for the actual driver key handler, storage and dialogs.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../static/drive_controls.js','utf8');
const storage=new Map();
function start(){
 class Element{
  constructor(){this.children=[];this.listeners={};this.classList={toggle(){}};this.tagName='BUTTON';}
  replaceChildren(){this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  setAttribute(k,v){this[k]=v}
  querySelector(name){return this[name]??=new Element()}
  addEventListener(k,fn){this.listeners[k]=fn;}
  showModal(){this.open=true;}
  close(){this.open=false;this.listeners.close?.();}
 }
 const nodes={},events=[],requests=[];
 const $=id=>nodes[id]??=new Element();
 const button=$('alarm');button.dataset={cmd:'emergency'};
 const window=new Element(),document=new Element();
 document.createElement=()=>new Element();
 document.querySelectorAll=()=>[button];document.querySelector=()=>Object.values(nodes).find(node=>node.open);
 const context={window,document,$,clone:structuredClone,currentTab:'drive',state:{session_id:'xyz',paused:true},
  localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
  RailLoading:{run:async(title,fn)=>fn()},clock:t=>String(t),setClassic(){},update(){},toast(){},
  api:async(path,data)=>{requests.push([path,data]);return path==='previous'?{mark:{name:'一站',point:1,clock:100},running:true}:{state:{paused:true}};},
  command:cmd=>events.push(cmd),accept:j=>events.push(j.state.paused?'paused':'moving')};
 vm.runInNewContext(source,context);
 const key=(key,attrs={})=>document.listeners.keydown({key,target:button,preventDefault(){},stopImmediatePropagation(){},...attrs});
 return {key,$,events,requests,context};
}
(async()=>{
 const a=start();
 a.key(' ');a.key('Delete',{repeat:true});a.key('Delete',{target:{tagName:'INPUT'}});
 assert.deepEqual(a.events,[]);
 for(const k of ['Delete','x','P','w','ArrowDown','k'])a.key(k);
 assert.deepEqual(a.events,['emergency','release','pause','power','brake','safety_confirm']);
 await a.$('keySetup').onclick();
 const row=a.$('bindingList').children[3];
 row.children[1].onclick();
 a.key('w');assert.match(a.$('bindingNotice').textContent,/已用於/);
 a.key('Q');a.$('keyApply').onclick();
 const b=start();
 b.key('Delete');b.key('q');assert.deepEqual(b.events,['emergency']);
 assert.equal(b.$('alarm').kbd.textContent,'Q');
 await b.$('keySetup').onclick();b.$('keyReset').onclick();b.$('keyApply').onclick();
 const c=start();
 assert.equal(c.$('alarm').kbd.textContent,'Delete');
 c.key('PageUp');await new Promise(setImmediate);
 assert.ok(c.$('backDialog').open);c.key('p');assert.deepEqual(c.events,[]);
 c.$('backNo').onclick();assert.deepEqual(c.events,['pause']);
 c.key('PageUp');await new Promise(setImmediate);await c.$('backYes').onclick();
 assert.equal(c.requests.at(-1)[0],'restore');assert.equal(c.requests.at(-1)[1].point,1);
 assert.equal(c.events.at(-1),'paused');
 console.log('PASS key assignment, conflicts, reload, dialogs, confirmation and rollback');
})().catch(e=>{console.error(e);process.exitCode=1;});
