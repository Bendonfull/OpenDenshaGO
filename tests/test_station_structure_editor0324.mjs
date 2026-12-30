import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {Window} from 'happy-dom';

const root = new URL('../static/', import.meta.url);
const window = new Window({url: 'http://127.0.0.1:8765',
    settings: {disableCSSFileLoading: true, disableJavaScriptFileLoading: true}});
const source = name => fs.readFileSync(new URL(name, root), 'utf8');
window.document.write(source('index.html').replace(/<script[^>]*>[\s\S]*?<\/script>/g, ''));
const ctx = new Proxy({}, {get: (obj, key) => obj[key] || (() => {})});
window.HTMLCanvasElement.prototype.getContext = () => ctx;
window.Option = function (text, value) {
    const option = window.document.createElement('option');
    option.textContent = text;
    option.value = value;
    return option;
};
window.requestAnimationFrame = () => 0;
window.setTimeout = () => 1;
window.clearTimeout = () => {};
const fixture = JSON.parse(fs.readFileSync(new URL('ui_fixture.json', import.meta.url)));
window.fetch = async url => ({ok: true, json: async () => url.endsWith('/init') ? structuredClone(fixture) :
    url.endsWith('/state') ? structuredClone(fixture.state) : {profile: [], length: 0}});
const context = vm.createContext(window);
const run = code => vm.runInContext(code, context);
const el = id => window.document.getElementById(id);
for (const file of ['geometry.js', 'station_layout.js', 'track_network.js', 'connection_guidance.js',
    'station_objects.js', 'station_structures.js', 'scenery.js', 'track_plan.js', 'app.js', 'elevation.js',
    'editor.js', 'station_scene_editor.js', 'track_layout_editor.js', 'track_plan_view.js']) {
    vm.runInContext(source(file), context, {filename: file});
}
function change(id, value) {
    const field = el(id);
    if (field.type === 'checkbox') field.checked = value;
    else field.value = value;
    field.dispatchEvent(new window.Event('change', {bubbles: true}));
}

await window.init();
const demo = fs.readFileSync(new URL('../routes/example/station_structures_demo.json', import.meta.url), 'utf8');
run('draft=JSON.parse(' + JSON.stringify(demo) + ');delete draft.stations[0].station_scene.objects;currentTab="editor";fillEditor()');
change('stationSceneStation', '0');
const structure = () => JSON.parse(run('JSON.stringify(draft.stations[0].station_scene.structure)'));
assert.equal(el('stationStructureEditor').hidden, false);
assert.equal(el('stationStructureType').value, 'auto');
assert.equal(el('stationStructureAccess').value, 'both');

change('stationStructureType', 'elevated');
change('stationStructureAccess', 'stairs');
change('stationStructureLighting', 'always');
change('stationStructureDoors', false);
assert.deepEqual(structure(), {type: 'elevated', access: 'stairs', lighting: 'always', platform_doors: false});
el('undoEdit').click();
assert.equal(structure().platform_doors, true);
el('redoEdit').click();
assert.equal(structure().platform_doors, false);
change('stationSceneType', 'island');
assert.equal(structure().access, 'stairs', 'changing the deck layout preserves equipment settings');

run('window.savedRoute=null;download=(name,text)=>{window.savedRoute=JSON.parse(text)}');
el('save').click();
const saved = JSON.parse(run('JSON.stringify(window.savedRoute)'));
assert.equal(saved.version, '0.4.2.1');
assert.deepEqual(saved.stations[0].station_scene.structure, structure());
await el('load').onchange({target: {files: [new window.File([JSON.stringify(window.savedRoute)], 'station.json')], value: 'station.json'}});
assert.equal(el('stationStructureLighting').value, 'always');
change('stationSceneType', 'legacy');
assert.equal(el('stationStructureEditor').hidden, true);
el('undoEdit').click();
assert.equal(el('stationStructureEditor').hidden, false);
assert.equal(structure().lighting, 'always');
const stationCfg = index => JSON.parse(run(`JSON.stringify(draft.stations[${index}].station_scene)`));
change('stationDoorType', 'full');
change('stationDoorSide', 'left');
change('stationCanopy', 'arch');
change('stationColumns', 'round');
change('stationFloor', 'tile');
change('stationSafetyLine', 'double');
const appearance = stationCfg(0).platforms[0].appearance;
assert.deepEqual(appearance, {door_type:'full',door_side:'left',canopy:'arch',columns:'round',floor:'tile',safety_line:'double'});
change('stationObjectAddKind', 'nameplate');
el('stationObjectAdd').click();
change('stationObjectPosition', '4.25');
change('stationObjectOffset', '-0.65');
change('stationObjectHeight', '0.50');
change('stationObjectRotation', '37.5');
change('stationObjectText', '設備測試站');
const equipment = stationCfg(0).objects[0];
assert.deepEqual(equipment,{id:'O1',kind:'nameplate',platform_id:'P1',position_m:4.25,
    offset_m:-0.65,height_m:0.5,rotation_deg:37.5,text:'設備測試站'});
assert(window.document.querySelector('[data-plan-object="O1"]'));
el('stationObjectDuplicate').click();
assert.equal(stationCfg(0).objects[1].id,'O2');
el('stationObjectRemove').click();
assert.equal(stationCfg(0).objects.length,1);
const destinationSize = [1,2].map(i=>stationCfg(i).objects.length);
for(const option of el('stationObjectDestinations').options)option.selected=option.value!=='origin';
el('stationObjectCopyBatch').click();
for(const [i,count] of destinationSize.entries()){
    const rows=stationCfg(i+1).objects;
    assert.equal(rows.length,count+1);
    assert.deepEqual({...rows.at(-1),id:'O1'},equipment);
}
el('undoEdit').click();
assert.deepEqual([1,2].map(i=>stationCfg(i).objects.length),destinationSize);
el('redoEdit').click();
el('save').click();
const exported = JSON.parse(run('JSON.stringify(window.savedRoute)'));
assert.deepEqual(exported.stations[0].station_scene.platforms[0].appearance,appearance);
await el('load').onchange({target: {files: [new window.File([JSON.stringify(exported)], 'decor.json')], value: 'decor.json'}});
assert.equal(el('stationDoorType').value,'full');
assert.equal(el('stationObjectText').value,'設備測試站');
assert.equal(stationCfg(2).objects.at(-1).rotation_deg,37.5);
console.log('PASS platform appearance and station equipment editing, preview, batch copy, undo and JSON round trip');
console.log('PASS station equipment workshop selection, undo/redo, layout change, save and import');
const routeSnapshot=()=>JSON.parse(run('JSON.stringify(draft)'));
const stations=route=>[route.start_station,...route.stations];
const getAll=()=>stations(routeSnapshot()).map(st=>st.station_scene);
const copySection=group=>window.document.querySelector('[data-copy-section="'+group+'"]').click();
const original=routeSnapshot();
copySection('structure');
assert.ok(getAll().every(st=>JSON.stringify(st.structure)===JSON.stringify(original.stations[0].station_scene.structure)));
assert.deepEqual(getAll()[0].objects,original.start_station.station_scene.objects);
el('undoEdit').click();
assert.deepEqual(routeSnapshot(),original);
copySection('objects');copySection('objects');
for(const cfg of getAll())assert.equal(cfg.objects.length,1);
assert.deepEqual(getAll()[0].objects[0],equipment);
copySection('appearance');
for(const cfg of getAll())assert.deepEqual(cfg.platforms[0].appearance,appearance);
change('stationSceneStation','1');
const byQuery=css=>window.document.querySelector(css);
const edit=(css,v)=>{const node=byQuery(css);if(node.type==='checkbox')node.checked=v;else node.value=String(v);
 node.dispatchEvent(new window.Event('change',{bubbles:true}));};
assert.ok(byQuery('[data-split-ramp]').checked);
edit('[data-connection="start_transition_m"]',220);
edit('[data-connection="end_transition_m"]',420);
assert.equal(stationCfg(1).mainline_connections.end_transition_m,420);
assert.match(el('stationSceneConnections').textContent,/220m.*%/);
copySection('ramps');
assert.ok(getAll().every(cfg=>cfg.mainline_connections.start_transition_m===220 && cfg.mainline_connections.end_transition_m===420));
el('save').click();
const rampJSON=JSON.parse(run('JSON.stringify(window.savedRoute)'));
await el('load').onchange({target:{files:[new window.File([JSON.stringify(rampJSON)],'ramps.json')],value:'ramps.json'}});
assert.equal(byQuery('[data-connection="end_transition_m"]').value,'420');
edit('[data-split-ramp]',false);edit('[data-connection="transition_m"]',180);
assert.equal(stationCfg(1).mainline_connections.transition_m,180);
assert.equal(stationCfg(1).mainline_connections.end_transition_m,undefined);
const compareGroups={
 style:cfg=>[cfg.style,cfg.platforms.map(p=>p.roof)],
 platforms:cfg=>cfg.platforms.map(({appearance,...row})=>row),
 tracks:cfg=>[cfg.main_track,cfg.tracks],
 stops:cfg=>[cfg.stopping_tracks,cfg.active_tracks],
 connections:cfg=>cfg.mainline_connections.track_links
};
el('stationSceneCopyAll').click();
const edits={style:"cfg.style='open'",platforms:"cfg.platforms[0].width_m=4",tracks:"cfg.main_track.level_m=2.5",
 stops:"cfg.link_sides=false;cfg.active_tracks.forward='random'",connections:"cfg.mainline_connections.track_links.T0.start='L1'"};
for(const [group,fields] of Object.entries(compareGroups)){
 run("{const cfg=draft.start_station.station_scene;"+edits[group]+";fillEditor()}");
 const before=routeSnapshot();
 copySection(group);
 const all=getAll();
 for(const cfg of all)assert.deepEqual(fields(cfg),fields(all[2]));
 el('undoEdit').click();assert.deepEqual(routeSnapshot(),before);
}
run("delete draft.start_station.station_scene;fillEditor()");
copySection('objects');
assert.ok(getAll()[0].platforms.length>0);
assert.deepEqual(getAll()[0].objects,getAll()[2].objects);
console.log('PASS one-click section copy including origin, isolation, repeatability, undo, split/linked ramps and JSON');
await new Promise(resolve => setImmediate(resolve));
await window.happyDOM.close();
