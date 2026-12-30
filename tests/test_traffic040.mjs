import {Window} from 'happy-dom';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const file=name=>readFileSync(new URL('../static/'+name,import.meta.url),'utf8');
const w=new Window({settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
w.document.write(file('index.html').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
const $=id=>w.document.getElementById(id);
const draft={stations:[{id:'a',name:'A'},{id:'b',name:'B'}]};
const errors=[];
const context={$,document:w.document,window:w,state:null,draft,trains:{metro:{name:'捷運'}},
 escapeHTML:s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
 mutate(fn){fn();return true;},toast:s=>errors.push(s)};
vm.runInNewContext(file('traffic.js'),context);
assert.equal(draft.traffic,undefined);
$('aiOn').click();
assert.equal(draft.traffic.enabled,true);
assert.equal(draft.traffic.services.length,2);
$('aiCount').value='4';$('aiBefore').value='2';$('aiInterval').value='70';
$('aiGenerate').click();
assert.deepEqual(Array.from(draft.traffic.services,x=>x.offset),[-140,-70,70,140]);
const control=key=>$('aiRows').querySelector('[data-key="'+key+'"]');
const change=(key,value)=>{
 const n=control(key);n.value=value;n.dispatchEvent(new w.Event('change',{bubbles:true}));
};
change('name','試車');change('train','metro');change('pattern','custom');
$('aiRows').querySelector('[data-station="a"]').click();
const first=draft.traffic.services[0];
assert.deepEqual([...first.stops],['a']);
assert.equal(first.name,'試車');
assert.equal(first.train,'metro');
$('aiOn').click();assert.equal(draft.traffic.enabled,false);
assert.equal(draft.traffic.services.length,4);
const s={session_id:'r',s:300,elapsed:0,service_start_time:0,terminal_station:'尾站',
 traffic:{enabled:true,guard:8,length:10000,gap:88,stop:80,leader:'T1',
 trains:[{name:'T1',model:'metro',status:'running',s:500,speed:55,active:true,control:'牽引',station:'甲站',stop:true,due:60}]}};
$('trafficMonitor').open=true;
w.TrafficUI.update(s);
assert.match($('trafficLead').textContent,/B8.*T1.*88 m/);
assert.match($('trafficList').textContent,/甲站/);
assert.equal($('trafficRail').children.length,2);
assert.equal(w.TrafficUI.frame(s,0).trains[0].s,500);
s.traffic.trains[0].s=510;
w.TrafficUI.frame(s,100);
assert.equal(w.TrafficUI.frame(s,150).trains[0].s,505);
s.paused=true;
assert.equal(w.TrafficUI.frame(s,151).trains[0].s,510);
s.traffic.trains[0].location='甲 → 乙 區間';
s.traffic.behind='後續 101';s.traffic.rear_gap=1240;
s.traffic.trains.push({name:'後續 101',location:'從 甲 駛離',active:true,s:10,speed:20,due:75});
s.traffic.notices=[{kind:'pass',station:'乙',train:'慢車 <101>',track:'T0',other_track:'T1',at:900},
 {kind:'wait',station:'丙',train:'特急 11',track:'T1',other_track:'T0',at:1530,live:true}];
s.traffic.approach={stage:'prepare',message:'請準備減速'};
for(const open of [false,true]){
 $('trafficMonitor').open=open;
 w.TrafficUI.update({...s});
 assert.match($('trafficLead').textContent,/甲 → 乙 區間/);
 assert.match($('trafficRear').textContent,/後續 101.*1240 m.*從 甲 駛離/);
 assert.match($('passingRows').textContent,/乙.*追越 慢車 <101>.*丙.*特急 11/);
 assert.equal($('passingPanel').hidden,false);
 assert.equal($('closingAlert').textContent,'請準備減速');
}
assert.equal($('trafficMonitor').nextElementSibling.id,'passingPanel');
assert.equal($('passingPanel').nextElementSibling.id,'routeDesk');
w.TrafficUI.update({...s,traffic:{enabled:false}});
assert.equal($('passingPanel').hidden,true);
assert.deepEqual(errors,[]);
await w.happyDOM.close();
console.log('PASS AI workshop schedules, stop overrides, occupancy monitor and cab interpolation');
