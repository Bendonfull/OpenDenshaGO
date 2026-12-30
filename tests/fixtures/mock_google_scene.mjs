import {readFileSync} from 'node:fs';

function event() {
    const listeners = [];
    return {
        addEventListener(handler) {listeners.push(handler);},
        emit(value) {for (const handler of listeners) handler(value);},
    };
}

export function mockGoogle(w) {
    const raw = readFileSync(new URL('../../static/egm96_30min.bin', import.meta.url));
    const grid = raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
    const originalFetch = w.fetch;
    w.fetch = (url, ...options) => url === 'egm96_30min.bin'
        ? Promise.resolve({ok:true, arrayBuffer:async () => grid})
        : originalFetch(url, ...options);

    const mock = {tilesVisible:true, onRoot:null, nextTileError:null, renders:0, viewers:[], imageryVisible:true, nextImageError:null};
    class Cartesian3 {
        static fromDegrees(lon, lat, height, ellipsoid, result = new Cartesian3()) {
            return Object.assign(result, {lon, lat, height});
        }
    }
    w.prompt = () => 'test-only-key';
    w.Cesium = {
        Cartesian3,
        Color:{TRANSPARENT:{alpha:0}},
        Matrix4:{
            multiplyByPoint(view, point, result) {
                const {destination, orientation:{heading,pitch}} = view;
                const east = (point.lon - destination.lon) * 111320 * Math.cos(point.lat * Math.PI / 180);
                const north = (point.lat - destination.lat) * 111320;
                const up = point.height - destination.height;
                const forward = east * Math.sin(heading) + north * Math.cos(heading);
                return Object.assign(result, {
                    x:east * Math.cos(heading) - north * Math.sin(heading),
                    y:up * Math.cos(pitch) - forward * Math.sin(pitch),
                    z:-(forward * Math.cos(pitch) + up * Math.sin(pitch)),
                });
            },
        },
        Ellipsoid:{WGS84:{}},
        Globe:class {},
        Rectangle:{fromDegrees:(...bounds) => bounds},
        Credit:class {constructor(html, showOnScreen) {Object.assign(this, {html, showOnScreen});}},
        WebMercatorTilingScheme:class {},
        UrlTemplateImageryProvider:class {
            constructor(options) {
                this.options=options;
                this.errorEvent=event();
                mock.provider=this;
            }
            requestImage() {
                return Promise.resolve(mock.imageryVisible ? {} : undefined);
            }
        },
        Viewer:class {
            constructor(host, options) {
                this.host = host;
                this.options = options;
                this.camera = {
                    frustum:{get fovy() {return this.fov;}},
                    setView:pose => {mock.lastPose = this.camera.viewMatrix = pose;},
                };
                this.scene = {screenSpaceCameraController:{}, primitives:{add:tiles => {this.tiles = tiles;}}};
                this.imageryLayers = {addImageryProvider:provider => {this.provider=provider;}};
                mock.viewers.push(this);
            }
            destroy() {this.destroyed = true;}
            resize() {}
            render() {
                mock.renders++;
                if (this.provider) {
                    if (mock.nextImageError) {
                        this.provider.errorEvent.emit(mock.nextImageError);
                        mock.nextImageError=null;
                    }
                    this.provider.requestImage(1,2,17);
                    return;
                }
                if (mock.nextTileError) {
                    this.tiles.tileFailed.emit(mock.nextTileError);
                    mock.nextTileError = null;
                }
                if (mock.tilesVisible) this.tiles.tileVisible.emit({});
            }
        },
        async createGooglePhotorealistic3DTileset(api, options) {
            mock.api = api;
            mock.options = options;
            if (mock.onRoot) await mock.onRoot();
            const tiles = mock.tiles = {tileVisible:event(), tileFailed:event(), destroy() {this.destroyed = true;}};
            return tiles;
        },
    };
    return mock;
}
