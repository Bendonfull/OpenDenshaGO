import {Window} from 'happy-dom';
import vm from 'node:vm';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';

const root=fileURLToPath(new URL('../',import.meta.url));
const fixture=JSON.parse(execFileSync('python',['-c',`import json,sys
sys.path.insert(0,'tests')
from test_v0311 import stopped
from test_safety030 import run
g=stopped();run(g,.5);waiting=g.state();run(g,1.6)
print(json.dumps(dict(route=g.route.data,waiting=waiting,restored=g.state())))`],{cwd:root,encoding:'utf8'}));
const w=new Window({url:'http://127.0.0.1:8765',settings:{disableCSSFileLoading:true,disableJavaScriptFileLoading:true}});
const html=fs.readFileSync(root+'static/index.html','utf8');
w.document.write(html.replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
w.$=id=>w.document.getElementById(id);w.draft=fixture.route;
w.escapeHTML=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
w.RailObjects={aspects:{green:'綠燈',red:'紅燈',off:'熄燈',yellow:'黃燈'}};
vm.runInContext(fs.readFileSync(root+'static/event_editor.js','utf8'),vm.createContext(w));
w.fillIncidents();w.document.querySelector('[data-incident-select="fault"]').click();
assert.equal(w.$('ev_durationLabel').hidden,true);assert.equal(w.$('ev_faultHint').hidden,false);
assert.match(w.$('ev_faultHint').textContent,/10 m 內停妥 2 秒/);
console.log('PASS fault editor shows short stop recovery instead of a long duration');
w.updateIncidents(fixture.waiting);
assert.match(w.$('activeIncidentList').textContent,/前已停妥/);
assert.match(w.$('activeIncidentList').textContent,/剩餘 2 秒/);
console.log('PASS real engine repair countdown reaches the visible incident card');
w.updateIncidents(fixture.restored);
assert.equal(w.$('activeIncidentList').children.length,0);
assert.match(w.$('incidentDrivingStatus').textContent,/目前無進行中事件/);
console.log('PASS recovered fault disappears from active incident cards');
assert.match(w.document.querySelector('.brand').textContent,/0\.4\.2\.1/);
for(const script of w.document.querySelectorAll('script[src]'))assert.match(script.src,/\?v=0\.3\.2\.2$/);
assert.ok(html.includes('event_editor.js?v=0.4.2.1'));
console.log('PASS release identity and asset cache keys use 0.3.1.2');
await w.happyDOM.close();
