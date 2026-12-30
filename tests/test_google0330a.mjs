import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {Window} from 'happy-dom';
import {mockGoogle} from './fixtures/mock_google_scene.mjs';

const file = name => new URL('../static/'+name, import.meta.url);
const w = new Window({url:'http://127.0.0.1:8765', settings:{
    disableCSSFileLoading:true, disableJavaScriptFileLoading:true,
}});
const html = fs.readFileSync(file('index.html'),'utf8');
w.document.write(html.replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
w.HTMLCanvasElement.prototype.getContext = () => new Proxy({}, {get:()=>()=>{}});
w.requestAnimationFrame = () => 0;
const listener = w.addEventListener.bind(w);
w.addEventListener = (type, handler, ...options) => {
    if (type!=='DOMContentLoaded') listener(type,handler,...options);
};
const el = id => w.document.getElementById(id);
const context = vm.createContext(w);
const run = source => vm.runInContext(source, context);
for (const script of ['geometry.js','scenery.js','google_scene.js','app.js']) {
    run(fs.readFileSync(file(script),'utf8'));
}
const mock = mockGoogle(w);
const rail = {x:61.974373, y:-218.97114, h:2.9672187, z:12.7666795, ground:35};
const route = {lat:35.907540636620574, lon:139.624353736624, projection_lat:35.62};
const view = {side_m:0, height_m:3, pitch_deg:0, fov_deg:70};
Object.assign(w,{rail, routeToCheck:route, viewToCheck:view});
const frame = (time=1000, inside=false) => run(`googleScene.frame(routeToCheck,rail,viewToCheck,${inside},${time})`);
const begin = () => el('realBtn').onclick();
const status = () => el('googleSceneStatus').textContent;

try {
    mock.onRoot = () => {throw {statusCode:403};};
    await begin();
    assert.match(status(), /根圖磚.*HTTP 403.*http:\/\/127\.0\.0\.1:8765/);
    assert.doesNotMatch(status(), /undefined|test-only-key/);
    assert.equal(el('cesium').style.display,'none');
    assert.ok(mock.viewers[0].destroyed);

    mock.onRoot = null;
    mock.tilesVisible = false;
    await begin();
    assert.equal(mock.api.key, 'test-only-key');
    assert.equal(mock.options.showCreditsOnScreen,true);
    assert.equal(mock.viewers.at(-1).options.globe,false);
    assert.equal(mock.viewers.at(-1).options.skyBox,false);
    assert.equal(mock.viewers.at(-1).options.contextOptions.webgl.alpha,true);
    assert.equal(mock.viewers.at(-1).scene.backgroundColor,w.Cesium.Color.TRANSPARENT);
    assert.equal(mock.viewers.at(-1).options.useDefaultRenderLoop,false);
    assert.equal(frame(),false);
    assert.match(el('viewLabel').textContent,/內建場景/);
    assert.equal(el('cesium').style.opacity,'0');
    assert.ok(el('googleCredits').hidden);
    assert.match(status(),/等候/);
    assert.ok(Math.abs(mock.lastPose.destination.height-54.0)<1.2, JSON.stringify(mock.lastPose));
    assert.ok(Math.abs(mock.lastPose.destination.lon-139.6250386)<.000001);
    assert.ok(Math.abs(mock.lastPose.destination.lat-35.9055736)<.000001);

    mock.tilesVisible = true;
    assert.equal(frame(1040),true);
    assert.equal(el('cesium').style.opacity,'1');
    assert.ok(!el('googleCredits').hidden);
    assert.match(el('viewLabel').textContent,/Google Maps/);

    el('googleHeightDatum').value='ellipsoid';
    el('googleHeightAdjust').value='12.5';
    assert.equal(frame(1080),true);
    assert.ok(Math.abs(mock.lastPose.destination.height - (rail.z+3+12.5))<.0001);
    assert.equal(el('googleHeightCorrection').textContent,'+0.0 m');

    mock.nextTileError={message:'HTTP 404 at https://tile.googleapis.com/v1/3dtiles/tile?key=test-only-key'};
    assert.equal(frame(w.performance.now()),true);
    assert.match(status(),/部分圖磚.*HTTP 404/);
    assert.doesNotMatch(status(),/test-only-key|tile.googleapis/);
    const renders = mock.renders;
    assert.equal(frame(1120,true),true);
    assert.equal(mock.renders,renders+1);
    assert.equal(el('cesium').style.display,'block');
    assert.ok(!el('googleCredits').hidden);
    assert.ok(run('googleScene.tunnelView'));
    assert.ok(Math.abs(mock.lastPose.destination.height - (rail.ground+3+12.5))<.0001);
    assert.equal(mock.lastPose.orientation.heading,rail.h);
    assert.ok(mock.lastPose.orientation.pitch===0);
    assert.equal(frame(1160),true);
    assert.equal(run('googleScene.tunnelView'),false);
    assert.ok(Math.abs(mock.lastPose.destination.height - (rail.z+3+12.5))<.0001);

    // Exercise the common frame cap with a high-refresh display. The mock counts
    // actual calls to Cesium; repeated animation callbacks alone are insufficient.
    run(`route=routeToCheck; state={s:0, paused:true, done:false, train:{length:10}, point:rail};
        sceneryProfile=profile; sceneryStations=emptySceneryStations;
        scenery={sample:()=>rail,shade:()=>0,tunnelAt:()=>false}`);
    let time = 3000;
    for (const [cap, expected] of [[30,30],[60,60],[0,144]]) {
        el('renderFps').value = String(cap);
        el('renderFps').onchange();
        const start = mock.renders;
        for (let i=0;i<=145;i++) run(`render(${time+i*1000/144})`);
        assert.match(el('frameStats').textContent, new RegExp('^'+expected+' FPS .*Google 3D 實景$'));
        assert.ok(Math.abs(mock.renders-start-expected-1)<=1);
        time += 2000;
    }
    el('googleViewMode').value = 'surface';
    assert.equal(run(`render(${time})`),undefined);
    assert.match(el('frameStats').textContent,/FPS — .*地表俯視/);
    el('googleViewMode').value = 'auto';

    mock.nextTileError={message:'Request failed. Status Code: 429'};
    assert.equal(frame(1200),false);
    assert.match(status(),/子圖磚.*HTTP 429.*內建場景/);

    mock.tilesVisible = false;
    await begin();
    assert.equal(frame(1250),false);
    assert.equal(frame(21250),false);
    assert.equal(el('cesium').style.display,'none');
    assert.match(status(),/沒有可顯示的圖磚/);
    assert.ok(mock.viewers.at(-1).destroyed);

    mock.tilesVisible=true;
    await begin();
    mock.viewers.at(-1).scene.context={_gl:{isContextLost:()=>true}};
    mock.viewers.at(-1).destroy=()=>{throw Error('disposed')};
    assert.equal(frame(22000),false);
    assert.match(status(),/WebGL.*內建場景/);
    assert.equal(el('cesium').style.display,'none');
    await begin();
    const lat=route.lat;
    route.lat=NaN;
    assert.equal(frame(23000),false);
    route.lat=lat;
    assert.match(status(),/相機.*內建場景/);
    assert.doesNotMatch(status(),/test-only-key/);
    let release;
    mock.onRoot = () => new Promise(resolve => {release=resolve;});
    const loading=begin();
    while (!release) await Promise.resolve();
    el('offlineBtn').onclick();
    release();
    await loading;
    assert.ok(mock.tiles.destroyed);
    assert.equal(el('cesium').style.display,'none');
    assert.equal(el('realBtn').disabled,false);
    assert.doesNotMatch(el('toast').textContent,/test-only-key/);
    assert.equal(w.RailGoogleScene.errorInfo({message:'undefined'},'test-only-key').status,0);
    console.log('PASS Google 3D validation, visible-tile gating, Omiya camera altitude, credits, tunnels and cancellation');
} finally {
    await w.happyDOM.close();
}
