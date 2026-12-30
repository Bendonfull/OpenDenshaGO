import {Window} from 'happy-dom';
import assert from 'node:assert/strict';
import {readFileSync,readdirSync} from 'node:fs';
import vm from 'node:vm';
const root=new URL('../',import.meta.url);
const read=path=>readFileSync(new URL(path,root),'utf8');
let count=0;
for(const file of readdirSync(new URL('routes/',root)).filter(f=>f.endsWith('.json'))){
const w=new Window({settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(read('static/index.html').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const $=id=>w.document.getElementById(id);
const ctx={$,window:w,document:w.document,Option:function(label,value){const opt=w.document.createElement('option');opt.textContent=label;opt.value=value;return opt},clock:v=>new Date(v*1000).toISOString().slice(11,19),
  draft:null,state:null,trains:{},escapeHTML:String,mutate(fn){fn();return true}};
vm.createContext(ctx);
for(const name of ['trip_picker','traffic'])vm.runInContext(read('static/'+name+'.js'),ctx);
const set=(id,value)=>{const el=$(id);el.value=value;el.onchange()};
 const draft=ctx.draft=JSON.parse(read('routes/'+file));
 w.TripPicker.reset();$('aiDirection').value='forward';w.TrafficUI.fill();
 assert.equal($('tripPicker').hidden,false,file);
 set('tripMode','published');
 for(const i of ['0','1']){
  if(i==='1')set('tripDay',i);
  const t=draft.traffic.weekday;
  for(const side of ['forward','backward']){
   set('tripDirection',side);
   set('tripType','');
   assert.equal($('tripRow').options.length,t[side].length,file+' '+side);
   assert.equal(new Set([...$('tripRow').options].map(o=>o.value)).size,t[side].length);
   assert.equal(w.TripPicker.choice().day,t.day);
   assert.equal(w.TripPicker.choice().direction,side);
   if(t.train==='n700s'&&side==='forward'){
    set('tripType','ひかり');
    $('tripFind').value='733';$('tripFind').oninput();
    assert.match($('tripTitle').textContent,/ひかり733号.*新横浜.*広島/);
    assert.ok(w.TripPicker.choice().key.startsWith('06:00#'));
    $('tripFind').value='';$('tripFind').oninput();
   }
   if($('tripType').value)set('tripType','');
   const list=w.TripPicker.services(draft,t,side);
   const partial=list.filter(x=>x.partial);
   if(partial.length){
    set('tripScope','partial');
    assert.equal($('tripRow').options.length,partial.length);
    const v=partial[0];
    set('tripScope',v.range);
    assert.ok([...$('tripRow').options].every(o=>o.textContent.includes(v.ends)));
    set('tripScope','');
   }
   if(t.train==='e5_10'){
    set('tripScope','via:北陸新幹線');
    assert.ok($('tripRow').options.length>30);
    assert.ok([...$('tripRow').options].every(o=>o.textContent.includes(side==='forward'?'東京 → 大宮':'大宮 → 東京')));
    set('tripScope','');
   }
   count++;
   await new Promise(resolve=>setImmediate(resolve));
  }
 }
 set('tripMode','custom');
 assert.equal(w.TripPicker.choice(),null);
 assert.equal($('start_time').disabled,false);
 const v=$('start_time').value;assert.equal(v.length===5?v+':00':v,ctx.clock(draft.start_time));
 await w.happyDOM.close();
}
assert.equal(count,64);
console.log('PASS',count,'published lists and manual clock recovery');
