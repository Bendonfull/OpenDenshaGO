import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {Window} from 'happy-dom';
import {mockGoogle} from './fixtures/mock_google_scene.mjs';

const at = name => new URL('../static/' + name, import.meta.url);
const w = new Window({url:'http://127.0.0.1:8765', settings:{
    disableCSSFileLoading:true, disableJavaScriptFileLoading:true,
}});
w.document.write(fs.readFileSync(at('index.html'),'utf8').replace(/<script[^>]*>[\s\S]*?<\/script>/g,''));
w.HTMLCanvasElement.prototype.getContext = () => new Proxy({}, {get:()=>()=>{}});
w.requestAnimationFrame = () => 0;
const listener = w.addEventListener.bind(w);
w.addEventListener = (type,handler,...options) => {
    if (type!=='DOMContentLoaded') listener(type,handler,...options);
};
const el = id => w.document.getElementById(id);
const context = vm.createContext(w);
const run = source => vm.runInContext(source, context);
for (const script of ['geometry.js','scenery.js','google_scene.js','app.js']) run(fs.readFileSync(at(script),'utf8'));
const mock = mockGoogle(w);
const routeData = name => JSON.parse(fs.readFileSync(new URL('../routes/'+name,import.meta.url),'utf8'));
const metroSouth = routeData('高雄捷運_紅線_小港至岡山.json');
const metroNorth = routeData('../tests/fixtures/legacy_routes/osm/台北捷運板南線.json');
const taiwanHighSpeed = routeData('../tests/fixtures/legacy_routes/new_016/台灣高鐵_南港至左營.json');
const japan = {lat:35.90754,lon:139.62435,terrain:[[0,12],[300,13]]};
const view = {side_m:0,height_m:3,pitch_deg:0,fov_deg:70};
w.fixtureView = view;
const setup=(source,ground,z)=>{
    w.fixtureRoute=source;
    w.fixturePoint={x:0,y:0,s:0,h:0,ground,z};
};
const draw = (now,inside=false) => run(`googleScene.frame(fixtureRoute,fixturePoint,fixtureView,${inside},${now})`);
const viewport = () => el('viewLabel').textContent;
const status = () => el('googleSceneStatus').textContent;
const begin = () => el('realBtn').onclick();
const ortho = () => el('taiwanOrthoBtn').onclick();
const mode = value => {el('googleViewMode').value = value;};
const tick = () => new Promise(setImmediate);

try {
    setup(metroNorth,0,0);
    await begin();
    assert.ok(draw(1000));
    assert.match(viewport(),/Google.*俯視/);
    assert.match(status(),/未提供地面高程/);
    assert.equal(mock.lastPose.orientation.pitch,-Math.PI/2);
    assert.ok(mock.lastPose.destination.height>220);
    assert.equal(mock.lastPose.destination.lon,metroNorth.lon);
    mode('cab');
    assert.ok(draw(1040));
    assert.ok(mock.lastPose.orientation.pitch===0);
    assert.ok(mock.lastPose.destination.height<30);

    setup(japan,12,13);
    mode('auto');
    assert.ok(draw(1080));
    assert.ok(mock.lastPose.orientation.pitch===0);
    assert.match(viewport(),/^Google Maps · 3D 實景$/);

    setup(metroSouth,6,-13);
    const renders = mock.renders;
    assert.equal(draw(1120,true),true);
    assert.equal(mock.renders,renders+1);
    assert.match(status(),/隧道內沿列車方向顯示地表/);
    assert.ok(mock.lastPose.destination.height>6);
    assert.ok(mock.lastPose.orientation.pitch===0);
    assert.equal(run('googleScene.tunnelView'),true);
    mode('surface');
    assert.ok(draw(1160,true));
    assert.equal(mock.lastPose.orientation.pitch,-Math.PI/2);
    assert.equal(run('googleScene.surfaceView'),true);
    assert.equal(run('googleScene.tunnelView'),true);

    mode('auto');
    setup(taiwanHighSpeed,12,18);
    mock.tilesVisible=false;
    assert.equal(draw(2000),false);
    assert.ok(mock.lastPose.orientation.pitch===0);
    assert.equal(draw(7000),false);
    assert.equal(mock.lastPose.orientation.pitch,-Math.PI/2);
    const googleViewer=mock.viewers.at(-1);
    assert.equal(draw(22000),false);
    assert.equal(googleViewer.destroyed,true);
    await tick();
    assert.ok(mock.provider);
    assert.match(mock.provider.options.url,/^https:\/\/wmts\.nlsc\.gov\.tw\/wmts\/PHOTO2\/default\/EPSG:3857\/\{z\}\/\{y\}\/\{x\}$/);
    assert.match(mock.provider.options.credit.html,/國土測繪中心/);
    assert.ok(mock.provider.options.credit.showOnScreen);
    assert.equal(draw(22040),false);
    await tick();
    assert.ok(draw(22080));
    assert.match(viewport(),/台灣航照/);
    assert.match(status(),/已切換國土測繪中心/);
    assert.equal(mock.lastPose.destination.height,650);
    assert.ok(!el('googleCredits').hidden);

    setup(japan,12,13);
    assert.equal(draw(22120),false);
    assert.match(status(),/超出台灣航照範圍/);
    assert.equal(el('cesium').style.display,'none');

    setup(metroNorth,0,0);
    mock.tilesVisible=true;
    await begin();
    mock.nextTileError={message:'HTTP 403'};
    assert.equal(draw(22160),false);
    await tick();
    assert.equal(draw(22166),false);
    await tick();
    assert.ok(draw(22172));
    assert.match(status(),/HTTP 403.*已切換國土測繪中心/);

    setup(metroSouth,6,-13);
    w.prompt = () => {throw Error('台灣航照不應要求 Google 金鑰');};
    await ortho();
    assert.equal(draw(22200,true),false);
    await tick();
    assert.ok(draw(22240,true));
    assert.equal(run('googleScene.frameLabel'),'台灣航照');

    mock.imageryVisible=false;
    await ortho();
    mock.nextImageError={error:{statusCode:500}};
    assert.equal(draw(23000,true),false);
    assert.equal(draw(43000,true),false);
    assert.match(status(),/台灣航照圖磚.*HTTP 500/);
    assert.equal(el('cesium').style.display,'none');
    console.log('PASS Taiwan height recovery, Japan cab, tunnel preview, Taiwan orthophoto fallback, attribution, extent and timeout');
} finally {
    await w.happyDOM.close();
}
