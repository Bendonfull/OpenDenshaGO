const assert = require('node:assert/strict');
const L = require('../static/station_layout.js');
const structures = require('../static/station_structures.js');
const S = require('../static/scenery.js');
const O = require('../static/station_objects.js');

const cfg = {type: 'auto', access: 'both', lighting: 'auto', platform_doors: true};
function fixture(mode = 'ground', direction = 'forward', track = 'T0', lighting = 'auto', decorate = null) {
    const z = mode === 'underground' ? -10 : mode === 'elevated' ? 10 : 0;
    const points = [0, 1400].map(s => ({s, x: 0, y: s, z, h: 0, ground: 0, mode}));
    const layout = L.ensure(L.preset('island', 'right', 'open'));
    layout.structure = {...cfg, lighting};
    layout.stopping_tracks = {forward: ['T0', 'T1'], backward: ['T0', 'T1']};
    layout.active_tracks.forward = layout.active_tracks.backward = track;
    if (decorate) decorate(layout);
    const st = {name: '同名站', center: 580, platform: 160, station_id: 1, station_scene: layout,
        platform_side: L.sideForTrack(layout, track, direction)};
    return S.create(points, [st], {direction});
}

function capture(scene, state, quality='high', near=500, far=670) {
    const faces = [];
    scene.structures.draw(near, far, state, quality, (points, color, text, light) => {
        assert(points.every(point => ['x', 'y', 'z'].every(key => Number.isFinite(point[key]))));
        faces.push({points, color, text, light});
    });
    return faces;
}
const base = {session_id: 'test', elapsed: 12, clock: 8 * 3600, s: 640, train: {length: 120}};
const count = (faces, color) => faces.filter(face => face.color === color).length;

assert.equal(structures.nightAmount(24 * 3600 + 4 * 3600), 1);
assert.equal(structures.nightAmount(18.5 * 3600), 0.5);
assert.equal(structures.nightAmount(6 * 3600), 0);

const ground = fixture();
const day = capture(ground, base);
const night = capture(ground, {...base, clock: 22 * 3600});
assert(count(day, '#a8b7b8') > 0, 'ground station hall');
assert(count(day, '#a5abad') > 0 && count(day, '#6f8b94') > 0, 'stairs and escalator');
assert.equal(day.filter(face => face.light).length, 0);
assert(night.some(face => face.light && face.color === '#fff0ba'));
assert(count(capture(fixture('elevated'), base), '#778e98') > 0, 'elevated structure underside');
const undergroundScene = fixture('underground');
const underground = capture(undergroundScene, base);
assert(count(underground, '#bec8cd') > 0, 'underground ceiling');
assert(underground.some(face => face.light), 'underground lighting in daytime');
for (const scene of [undergroundScene, fixture('underground', 'backward')]) {
    const {start, end} = scene.platforms[0];
    const approach = [start - 101, start - 100, start - 50, start, start + 1];
    const departure = [end + 101, end + 100, end + 50, end, end - 1];
    assert.deepEqual(approach.map(scene.structures.undergroundLightBlend), [0, 0, 0.5, 1, 1]);
    assert.deepEqual(departure.map(scene.structures.undergroundLightBlend), [0, 0, 0.5, 1, 1]);
    for (const [outside, middle, edge] of [[start - 100, start - 50, start], [end + 100, end + 50, end]]) {
        assert(scene.shade(outside) > scene.shade(middle));
        assert(scene.shade(middle) > scene.shade(edge));
    }
}
for (const scene of [ground, fixture('underground', 'forward', 'T0', 'always'),
    fixture('underground', 'forward', 'T0', 'off')]) {
    assert.equal(scene.structures.undergroundLightBlend(580), 0);
}
assert(capture(ground, base, 'performance', 400, 670).length <
    capture(ground, base, 'high', 400, 670).length, 'far detail uses simplified geometry');
assert.equal(capture(ground, base, 'high', 100, 200).length, 0, 'offscreen station culled');

const animate = structures.doorAnimator();
const opened = {...base, doors: true, door_station_id: 1, door_side: 'right'};
assert.equal(animate(ground.structures, base, 0), null);
assert.equal(animate(ground.structures, {...opened, door_station_id: 2}, 0), null);
assert.equal(animate(ground.structures, {...opened, door_side: 'left'}, 0), null);
assert.equal(animate(ground.structures, opened, 0).amount, 0);
const partial = animate(ground.structures, opened, 325);
assert.equal(partial.amount, 0.5);
const full = animate(ground.structures, opened, 650);
const closedLeaves = day.filter(face => face.color === '#97bec8');
const openLeaves = capture(ground, {...opened, stationDoorMotion: full}).filter(face => face.color === '#97bec8');
assert(openLeaves.length > 0, 'other tracks and panels beyond the train stay closed');
assert(openLeaves.length < closedLeaves.length, 'only active track and train length open');
assert(openLeaves.some(face => face.points[0].x > 2), 'other side of island remains closed');
assert.equal(animate(ground.structures, base, 650).target, 0);
assert.equal(animate(ground.structures, base, 975).amount, .5);
assert.equal(animate(ground.structures, base, 1300), null);
assert.equal(animate(ground.structures, {...opened, session_id:'new'}, 2000).amount, 1);

const reverse = fixture('ground', 'backward');
assert.deepEqual([...reverse.structures.doorSides(1)], ['left']);
const otherTrack = fixture('ground', 'backward', 'T1');
assert.deepEqual([...otherTrack.structures.doorSides(1)], ['right']);

const fullScreen = cfg => {
    cfg.structure.platform_doors = false;
    cfg.platforms[0].roof = true;
    cfg.platforms[0].appearance = {door_type:'full',door_side:'left',canopy:'arch',columns:'round'};
    cfg.objects = ['nameplate','platform_number','clock','bench','lamp'].map((kind, index) => ({
        id:'O'+index, kind, platform_id:cfg.platforms[0].id, position_m:index*6-12, offset_m:0.6,
        height_m:0.25, rotation_deg:30, text:kind==='nameplate'?'設備測試站':''
    }));
};
const decorated = fixture('ground', 'forward', 'T0', 'auto', fullScreen);
const decoratedReverse = fixture('ground', 'backward', 'T0', 'auto', fullScreen);
assert.deepEqual([...decorated.structures.doorSides(1)], ['right']);
assert.deepEqual([...decoratedReverse.structures.doorSides(1)], ['left']);
const dayDecor = capture(decorated, base);
const nightDecor = capture(decorated, {...base, clock: 22*3600+15*60});
const doorGlass = dayDecor.filter(face=>face.color==='#a2c6d2');
assert(doorGlass.some(face=>Math.max(...face.points.map(p=>p.z))>3.7), 'full height glazing');
assert(!dayDecor.some(face=>face.color==='#97bec8'), 'one typed door rather than inherited half-height');
assert(dayDecor.some(face=>face.color==='#718891'), 'round column facets');
assert(dayDecor.some(face=>face.text==='設備測試站'));
assert(dayDecor.some(face=>face.text==='P1 月台'));
assert(nightDecor.some(face=>face.text==='22:15'));
assert(dayDecor.some(face=>face.color==='#a98761'), 'bench seat');
assert(!dayDecor.some(face=>face.color==='#f4dea0') && nightDecor.some(face=>face.color==='#f4dea0' && face.light));
const opening=structures.doorAnimator();
opening(decorated.structures,base,0);
opening(decorated.structures,opened,0);
assert(capture(decorated,{...opened,stationDoorMotion:opening(decorated.structures,opened,650)})
    .filter(face=>face.color==='#a2c6d2').length<doorGlass.length,'custom full-height leaves animate');
assert(!capture(decorated,base,'performance',50,670).some(face=>face.text==='設備測試站'),'distant equipment culled');
const deck=decorated.platforms[0]._platformSurfaces[0];
function bench(rotation) {
    let seat;
    O.make(decorated,deck,{kind:'bench',position_m:10,rotation_deg:rotation},'forward')(
        (points,color)=>{if(color==='#a98761')seat=points;});
    return Math.max(...seat.map(p=>p.x))-Math.min(...seat.map(p=>p.x));
}
assert(bench(0)>bench(90),'rotation turns object around its vertical axis');

console.log('PASS station structures, lights, LOD, platform-door motion, direction and selected track');
