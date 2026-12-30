'use strict';
(() => {
    const panel = $('drivingMapPanel');
    const canvas = $('drivingMapCanvas');
    const source = $('drivingMapSource');
    const zoom = $('drivingMapZoom');
    const host = $('drivingMapTiles');
    const attribution = $('drivingMapAttribution');
    const status = $('drivingMapStatus');
    const fallbackArrow = $('drivingMapFallbackArrow');
    let leaflet, tiles, track, arrow, lastDraw = -Infinity, lastSize = '', routeKeys;
    const aiMarkers=new Map();
    let loading, tilesReady = false, tileError = false, center;

    function updateLayers() {
        const showTiles = source.value === 'osm' && tilesReady;
        host.classList.toggle('tilesReady', showTiles);
        canvas.hidden = showTiles;
        fallbackArrow.hidden = showTiles;
        attribution.hidden = !showTiles;
        status.textContent = showTiles ? '' : source.value !== 'osm' ? ''
            : tileError ? '底圖暫時無法載入，顯示路線圖' : '正在載入 OpenStreetMap…';
    }

    async function useSource() {
        const wantTiles = source.value === 'osm';
        if (leaflet && !wantTiles && leaflet.hasLayer(tiles)) leaflet.removeLayer(tiles);
        if (!wantTiles) {updateLayers();return;}
        tileError = false;
        updateLayers();
        if (!leaflet) {
            try {
                if (!window.L) {
                    loading ??= script('https://unpkg.com/leaflet@1.9.4/dist/leaflet.js');
                    await loading;
                }
                if (source.value !== 'osm' || leaflet) return;
                if (!document.querySelector('link[href*="leaflet@1.9.4"]')) {
                    const style = document.createElement('link');
                    style.rel = 'stylesheet';
                    style.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
                    document.head.append(style);
                }
                leaflet = L.map(host, {zoomControl:false, attributionControl:false,
                    dragging:false, scrollWheelZoom:false, touchZoom:false, doubleClickZoom:false,
                    boxZoom:false, keyboard:false, zoomAnimation:false});
                tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                    {maxZoom:19, keepBuffer:1, updateWhenIdle:true});
                tiles.on('tileload', () => {tilesReady = true;updateLayers();});
                tiles.on('tileerror', () => {tileError = true;updateLayers();});
                track = L.polyline([], {color:'#15768c', weight:5, opacity:.95, interactive:false}).addTo(leaflet);
                const symbol = document.createElement('span');
                symbol.className = 'trainMapArrow';
                arrow = L.marker([0,0], {interactive:false, keyboard:false,
                    icon:L.divIcon({html:symbol, className:'drivingMapMarker', iconSize:[30,30], iconAnchor:[15,15]})})
                    .addTo(leaflet);
            } catch {
                loading = null;
                tileError = true;
                updateLayers();
                return;
            }
        }
        if (!leaflet.hasLayer(tiles)) {
            tilesReady = false;
            tiles.addTo(leaflet);
        }
        routeKeys = center = null;
        lastDraw = -Infinity;
        updateLayers();
    }

    function routeLine(scene, position, radius) {
        const start = Math.max(scene.first, position - radius);
        const end = Math.min(scene.last, position + radius);
        const count = Math.max(1, Math.ceil((end - start) / Math.max(15, radius / 80)));
        return Array.from({length:count+1}, (_,i) => scene.baseSample(start+(end-start)*i/count));
    }

    function draw(route, scene, state, position, point, now) {
        if (!panel.open || !scene.baseSample || !point || now - lastDraw < 100) return;
        lastDraw = now;
        const project = RailGoogleScene.geographicProjection(route);
        const [lon,lat] = project(point.x, point.y);
        const angle = (point.path_h ?? point.h) + (state.reverse ? Math.PI : 0);
        const level = Number(zoom.value);
        const metersPerPixel = 156543.03 * Math.cos(lat * Math.PI / 180) / 2 ** level;
        const meters = Math.max(0, Math.round(state.service_direction==='backward' ? scene.last-position : position));
        const chainage = Math.floor(meters / 1000)+'K+'+String(meters % 1000).padStart(3,'0');
        const target = state.target?.name;
        const readout = chainage + (target ? ' · 前方 '+target : '');
        if ($('drivingMapPosition').textContent !== readout) $('drivingMapPosition').textContent = readout;
        const width = host.clientWidth, height = host.clientHeight;
        if (!width || !height) return;
        const radius = Math.max(width, height)*metersPerPixel;
        const lineKey = Math.floor(position / Math.max(50,radius / 6));
        const size = width+'x'+height;
        if (!routeKeys || routeKeys.scene!==scene || routeKeys.level!==level || routeKeys.size!==size
            || routeKeys.lineKey!==lineKey) {
            const points = routeLine(scene, position, radius*1.4);
            routeKeys = {scene, level, size, lineKey, points};
            if (track) track.setLatLngs(points.map(p => {
                const [x,y] = project(p.x,p.y);
                return [y,x];
            }));
        }
        if (leaflet && source.value === 'osm' && leaflet.hasLayer(tiles)) {
            if (size !== lastSize) {leaflet.invalidateSize({pan:false});lastSize=size;}
            if (!center || center.level!==level || center.scene!==scene
                || Math.hypot(center.x-point.x,center.y-point.y)>18*metersPerPixel) {
                leaflet.setView([lat,lon], level, {animate:false});
                center = {level, scene, x:point.x, y:point.y};
            }
            const active=new Set();
            for(const ai of state.traffic?.trains||[]){
                if(!ai.active)continue;
                active.add(ai.name);
                const p=scene.trainSample?.(ai,ai.s)||scene.sample(ai.s);
                const [lng,lt]=project(p.x,p.y);
                if(!aiMarkers.has(ai.name)){
                    const label=document.createElement('span');
                    label.textContent=ai.name;
                    aiMarkers.set(ai.name,L.circleMarker([lt,lng],{radius:5,color:'#573913',weight:2,
                        fillColor:ai.opposing?'#8cbbff':'#ffc05b',fillOpacity:1}).bindTooltip(label).addTo(leaflet));
                }
                aiMarkers.get(ai.name).setLatLng([lt,lng]);
            }
            for(const [name,marker] of aiMarkers)if(!active.has(name)){marker.remove();aiMarkers.delete(name);}
            arrow.setLatLng([lat,lon]);
            arrow.getElement()?.firstElementChild?.style.setProperty('--train-heading', angle+'rad');
            if (tilesReady) return;
        }

        const [c,w,h] = fitCanvas(canvas);
        const x = value => w/2 + (value-point.x)/metersPerPixel;
        const y = value => h/2 - (value-point.y)/metersPerPixel;
        c.fillStyle = '#10222d';c.fillRect(0,0,w,h);
        c.strokeStyle = '#1d3747';c.lineWidth = 1;c.beginPath();
        for (let i=16;i<w;i+=32) {c.moveTo(i,0);c.lineTo(i,h);}
        for (let i=16;i<h;i+=32) {c.moveTo(0,i);c.lineTo(w,i);}
        c.stroke();
        c.strokeStyle = '#59a7b7';c.lineWidth = 5;c.lineCap = 'round';c.lineJoin = 'round';c.beginPath();
        routeKeys.points.forEach((p,i) => i ? c.lineTo(x(p.x),y(p.y)) : c.moveTo(x(p.x),y(p.y)));
        c.stroke();
        if (state.target && Number.isFinite(state.target.center)) {
            const stop = scene.baseSample(state.target.center);
            c.beginPath();c.arc(x(stop.x),y(stop.y),5,0,2*Math.PI);c.fillStyle='#ffe199';c.fill();
        }
        for(const ai of state.traffic?.trains||[]){
            if(!ai.active)continue;
            const p=scene.trainSample?.(ai,ai.s)||scene.sample(ai.s),u=x(p.x),v=y(p.y);
            if(u<0||u>w||v<0||v>h)continue;
            c.fillStyle=ai.opposing?'#8cbbff':'#ffc05b';c.beginPath();c.arc(u,v,5,0,Math.PI*2);c.fill();
            c.font='bold 12px sans-serif';c.textAlign='left';c.fillText(ai.name,u+7,v-6);
        }
        const marker = $('drivingMapOfflineMarker');
        marker.style.setProperty('--train-heading',angle+'rad');
        fallbackArrow.hidden = false;
    }

    source.addEventListener('change', () => {routeKeys = null;void useSource();});
    window.RailDrivingMap = {draw};
})();
