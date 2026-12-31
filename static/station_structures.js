/* Station structures and equipment shared by both cockpit renderers. */
(function (root) {
'use strict';

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const stationObjects = root.RailStationObjects ||
    (typeof module !== 'undefined' ? require('./station_objects.js') : null);
const doorDuration = 650;
const undergroundLightFadeMeters = 100;

function nightAmount(clock) {
    if (!Number.isFinite(clock)) return 0;
    const hour = ((clock % 86400 + 86400) % 86400) / 3600;
    return Math.max(clamp(6 - hour, 0, 1), clamp(hour - 18, 0, 1));
}

function structureType(scene, station, type) {
    if (type !== 'auto') return type;
    const point = scene.sample(station.center);
    if (scene.tunnelAt(station.center)) return 'underground';
    return point.mode === 'elevated' || point.z - point.ground > 2 ? 'elevated' : 'ground';
}

const floorColors = {classic: '#c7c2b2', concrete: '#adb6bb', tile: '#acb6c9', dark: '#626c76'};
const safetyBands = {
    yellow: [[0, .24, '#f4d35b']], white: [[0, .19, '#f5f5e9']],
    double: [[0, .18, '#f4d35b'], [.27, .34, '#f4d35b']], none: []
};

function customRoof(deck) {
    const {canopy = 'auto', columns = 'auto'} = deck.appearance || {};
    return canopy !== 'auto' || columns !== 'auto';
}

function roofProfile(left, right, style) {
    const middle = (right + left) / 2;
    const rise = Math.min(.7, (right - left) * .14);
    if (style === 'gable') return [[left, 0], [middle, rise], [right, 0]];
    if (style === 'arch') return [0, .25, .5, .75, 1]
        .map(t => [left + (right - left) * t, 4 * rise * t * (1 - t)]);
    return [[left, 0], [right, 0]];
}

function doorEdges(station, deck, edges) {
    const appearance = deck.appearance || {};
    const type = appearance.door_type && appearance.door_type !== 'inherit' ? appearance.door_type :
        station.station_scene.structure?.platform_doors ? 'half' : 'none';
    if (type === 'none') return [];
    const reverse = station._sceneDirection === 'backward';
    const install = appearance.door_side || 'adjacent';
    return edges.boarding.flatMap(edge => {
        // Settings are authored facing the route's forward direction.
        const left = (edge === deck.left) !== reverse;
        if (install === (left ? 'right' : 'left')) return [];
        const gap = Math.abs(edge);
        return [{edge, type, side: edge < 0 ? 'left' : 'right',
            adjacent: Math.abs(deck.level) < .6 && gap >= 2.1 - 1e-6 && gap <= 4.5}];
    });
}

function equipmentIsLit(config, underground, night) {
    return config.lighting === 'always' || config.lighting === 'auto' && (night > .03 || underground);
}

// Coordinates are relative to the running track in the current service direction.
function geometry(scene) {
    const points = new Map();
    function vertex(s, x, z) {
        if (!points.has(s)) {
            if (points.size >= 4096) points.clear();
            const point = scene.sample(s);
            points.set(s, {point, cos: Math.cos(point.h), sin: Math.sin(point.h)});
        }
        const {point, cos, sin} = points.get(s);
        return {s,x: point.x + x * cos, y: point.y - x * sin, z: point.z + z};
    }
    function face(s, t, x, y, z, h, color, light = false) {
        return {
            points: [vertex(s, x, z), vertex(s, y, h), vertex(t, y, h), vertex(t, x, z)],
            color, light
        };
    }
    function box(mesh, s, t, left, right, base, top, wall, roof = wall) {
        mesh.push(face(s, t, left, left, base, top, wall), face(s, t, right, right, base, top, wall));
        mesh.push(face(s, t, left, right, top, top, roof), face(s, t, left, right, base, base, wall));
        for (const end of [s, t]) {
            mesh.push({
                points: [vertex(end, left, base), vertex(end, right, base),
                    vertex(end, right, top), vertex(end, left, top)],
                color: wall
            });
        }
    }
    function column(mesh, s, x, base, top, color, round) {
        if (!round) {
            box(mesh, s-.17, s+.17, x-.14, x+.14, base, top, color);
            return;
        }
        for (let i = 0; i < 8; i++) {
            const a = i * Math.PI / 4, b = (i+1) * Math.PI / 4;
            const p = s + Math.sin(a)*.16, q = s + Math.sin(b)*.16;
            const u = x + Math.cos(a)*.16, v = x + Math.cos(b)*.16;
            mesh.push({points: [vertex(p,u,base),vertex(q,v,base),vertex(q,v,top),vertex(p,u,top)],
                color: i > 3 ? '#718891' : color});
        }
    }
    return {vertex, face, box, column};
}

function makeEquipment(scene, station, deck, config, type, edges, doors, geo) {
    const start = Math.max(deck.start, scene.first);
    const end = Math.min(deck.end, scene.last);
    if (end - start < 2) return null;
    const {left, right, level} = deck;
    const width = right - left;
    const middle = (left + right) / 2;
    const floor = level + 0.95;
    const {vertex, face, box, column} = geo;
    const sections = [];
    const access = [];
    const screens = [];
    const center = (start + end) / 2;
    const stationPoint = scene.sample(center);
    const below = stationPoint.ground - stationPoint.z;
    const {canopy = 'auto', columns = 'auto'} = deck.appearance || {};
    const roofed = deck.roof || type === 'underground';
    const structureRoofs = type !== 'none' || roofed && customRoof(deck);
    const roof = level + (type === 'underground' ? 4.58 : type === 'none' ? 4.75 : 5.25);
    const profile = roofProfile(left, right, canopy);

    // Split long meshes into bounded cells for depth sorting and range culling.
    if (structureRoofs || config.lighting !== 'off') {
        for (let a = start; a < end; a += 12) {
            sections.push({start: a, end: Math.min(end, a + 12), index: sections.length});
        }
    }

    function sectionMeshes(section) {
        if (section.geometry) return section.geometry;
        const {start: a, end: b, index} = section;
        const s = (a + b) / 2;
        const accessClear = config.access === 'none' || Math.abs(s - center) > 7;
        const mesh = [];
        const detail = [];
        const lamps = [];
        if (structureRoofs && roofed) {
            const color = type === 'underground' ? '#bec8cd' : '#8da9b4';
            for (let i = 1; i < profile.length; i++) {
                const [x, h] = profile[i-1], [y, k] = profile[i];
                mesh.push(face(a, b, x, y, roof+h, roof+k, color));
            }
            for (const edge of [left, right]) {
                mesh.push(face(a, b, edge, edge, roof - 0.28, roof,
                    type === 'underground' ? '#547e93' : '#37687e'));
            }
            for (const edge of edges.closed) {
                if (type === 'underground' && deck.style !== 'enclosed') {
                    mesh.push(face(a, b, edge, edge, floor, roof - 0.28, '#a6b9c1'));
                    mesh.push(face(a, b, edge + (edge === left ? 0.02 : -0.02),
                        edge + (edge === left ? 0.02 : -0.02), floor + 1.25, floor + 1.48, '#477e94'));
                }
            }
            if (columns !== 'none' && (type !== 'underground' || columns !== 'auto') &&
                accessClear && b - a > .34) {
                const post = edges.closed.length === 1
                    ? edges.closed[0] + (edges.closed[0] === left ? 0.42 : -0.42) : middle;
                const cap = profile.findIndex(([x]) => x >= post);
                const [aX, aH] = profile[cap-1], [bX, bH] = profile[cap];
                const height = roof + aH + (bH - aH) * (post - aX) / (bX - aX);
                column(detail, s, post, floor, height, '#55717c', columns === 'round');
            }
        }
        if (type === 'elevated' && level - below > 2.8) {
            const underside = level - 0.64;
            mesh.push(face(a, b, left, right, underside, underside, '#778e98'));
            for (const edge of [left, right]) {
                mesh.push(face(a, b, edge, edge, underside, level + 0.06, '#a0afb5'));
            }
            // The supports stay under the platform footprint, away from adjacent rails.
            if (index % 2 === 0 && b - a > 1.04 && station._platformSurfaces.every(other =>
                other === deck || other.level >= level || middle < other.left || middle > other.right)) {
                box(detail, s - 0.52, s + 0.52, middle - 0.42, middle + 0.42,
                    Math.max(below, level - 18), underside, '#81959d');
            }
        }
        if (config.lighting !== 'off') {
            const height = roofed ? (structureRoofs ? roof : level + 4.68) - .10 : floor + 2.84;
            const lightStart = Math.max(a, s - 1.2);
            const lightEnd = Math.min(b, s + 1.2);
            if (!roofed && accessClear && b - a > .16) box(detail, s - 0.08, s + 0.08, middle - 0.09, middle + 0.09,
                floor, height, '#597582');
            mesh.push(face(lightStart, lightEnd, middle - 0.17, middle + 0.17, height, height, '#718690'));
            // Separate emissive faces from their housings to avoid depth fighting.
            lamps.push(face(lightStart, lightEnd, middle - 0.13, middle + 0.13,
                height - 0.035, height - 0.035, '#fff0ba', true));
            lamps.push(face(Math.max(a, s - 2.6), Math.min(b, s + 2.6), left + 0.26, right - 0.26,
                floor + 0.015, floor + 0.015, '#c9be9b', true));
        }
        section.geometry = {mesh, detail, lamps};
        return section.geometry;
    }

    if (config.access !== 'none') {
        const types = config.access === 'both' ? ['stairs', 'escalator'] : [config.access];
        const wide = types.length === 2 && width >= 4.2;
        const run = Math.min(6, (end - start) * (types.length === 2 && !wide ? 0.36 : 0.65));
        const lengthSign = station._sceneDirection === 'backward' ? -1 : 1;
        for (const [index, kind] of types.entries()) {
            const position = center + (types.length === 2 && !wide ? (index - 0.5) * (run + 0.6) * lengthSign : 0);
            const halfWidth = Math.min(0.65, width * 0.28);
            const x = middle + (wide ? (index - 0.5) * 1.65 * lengthSign : 0);
            const a = position - run * lengthSign / 2;
            const b = position + run * lengthSign / 2;
            const rise = Math.min(2.3, run * 0.42);
            const z = floor + 0.02;
            const mesh = [];
            const detail = [];
            for (const side of [x - halfWidth, x + halfWidth]) {
                const wall = (bottom, top, color) => ({
                    points: [vertex(a, side, z + bottom), vertex(a, side, z + top),
                        vertex(b, side, z + rise + top), vertex(b, side, z + rise + bottom)],
                    color
                });
                mesh.push(wall(-0.08, 0.13, kind === 'stairs' ? '#71858f' : '#537f93'));
                mesh.push(wall(0.77, 0.85, '#344e5b'));
            }
            const treads = (count, phase, target) => {
                for (let i = 0; i <= count; i++) {
                    const u = clamp((i + phase) / count, 0, 1);
                    const v = clamp((i + phase + 1) / count, 0, 1);
                    const from = a + (b - a) * u, to = a + (b - a) * v;
                    const step = z + rise * u, upper = z + rise * v;
                    if (v <= u) continue;
                    target.push(face(from, to, x - halfWidth, x + halfWidth, step, step, '#52626b'));
                    target.push({
                        points: [vertex(to, x - halfWidth, step), vertex(to, x + halfWidth, step),
                            vertex(to, x + halfWidth, upper), vertex(to, x - halfWidth, upper)],
                        color: kind === 'stairs' ? '#a5abad' : '#6f8b94'
                    });
                }
            };
            if (kind === 'stairs') treads(11, 0, detail);
            const sloped = {
                points: [vertex(a, x - halfWidth, z - .02), vertex(a, x + halfWidth, z - .02),
                    vertex(b, x + halfWidth, z + rise - .02), vertex(b, x - halfWidth, z + rise - .02)],
                color: '#667680'
            };
            access.push({start: Math.min(a, b), end: Math.max(a, b), kind, mesh, detail, treads, sloped});
        }
    }

    for (const {edge: edgeSide, type: doorType, adjacent, side} of doors) {
        const x = edgeSide + (edgeSide === left ? 0.075 : -0.075);
        const full = doorType === 'full';
        const panelTop = floor + (full ? 2.92 : 1.55);
        const headerTop = panelTop + (full ? .20 : .12);
        const sill = floor + (full ? .48 : .72);
        const baseColor = full ? '#345866' : '#497487';
        const glassColor = full ? '#a2c6d2' : '#97bec8';
        const headerColor = full ? '#344954' : '#365d6e';
        const fixed = [], bays = [];
        const count = Math.max(1, Math.floor((end - start) / 4.8));
        const pitch = (end - start) / count;
        const group = pitch * 3;
        for (let i = 0; i < count; i += 3) {
            const a = start + i * pitch, b = Math.min(end, a + group);
            fixed.push({start: a, end: b});
        }
        for (let i = 0; i < count; i++) {
            const a = start + i * pitch, b = a + pitch, mid = (a + b) / 2;
            const gap = Math.min(1, pitch * .24);
            bays.push({start: a, end: b, mid, gap});
        }
        function distantFaces(item) {
            const {start: a, end: b} = item;
            return item.mesh ??= [face(a, b, x, x, floor + .09, full ? sill : panelTop, '#578ca0'),
                face(a, b, x, x, panelTop, headerTop, headerColor)];
        }
        function fullPanel(a, b, plane, lower, frame) {
            const jamb = Math.min(.085, (b - a) / 3);
            // Leave the window open in the mesh so both renderers show the platform behind it.
            return [
                face(a, b, plane, plane, floor + .09, sill, lower),
                face(a, a + jamb, plane, plane, sill, panelTop, frame),
                face(b - jamb, b, plane, plane, sill, panelTop, frame)
            ];
        }
        function fixedFaces(bay) {
            if (bay.mesh) return bay.mesh;
            const {start: a, end: b, mid, gap} = bay;
            const mesh = [face(a, b, x, x, panelTop, headerTop, headerColor)];
            for (const [u, v] of [[a, mid - gap], [mid + gap, b]]) {
                if (full) mesh.push(...fullPanel(u, v, x, baseColor, '#537e90'));
                else mesh.push(face(u, v, x, x, floor + .09, panelTop, baseColor));
            }
            return bay.mesh = mesh;
        }
        function leaves(bay, amount) {
            const {mid, gap} = bay;
            // Panels slide behind the fixed partitions as the central opening widens.
            const edge = gap * amount, inward = x + (edgeSide === left ? .018 : -.018);
            const mesh = [];
            for (const [a, b] of [[mid - gap, mid - edge], [mid + edge, mid + gap]]) {
                if (b - a < .002) continue;
                if (full) mesh.push(...fullPanel(a, b, inward, '#608d9e', glassColor));
                else mesh.push(face(a, b, inward, inward, floor + .10, sill, '#608d9e'),
                    face(a, b, inward, inward, sill, panelTop, glassColor));
            }
            return mesh;
        }
        screens.push({fixed, bays, distantFaces, fixedFaces, leaves, adjacent, side, group});
    }
    return {start, end, sections, sectionMeshes, access, screens};
}

function makeHall(scene, station, geo) {
    const p = scene.sample(station.center);
    const limits = scene.crossSection(station.center);
    // Place the hall outside the whole track envelope, including bypass tracks.
    // Prefer the canonical right even when the service runs in reverse.
    const right = station._sceneDirection !== 'backward';
    const extra = station._extraTracks.map(track => track.offset);
    const left = right ? Math.max(limits.right, ...extra.map(x => x + 3.4)) + 2 :
        Math.min(limits.left, ...extra.map(x => x - 3.4)) - 9;
    const start = Math.max(scene.first, station.center - 11);
    const end = Math.min(scene.last, station.center + 11);
    const ground = p.ground - p.z + 0.30;
    const mesh = [], lights = [];
    geo.box(mesh, start, end, left, left + 7, ground, ground + 4.25, '#a8b7b8', '#617f8e');
    const front = right ? left - 0.025 : left + 7.025;
    for (let s = start + 0.65; s + 2.05 < end; s += 3.3) {
        mesh.push(geo.face(s, s + 2.05, front, front, ground + 1.2, ground + 3.15, '#446a7c'));
        const light = front + (right ? -0.02 : 0.02);
        lights.push(geo.face(s + 0.11, s + 1.94, light, light, ground + 1.3, ground + 3.05, '#ddb988', true));
    }
    return {start, end, mesh, lights};
}

function visibleRows(rows, near, far) {
    let lo = 0, hi = rows.length;
    while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (rows[mid].end < near) lo = mid + 1;
        else hi = mid;
    }
    const result = [];
    for (let i = lo; i < rows.length && rows[i].start <= far; i++) result.push(rows[i]);
    return result;
}

function create(scene, platformEdges) {
    const entries = [];
    for (const station of scene.platforms) {
        if (!station.station_scene) continue;
        const config = {type: 'none', access: 'none', lighting: 'off', ...station.station_scene.structure};
        const type = structureType(scene, station, config.type);
        const underground = type === 'underground' || !!scene.tunnelAt(station.center);
        const objects = station.station_scene.objects || [];
        const active = config.type !== 'none' || config.access !== 'none' ||
            config.platform_doors || config.lighting !== 'off';
        const kindsByDeck = new Map();
        for (const row of objects) {
            if (!kindsByDeck.has(row.platform_id)) kindsByDeck.set(row.platform_id, new Set());
            kindsByDeck.get(row.platform_id).add(row.kind);
        }
        const decks = station._platformSurfaces.map(deck => {
            const edges = platformEdges(station, deck);
            const doors = doorEdges(station, deck, edges);
            deck.objectKinds = kindsByDeck.get(deck.id);
            return {deck, edges, doors};
        });
        if (!active && !objects.length && !decks.some(({deck, doors}) => customRoof(deck) || doors.length)) continue;
        const doorSides = new Set(decks.flatMap(({doors}) => doors.filter(door => door.adjacent).map(door => door.side)));
        station._structureRoof = type !== 'none';
        entries.push({station, config, type, underground, decks, objects, active,
            start: station.start, end: station.end, doorSides});
    }

    // Combine overlapping platforms so the nearest illuminated edge is
    // always one of the two intervals adjacent to the camera.
    const litPlatforms = [];
    for (const entry of entries) {
        if (!entry.underground || entry.config.lighting !== 'auto') continue;
        const previous = litPlatforms.at(-1);
        if (previous && entry.start <= previous.end) previous.end = Math.max(previous.end, entry.end);
        else litPlatforms.push({start: entry.start, end: entry.end});
    }
    const byId = new Map(entries.filter(entry => entry.station.station_id != null)
        .map(entry => [entry.station.station_id, entry]));
    const maxEnds = [];
    for (const entry of entries) maxEnds.push(Math.max(entry.end, maxEnds.at(-1) ?? -Infinity));
    const geo = geometry(scene);
    const cache = new Map();

    function prepare(entry) {
        let built = cache.get(entry);
        if (built) {
            cache.delete(entry);
        } else {
            const {station, config, type, decks} = entry;
            built = {decks: decks.map(({deck, edges, doors}) => makeEquipment(scene, station, deck, config, type,
                edges, doors, geo)).filter(Boolean),
                hall: type === 'ground' && !scene.tunnelAt(station.center) ? makeHall(scene, station, geo) : null};
        }
        cache.set(entry, built);
        if (cache.size > 6) cache.delete(cache.keys().next().value);
        return built;
    }

    const placements = [];
    for (const entry of entries) {
        const {station, decks, objects} = entry;
        const direction = station._sceneDirection;
        for (const item of objects) {
            const deck = decks.find(row => row.deck.id === item.platform_id)?.deck;
            if (!deck) continue;
            const s = deck.center + (direction === 'backward' ? -1 : 1) * (Number(item.position_m) || 0);
            if (s < scene.first || s > scene.last) continue;
            placements.push({start: s - 1.5, end: s + 1.5, entry, deck, item, direction});
        }
    }
    placements.sort((a, b) => a.start - b.start);
    const meshCache = new Map();

    function drawObjects(near, far, state, quality, night, emit) {
        if (!stationObjects) return;
        const range = {performance: 140, balanced: 260, high: 390}[quality] ?? 390;
        for (const placement of visibleRows(placements, near, Math.min(far, near + range))) {
            const {entry, deck, item, direction} = placement;
            const draw = meshCache.get(placement) ?? stationObjects.make(scene, deck, item, direction);
            meshCache.delete(placement);
            meshCache.set(placement, draw);
            if (meshCache.size > 384) meshCache.delete(meshCache.keys().next().value);
            draw(emit, stationObjects.textFor(item, entry.station, deck, state.clock),
                equipmentIsLit(entry.config, entry.underground, night));
        }
    }

    function draw(near, far, state, quality, emit) {
        const detail = {performance: 100, balanced: 180, high: 260}[quality] ?? 260;
        const night = state.solar?.night ?? nightAmount(state.clock);
        const motion = state.stationDoorMotion;
        const drawMesh = faces => {
            if (emit.visible && !emit.visible(faces)) return;
            for (const row of faces) emit(row.points, row.color, null, !!row.light);
        };
        let lo = 0, hi = maxEnds.length;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (maxEnds[mid] < near) lo = mid + 1;
            else hi = mid;
        }
        for (let i = lo; i < entries.length && entries[i].start <= far; i++) {
            const entry = entries[i];
            if (entry.end < near) continue;
            const {station, config, underground} = entry;
            const built = prepare(entry);
            const lit = equipmentIsLit(config, underground, night);
            if (built.hall && built.hall.start < far && built.hall.end > near) {
                drawMesh(built.hall.mesh);
                if (lit) drawMesh(built.hall.lights);
            }
            for (const deck of built.decks) {
                if (deck.end < near || deck.start > far) continue;
                for (const item of visibleRows(deck.sections, near, far)) {
                    const {mesh, lamps, detail: nearMeshes} = deck.sectionMeshes(item);
                    drawMesh(mesh);
                    if (lit) drawMesh(item.start < near + detail ? lamps : lamps.slice(0, 1));
                    if (item.start < near + detail) drawMesh(nearMeshes);
                }
                for (const item of deck.access) {
                    if (item.end < near || item.start > far) continue;
                    drawMesh(item.mesh);
                    if (item.start >= near + detail) {
                        drawMesh([item.sloped]);
                    } else if (item.kind === 'stairs') {
                        drawMesh(item.detail);
                    } else {
                        const steps = [];
                        item.treads(10, ((state.elapsed || 0) * 1.8) % 1 - 1, steps);
                        drawMesh(steps);
                    }
                }
                for (const screen of deck.screens) {
                    // A single range per LOD, using whole sections so no boundary gap appears.
                    const detailEnd = deck.start + Math.ceil((near + detail - deck.start) / screen.group) * screen.group;
                    for (const item of visibleRows(screen.fixed, Math.max(near, detailEnd), far)) {
                        if (item.start >= detailEnd - .001) drawMesh(screen.distantFaces(item));
                    }
                    const active = motion && motion.stationId === station.station_id && screen.adjacent && motion.sides.has(screen.side);
                    const length = state.train?.length ?? station.platform;
                    for (const bay of visibleRows(screen.bays, near, Math.min(far, detailEnd))) {
                        if (bay.start >= detailEnd - .001) continue;
                        drawMesh(screen.fixedFaces(bay));
                        const atTrain = active && Math.abs(bay.mid - (motion.stop - length / 2)) < length / 2;
                        drawMesh(atTrain && motion.amount > 0 ? screen.leaves(bay, motion.amount) : (bay.closed ??= screen.leaves(bay, 0)));
                    }
                }
            }
        }
        drawObjects(near, far, state, quality, night, emit);
    }

    function undergroundLightBlend(s) {
        let lo = 0, hi = litPlatforms.length;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (litPlatforms[mid].end < s) lo = mid + 1;
            else hi = mid;
        }
        const before = lo > 0 ? s - litPlatforms[lo - 1].end : Infinity;
        const ahead = lo < litPlatforms.length ? litPlatforms[lo].start - s : Infinity;
        const t = clamp(1 - Math.min(before, ahead) / undergroundLightFadeMeters, 0, 1);
        return t * t * (3 - 2 * t);
    }
    return {draw, active: entries.some(entry => entry.active), undergroundLightBlend, doorSides: id => byId.get(id)?.doorSides};
}

function doorAnimator() {
    let motion = null;
    let session = null;
    function progress(now) {
        const t = clamp((now - motion.since) / doorDuration, 0, 1);
        return motion.from + (motion.target - motion.from) * t * t * (3 - 2 * t);
    }
    return function sample(structures, state, now) {
        const id = state.doors ? state.door_station_id : null;
        const available = id == null ? null : structures?.doorSides(id);
        const sides = new Set(available ? [...available].filter(side =>
            state.door_side === 'both' || state.door_side === side) : []);
        const target = sides.size ? 1 : 0;
        if (state.session_id !== session) {
            session = state.session_id;
            motion = null;
            if (target) motion = {stationId: id, sides, stop: state.s, from: 1, target: 1, since: now};
        }
        if (target && (!motion || motion.stationId !== id)) {
            motion = {stationId: id, sides, stop: state.s, from: 0, target: 1, since: now};
        } else if (motion && motion.target !== target) {
            motion = {...motion, from: progress(now), target, since: now};
        }
        if (!motion) return null;
        const amount = progress(now);
        if (!target && !amount) {
            motion = null;
            return null;
        }
        return {...motion, amount};
    };
}

const api = {create, nightAmount, doorAnimator, customRoof, roofProfile, floorColors, safetyBands};
if (typeof module !== 'undefined') module.exports = api;
root.RailStationStructures = api;
})(typeof window === 'undefined' ? globalThis : window);
