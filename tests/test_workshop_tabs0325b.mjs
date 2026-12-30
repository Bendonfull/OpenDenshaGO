import readFleet from './read_fleet.cjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Window} from 'happy-dom';
import vm from 'node:vm';

const staticFile = name => new URL('../static/' + name, import.meta.url);
const html = readFileSync(staticFile('index.html'), 'utf8');
const scripts = [...html.matchAll(/<script src="([^"?]+)/g)].map(match => match[1]);
const fixture = JSON.parse(readFileSync(new URL('ui_fixture.json', import.meta.url)));
const catalog = readFleet();
fixture.trains.krtc = {...catalog.krtc, name:'高雄捷運 Siemens Modular Metro・3 節編組'};
let stored;
let writeCount = 0;

function indexedDB() {
    const db = {
        transaction() {
            const transaction = {
                objectStore: () => ({
                    put(record) {
                        stored = structuredClone(record);
                        writeCount++;
                        queueMicrotask(() => transaction.oncomplete());
                    },
                    get() {
                        const request = {result: structuredClone(stored)};
                        queueMicrotask(() => request.onsuccess());
                        return request;
                    },
                }),
            };
            return transaction;
        },
    };
    return {
        open() {
            const request = {result: db};
            queueMicrotask(() => request.onsuccess());
            return request;
        },
    };
}

function workshop() {
    const window = new Window({url:'http://127.0.0.1:8765', settings:{
        disableCSSFileLoading:true, disableJavaScriptFileLoading:true,
    }});
    const canvas = new Proxy({}, {get:()=>()=>{}});
    window.HTMLCanvasElement.prototype.getContext = () => canvas;
    window.Option = function(text, value) {
        const option = window.document.createElement('option');
        option.textContent = text;
        option.value = value;
        return option;
    };
    window.requestAnimationFrame = () => 0;
    window.setTimeout = () => 0;
    window.indexedDB = indexedDB();
    const listeners = window.addEventListener.bind(window);
    window.addEventListener = (type, fn, ...args) => {
        if (type !== 'DOMContentLoaded') listeners(type, fn, ...args);
    };
    window.document.write(html.replace(/<script[^>]*>[\s\S]*?<\/script>/g, ''));
    window.fetch = async () => ({ok:true, json:async () => ({profile:[], warnings:[]})});
    const context = vm.createContext(window);
    const run = text => vm.runInContext(text, context);
    for (const name of scripts) run(readFileSync(staticFile(name), 'utf8'));
    window.fixture = structuredClone(fixture);
    run('accept(fixture);state.paused=true');
    return {window, run, el:id=>window.document.getElementById(id)};
}
const {window, run, el} = workshop();
await run("tab('editor')");
const tab = name => el('workshop-tab-'+name);
const panel = name => el('workshop-panel-'+name);
const tabs = [...el('workshopTabs').querySelectorAll('[role="tab"]')];
assert.equal(tabs.length, 14);
assert.match(tabs.at(-2).textContent, /^13.+驗證地圖/);
assert.match(tabs.at(-1).textContent, /^14.+營運任務/);
assert.ok(!el('workshopPanels').contains(el('mapWrap')));
assert.equal(el('recommendedTrain').value, '');
el('recommendedTrain').value = 'krtc';
el('recommendedTrain').dispatchEvent(new window.Event('change', {bubbles:true}));
assert.equal(run('workshopTrainId()'), 'krtc');

el('name').value = '工坊分頁測試';
el('name').dispatchEvent(new window.Event('change', {bubbles:true}));
tab('terrain').click();
await new Promise(setImmediate);
assert.ok(panel('settings').hidden);
assert.ok(!panel('terrain').hidden);
assert.equal(stored.route.name, '工坊分頁測試');
assert.equal(stored.route.recommended_train, 'krtc');
assert.equal(stored.section, 'terrain');
assert.match(el('workshopSaveStatus').textContent, /已自動儲存/);
el('workshopPanels').scrollTop = 110;
tab('announcements').click();
el('announcementText').value = '下車請留意月台間隙。';
tab('environment').click();
await new Promise(setImmediate);
assert.ok(Object.values(stored.route.announcements.messages).some(message => message.text === '下車請留意月台間隙。'));

tab('terrain').click();
assert.equal(el('workshopPanels').scrollTop, 110);
tab('terrain').dispatchEvent(new window.KeyboardEvent('keydown', {key:'End', bubbles:true}));
await new Promise(setImmediate);
assert.ok(!panel('missions').hidden);
assert.equal(stored.section, 'missions');
assert.equal(el('checkRoute').closest('[role="tabpanel"]'), panel('validation'));

const restored = workshop();
await restored.run('window.restoreWorkshopDraft()');
await restored.run("tab('editor')");
assert.equal(restored.el('name').value, '工坊分頁測試');
assert.equal(restored.el('recommendedTrain').value, 'krtc');
assert.equal(restored.el('workshop-panel-missions').hidden, false);
assert.match(restored.el('workshopSaveStatus').textContent, /已還原本機草稿/);
restored.el('workshop-tab-segments').click();
restored.window.document.querySelector('[data-load-track]').click();
assert.equal(restored.el('workshop-panel-tracks').hidden, false);
assert.ok(writeCount >= 5);
window.close();
restored.window.close();
console.log('PASS 14 workshop tabs, input commits, scroll restoration, keyboard access, tab links and draft reopening');
