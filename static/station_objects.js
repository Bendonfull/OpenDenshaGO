/* Platform-relative equipment geometry shared by Canvas and WebGL. */
(function (root) {
'use strict';

function make(scene, deck, object, direction) {
    const sign = direction === 'backward' ? -1 : 1;
    const s = deck.center + sign * (Number(object.position_m) || 0);
    const side = (deck.left + deck.right) / 2 + sign * (Number(object.offset_m) || 0);
    const elevation = deck.level + 0.95 + (Number(object.height_m) || 0);
    const point = scene.sample(s);
    const ch = Math.cos(point.h), sh = Math.sin(point.h);
    const angle = (Number(object.rotation_deg) || 0) * Math.PI / 180;
    const co = Math.cos(angle), si = Math.sin(angle);
    function vertex(u, v, height) {
        const lateral = side + sign * (co * u - si * v);
        const along = sign * (si * u + co * v);
        return {s: (point.s ?? s) + along, x: point.x + lateral * ch + along * sh,
            y: point.y - lateral * sh + along * ch, z: point.z + elevation + height};
    }

    const mesh = [];
    const face = (coordinates, color, text = null, light = false) =>
        ({points: coordinates.map(row => vertex(...row)), color, text, light});
    function box(left, right, start, end, foot, top, color, cap = color) {
        const a = [left, start, foot], b = [right, start, foot];
        const c = [right, end, foot], d = [left, end, foot];
        const A = [left, start, top], B = [right, start, top];
        const C = [right, end, top], D = [left, end, top];
        mesh.push(face([a, b, B, A], color), face([b, c, C, B], color),
            face([c, d, D, C], color), face([d, a, A, D], color),
            face([A, B, C, D], cap), face([d, c, b, a], color));
    }

    let signs = [], lens = null;
    switch (object.kind) {
    case 'bench':
        box(-.82, .82, -.25, .25, .42, .51, '#566a72', '#a98761');
        box(-.82, .82, .18, .26, .51, .91, '#84694f');
        for (const u of [-.61, .61]) box(u-.06, u+.06, -.18, .18, 0, .42, '#50626a');
        break;
    case 'lamp':
        box(-.10, .10, -.09, .09, 0, 2.46, '#576a74');
        box(-.54, .54, -.18, .18, 2.40, 2.55, '#657e8f');
        lens = face([[-.47,-.14,2.395],[.47,-.14,2.395],[.47,.14,2.395],[-.47,.14,2.395]], '#f4dea0', null, true);
        break;
    default: {
        const name = object.kind === 'nameplate';
        const clock = object.kind === 'clock';
        const width = name ? 2.7 : clock ? .92 : 1.1;
        const height = clock ? .36 : .54, bottom = name ? 1.72 : 1.88;
        box(-.045,.045,-.045,.045,0,bottom,'#5b7079');
        box(-width/2,width/2,-.05,.05,bottom,bottom+height,clock?'#25343d':'#355965');
        signs = [-1,1].map(side => {
            const v = side * .053;
            const left = side * width/2 * .96;
            return face([[left,v,bottom+.035],[-left,v,bottom+.035],
                [-left,v,bottom+height-.035],[left,v,bottom+height-.035]], '#eef2e7');
        });
    }
    }

    return function draw(emit, text, lit) {
        for (const item of mesh) emit(item.points, item.color);
        if (lit && lens) emit(lens.points, lens.color, lens.text, lens.light);
        for (const item of signs) emit(item.points, item.color, text, false);
    };
}

function textFor(item, station, deck, clock) {
    if (item.kind === 'nameplate') return item.text || station.name;
    if (item.kind === 'platform_number') return item.text || deck.id + ' 月台';
    if (item.kind !== 'clock') return null;
    const minute = Math.floor((Number.isFinite(clock) ? clock : 0) / 60);
    const hh = ((Math.floor(minute / 60) % 24) + 24) % 24;
    const mm = ((minute % 60) + 60) % 60;
    return [hh, mm].map(value => String(value).padStart(2, '0')).join(':');
}

const api = {make, textFor};
if (typeof module !== 'undefined') module.exports = api;
root.RailStationObjects = api;
})(typeof window === 'undefined' ? globalThis : window);
