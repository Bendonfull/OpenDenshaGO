'use strict';
(() => {
    const CDN = 'https://cesium.com/downloads/cesiumjs/releases/1.127/Build/Cesium/';
    const GRID_URL = 'egm96_30min.bin';
    const DEG = Math.PI / 180;
    const ROWS = 361, COLUMNS = 720;
    const LOAD_LIMIT_MS = 20000;
    const CAB_RETRY_MS = 5000;
    const ORTHO_URL = 'https://wmts.nlsc.gov.tw/wmts/PHOTO2/default/EPSG:3857/{z}/{y}/{x}';
    const ORTHO_LABEL = '國土測繪中心 · 台灣航照';
    const NLSC_AREA = [[119.2,21.7,122.15,25.45],[118.12,24.29,118.52,24.60],[119.78,25.9,120.58,26.45]];
    const OFFLINE_LABEL = '內建場景 · 路線示意';
    const SCENE_LABEL = 'Google Maps · 3D 實景';
    const errorActions = {
        400: '請確認金鑰格式及 Map Tiles API 設定',
        401: '請確認瀏覽器金鑰有效',
        403: '請檢查 Map Tiles API、專案計費及網站來源限制',
        404: '請稍後重試，並確認目前位置的實景覆蓋',
        429: '請檢查 Map Tiles API 的配額或稍後再試',
    };

    function geoidGrid(buffer) {
        if (buffer.byteLength !== ROWS * COLUMNS * 2) throw Error('EGM96 高程校正資料不完整');
        const data = new DataView(buffer);
        // Signed little-endian centimeters, south to north, starting at 180° W.
        const value = (row, col) => data.getInt16(2 * (row * COLUMNS + col % COLUMNS), true) / 100;
        return (lat, lon) => {
            const y = (Math.max(-90, Math.min(90, lat)) + 90) * 2;
            const x = (((lon + 180) % 360 + 360) % 360) * 2;
            const row = Math.min(ROWS - 2, Math.floor(y)), col = Math.floor(x);
            const f = x - col, g = y - row;
            const low = (1 - f) * value(row, col) + f * value(row, col + 1);
            const high = (1 - f) * value(row + 1, col) + f * value(row + 1, col + 1);
            return (1 - g) * low + g * high;
        };
    }

    function geographicProjection(route) {
        const originLat = Number(route.lat ?? 25.03), originLon = Number(route.lon ?? 121.56);
        const lonScale = 111320 * Math.max(.05, Math.cos((route.projection_lat ?? originLat) * DEG));
        return (x, y) => [originLon + x / lonScale, originLat + y / 111320];
    }

    function cameraPose(route, point, view, geoid, datum, offset) {
        const heading = point.path_h ?? point.h;
        const [lon, lat] = geographicProjection(route)(
            point.x + Math.cos(heading) * view.side_m, point.y - Math.sin(heading) * view.side_m);
        const correction = datum === 'ellipsoid' || !geoid ? 0 : geoid(lat, lon);
        const height = (point.rail_z ?? point.z) + view.height_m + correction + offset;
        return {lon, lat, height, correction, orientation:{heading, pitch:-view.pitch_deg * DEG, roll:0}};
    }

    function taiwanImageryAt({lat, lon}) {
        return NLSC_AREA.some(([west,south,east,north]) => lon >= west && lon <= east && lat >= south && lat <= north);
    }

    function surfacePose(pose, point, aerial) {
        const ground = Number.isFinite(point.ground) ? point.ground + pose.correction : pose.height;
        return {...pose, height:aerial ? 650 : Math.max(pose.height, ground) + 220,
            orientation:{...pose.orientation, pitch:-Math.PI / 2}};
    }

    function errorInfo(error, key) {
        const body = typeof error?.response === 'string' ? error.response : '';
        let upstream;
        try {upstream = (body ? JSON.parse(body) : error?.response)?.error;} catch {}
        const message = [upstream?.message, error?.message, typeof error === 'string' ? error : '']
            .find(value => typeof value === 'string' && value.trim() && !['undefined', 'null'].includes(value.trim())) || '';
        const textStatus = /(?:\bHTTP(?:\/\d(?:\.\d)?)?|status(?:\s+code)?)\s*:?\s*([45]\d\d)\b/i.exec(message);
        const status = Number(error?.statusCode || error?.status || upstream?.code || textStatus?.[1]) || 0;
        const safeMessage = (key ? message.split(key).join('[金鑰已隱藏]') : message)
            .replace(/https?:\/\/[^\s"'<>]+/gi, '[網址已省略]')
            .replace(/\bAIza[A-Za-z0-9_-]{20,}\b/g, '[金鑰已隱藏]')
            .replace(/\s+/g, ' ').trim().slice(0, 170);
        const known = errorActions[status];
        const detail = known || safeMessage || '未收到可用的錯誤明細，請確認網路或重新連線';
        return {status, detail, text:status ? 'HTTP ' + status + ' · ' + detail : detail};
    }

    function withTimeout(work, message, lateResult) {
        return new Promise((resolve, reject) => {
            let timedOut = false;
            const timer = setTimeout(() => {timedOut = true;reject(Error(message));}, LOAD_LIMIT_MS);
            work.then(result => {
                clearTimeout(timer);
                if (!timedOut) resolve(result);
                else lateResult?.(result);
            }, error => {
                clearTimeout(timer);
                if (!timedOut) reject(error);
            });
        });
    }

    let libraryPromise, gridPromise, ownsLibrary = false;
    function loadGrid() {
        gridPromise ??= fetch(GRID_URL).then(response => {
            if (!response.ok) throw Error('無法載入本機 EGM96 高程校正資料');
            return response.arrayBuffer();
        }).then(geoidGrid).catch(error => {gridPromise = null;throw error;});
        return gridPromise;
    }

    function loadLibrary(loadScript) {
        if (window.Cesium && !ownsLibrary) return Promise.resolve(window.Cesium);
        if (!libraryPromise) {
            ownsLibrary = true;
            window.CESIUM_BASE_URL = CDN;
            const link = document.createElement('link');
            link.rel = 'stylesheet';
            link.href = CDN + 'Widgets/widgets.css';
            const styles = new Promise((resolve, reject) => {
                link.onload = resolve;
                link.onerror = () => reject(Error('Cesium 顯示樣式載入失敗'));
            });
            document.head.append(link);
            const sdk = window.Cesium ? Promise.resolve() : loadScript(CDN + 'Cesium.js');
            libraryPromise = withTimeout(Promise.all([styles, sdk]), 'Cesium 資源等候逾時').then(() => window.Cesium)
                .catch(error => {link.remove();libraryPromise = null;throw error;});
        }
        return libraryPromise;
    }

    function create({gpuPreference, host, credits, label, status, enable, disable, ortho, viewMode, datum, adjustment, correction, notify, loadScript}) {
        let active = null;
        let resultLabel = '';
        let resultStatus = '';
        let previousCorrection = null;
        let frameLabel = SCENE_LABEL;
        let surfaceView = false;
        let tunnelView = false;
        let routeWithTerrain, hasTerrain = false;

        function describe(nextLabel, nextStatus) {
            if (nextLabel !== resultLabel) {label.textContent = nextLabel;resultLabel = nextLabel;}
            if (nextStatus !== resultStatus) {status.textContent = nextStatus;resultStatus = nextStatus;}
        }

        function show(on, visible = false) {
            host.style.display = on ? 'block' : 'none';
            host.style.opacity = visible ? '1' : '0';
            credits.hidden = !visible;
        }

        function stop(message = 'Google 3D 尚未啟用。') {
            const previous = active;
            active = null;
            try {previous?.viewer?.destroy();} catch { /* Lost WebGL contexts can reject destroy(). */ }
            show(false);
            enable.disabled = false;
            ortho.disabled = false;
            surfaceView = false;
            tunnelView = false;
            previousCorrection = null;
            correction.textContent = '—';
            describe(OFFLINE_LABEL, message);
        }

        function fail(stage, error, key) {
            const detail = errorInfo(error, key);
            const originHint = detail.status === 403 ? '（目前來源 ' + location.origin + '）' : '';
            const message = stage + '失敗 · ' + detail.text + originHint;
            stop(message + '。已切回內建場景。');
            notify(message);
        }

        function makeViewer(C, aerial = false) {
            show(true);
            const viewer = new C.Viewer(host, {
                globe:aerial ? new C.Globe(C.Ellipsoid.WGS84) : false,
                skyBox:aerial ? undefined : false,
                contextOptions:{webgl:{...(!aerial?{alpha:true}:{}),powerPreference:gpuPreference?.()||'default'}},
                baseLayer:false, geocoder:false, baseLayerPicker:false, sceneModePicker:false,
                animation:false, timeline:false, homeButton:false, navigationHelpButton:false,
                fullscreenButton:false, infoBox:false, selectionIndicator:false, useDefaultRenderLoop:false,
                showRenderLoopErrors:false, creditContainer:credits, creditViewport:host,
            });
            // Photogrammetry has no sky. Show the daytime backdrop through the 3D canvas.
            if (!aerial) viewer.scene.backgroundColor = C.Color.TRANSPARENT;
            viewer.scene.screenSpaceCameraController.enableInputs = false;
            viewer.scene.rethrowRenderErrors = true;
            return viewer;
        }

        async function startOrtho(reason = '') {
            stop();
            const session = {aerial:true, reason, missingSince:null, visible:false};
            active = session;
            ortho.disabled = true;
            describe('內建場景 · 正在載入台灣航照', '正在載入國土測繪中心正射影像。');
            try {
                const C = await withTimeout(loadLibrary(loadScript), '圖資顯示元件等候逾時');
                if (active !== session) return;
                session.C = C;
                // Use Cesium's ellipsoid for the overhead raster. No Google data or credentials are passed here.
                const viewer = session.viewer = makeViewer(C, true);
                const provider = new C.UrlTemplateImageryProvider({
                    url:ORTHO_URL, maximumLevel:19, hasAlphaChannel:false,
                    tilingScheme:new C.WebMercatorTilingScheme(),
                    rectangle:C.Rectangle.fromDegrees(118.1,21.6,122.3,26.6),
                    credit:new C.Credit('內政部國土測繪中心 · 臺灣通用正射影像', true),
                });
                const requestImage = provider.requestImage.bind(provider);
                provider.requestImage = (...args) => requestImage(...args)?.then(image => {
                    if (image) session.visible = true;
                    return image;
                });
                provider.errorEvent.addEventListener(error => {session.error = errorInfo(error.error || error);});
                viewer.imageryLayers.addImageryProvider(provider);
                session.imagery = true;
            } catch (error) {
                if (active === session) fail('台灣航照', error);
            } finally {
                if (active === session) ortho.disabled = false;
            }
        }

        async function start(key) {
            key = key.trim();
            if (!key) return;
            const session = {key, missingSince:null, error:null, visible:false};
            stop();
            active = session;
            enable.disabled = true;
            describe('內建場景 · 正在連線 Google 3D', '正在準備 Cesium 與相機高程校正。');
            let stage = 'Cesium 初始化';
            try {
                const [C, geoid] = await withTimeout(Promise.all([loadLibrary(loadScript),loadGrid()]), 'Cesium 或高程校正資料等候逾時');
                if (active !== session) return;
                if (!C?.createGooglePhotorealistic3DTileset) throw Error('Cesium Google 3D 載入器無法使用');
                session.C = C;
                session.geoid = geoid;
                const viewer = session.viewer = makeViewer(C);
                stage = 'Google 3D 根圖磚';
                describe('內建場景 · 正在連線 Google 3D', '正在讀取 Google 3D 根圖磚。');
                const tiles = await withTimeout(C.createGooglePhotorealistic3DTileset(
                    {key, onlyUsingWithGoogleGeocoder:true},
                    {showCreditsOnScreen:true, maximumScreenSpaceError:12}
                ), '根圖磚等候逾時，請確認網路', tiles => tiles.destroy());
                if (active !== session) {tiles.destroy();return;}
                tiles.tileVisible.addEventListener(() => {session.visible = true;});
                tiles.tileFailed.addEventListener(error => {
                    const info = errorInfo(error, key);
                    if (!session.error || [401,403,429].includes(info.status) || !session.error.status) session.error = info;
                    session.errorAt = performance.now();
                });
                viewer.scene.primitives.add(tiles);
                session.tiles = tiles;
                describe('內建場景 · 等候 Google 3D 圖磚', '已取得根圖磚，正在等候目前視野的圖磚。');
            } catch (error) {
                if (active === session) fail(stage, error, key);
            } finally {
                if (active === session) enable.disabled = false;
            }
        }

        function frame(...args) {
            if(!active)return false;
            try {
                const context=active.viewer?.scene?.context;
                if(context?.isDestroyed?.() || context?._gl?.isContextLost?.())throw Error('WebGL 繪圖資源已中斷');
                return drawFrame(...args);
            } catch(error) {
                fail('實景相機',error,active?.key);
                return false;
            }
        }
        function drawFrame(route, point, view, inside, now, followGround = false) {
            const session = active;
            if (!session?.tiles && !session?.imagery) return false;
            const {viewer, C, aerial} = session;
            const tunnel = inside && !aerial;
            const independentCamera = !aerial && (inside || followGround);
            if (session.route !== route || session.mode !== viewMode.value || session.inside !== inside
                || session.independentCamera !== independentCamera) {
                session.route = route;
                session.mode = viewMode.value;
                session.inside = inside;
                session.independentCamera = independentCamera;
                session.missingSince = null;
                session.retry = false;
            }
            if (routeWithTerrain !== route) {
                routeWithTerrain = route;
                hasTerrain = !!route.terrain?.some(([, height]) => Number(height) !== 0);
            }
            const offset = Number(adjustment.value) || 0;
            const manualSurface = session.mode === 'surface';
            // The Google view samples the surface independently of the train camera.
            const backgroundPoint = independentCamera && Number.isFinite(point.ground) ? {...point, rail_z:point.ground} : point;
            const backgroundPose = cameraPose(route, backgroundPoint, view, session.geoid, datum.value, offset);
            const isTaiwan = taiwanImageryAt(backgroundPose);
            if (aerial && !isTaiwan) {
                stop('目前位置超出台灣航照範圍。已切回內建場景。');
                return false;
            }
            const auto = session.mode === 'auto';
            const missingTerrain = isTaiwan && !hasTerrain && Number(point.ground ?? 0) === 0;
            const since = session.missingSince === null ? 0 : now - session.missingSince;
            if (!aerial && !tunnel && auto && since >= CAB_RETRY_MS) session.retry = true;
            const overview = aerial || manualSurface || (!tunnel && auto && (session.retry || missingTerrain));
            const pose = overview ? surfacePose(backgroundPose, point, aerial) : backgroundPose;
            try {
                if (host.style.display !== 'block') show(true);
                const rounded = aerial ? null : Math.round(pose.correction * 10) / 10;
                if (rounded !== previousCorrection) {
                    correction.textContent = rounded === null ? '—' : (rounded >= 0 ? '+' : '') + rounded.toFixed(1) + ' m';
                    previousCorrection = rounded;
                }
                if(![pose.lon,pose.lat,pose.height,view.fov_deg].every(Number.isFinite))
                    throw Error('相機位置或視角超出可用範圍');
                viewer.camera.setView({
                    destination:C.Cartesian3.fromDegrees(pose.lon, pose.lat, pose.height),
                    orientation:pose.orientation,
                });
                if (viewer.camera.frustum) viewer.camera.frustum.fov = view.fov_deg * DEG;
                if (!aerial) session.visible = false;
                viewer.resize();
                viewer.render();
            } catch (error) {
                fail(aerial ? '台灣航照繪製' : 'Google 3D 繪製', error, session.key);
                return false;
            }
            const error = session.error;
            const rejected = !aerial && error && [401,403,429].includes(error.status);
            if (rejected || !session.visible && since >= LOAD_LIMIT_MS) {
                if (isTaiwan && !aerial && session.mode !== 'cab') {
                    const googleStatus = error ? 'Google 3D 未能載入圖磚（' + error.text + '）' : '目前位置未載入 Google 3D 圖磚';
                    void startOrtho(googleStatus + '，已切換國土測繪中心臺灣通用正射影像。');
                    return false;
                }
                const reason = error ? {statusCode:error.status, message:error.detail}
                    : Error('目前視野沒有可顯示的圖磚，請確認覆蓋範圍或調整實景相機高度');
                fail(aerial ? '台灣航照圖磚' : 'Google 3D 子圖磚', reason, session.key);
                return false;
            }
            if (session.visible) {
                session.missingSince = null;
                show(true, true);
                frameLabel = aerial ? '台灣航照' : overview ? 'Google 3D 地表俯視' : 'Google 3D 實景';
                surfaceView = overview;
                tunnelView = tunnel;
                const partial = !aerial && error && now - session.errorAt < 10000;
                const message = aerial ? (session.reason || '正在顯示國土測繪中心臺灣通用正射影像。')
                    : partial ? '實景已顯示，部分圖磚載入失敗 · ' + error.text
                    : tunnel ? (overview ? '隧道內顯示刷淡的灰階地表俯視。' : '隧道內沿列車方向顯示地表實景，背景刷淡為灰階。')
                        + '列車與模擬物件沿用軌道高程。'
                    : manualSurface ? '正在顯示 Google 3D 地表俯視。'
                    : missingTerrain ? '路線未提供地面高程，已提高視點以顯示 Google 3D。'
                    : session.retry ? '駕駛視點圖磚未就緒，已改用 Google 3D 地表俯視。' : 'Google 3D 實景已顯示。';
                describe(aerial ? ORTHO_LABEL : SCENE_LABEL + (overview ? '俯視' : '') + (tunnel ? ' · 隧道' : ''), message);
                return true;
            }
            session.missingSince ??= now;
            show(true);
            if (aerial) describe('內建場景 · 等候台灣航照',
                error ? '仍在等候台灣航照圖磚 · ' + error.text : '正在等候臺灣通用正射影像圖磚。');
            else describe('內建場景 · 等候 Google 3D 圖磚', error ? '仍在等候可顯示的圖磚 · ' + error.text
                : overview ? '正在從地表上方載入 Google 3D 圖磚。' : '正在等候目前視野的 Google 3D 圖磚。');
            return false;
        }

        function overviewPosition(route, point) {
            const {C, viewer, geoid} = active;
            const [lon, lat] = geographicProjection(route)(point.x, point.y);
            const correction = datum.value === 'ellipsoid' || !geoid ? 0 : geoid(lat, lon);
            const height = (Number.isFinite(point.ground) ? point.ground : point.z) + correction;
            return C.SceneTransforms?.worldToWindowCoordinates(viewer.scene, C.Cartesian3.fromDegrees(lon, lat, height));
        }

        function overlayProjection(route) {
            const session = active;
            if (!session?.visible || session.aerial) return null;
            const {C, viewer, geoid} = session;
            const fovy = viewer.camera.frustum?.fovy;
            if (!Number.isFinite(fovy)) return null;
            // Use the rail-aligned cab transform when the background follows ground.
            if (session.independentCamera) return {fovy, overhead:false};
            const viewMatrix = viewer.camera.viewMatrix;
            if (!viewMatrix || !C.Matrix4) return null;
            const toDegrees = geographicProjection(route);
            const ecef = new C.Cartesian3(), space = new C.Cartesian3();
            const applyGeoid = datum.value !== 'ellipsoid';
            function toCamera({x,y,z}) {
                const [lon,lat] = toDegrees(x,y);
                const height = z + (applyGeoid ? geoid(lat,lon) : 0);
                C.Cartesian3.fromDegrees(lon,lat,height,undefined,ecef);
                C.Matrix4.multiplyByPoint(viewMatrix,ecef,space);
                return {x:space.x,y:space.y,z:-space.z};
            }
            return {toCamera, fovy, overhead:surfaceView};
        }

        enable.onclick = () => {
            const key = prompt('輸入已啟用 Map Tiles API 的 Google 瀏覽器金鑰（只保留於本頁，可能產生 API 費用）');
            if (key != null) return start(key);
        };
        disable.onclick = () => stop();
        ortho.onclick = () => startOrtho();
        adjustment.onchange = () => {
            const value = Number(adjustment.value);
            adjustment.value = String(Number.isFinite(value) ? Math.min(500, Math.max(-500, value)) : 0);
        };
        return {frame, overlayProjection, overviewPosition, get frameLabel() {return frameLabel;},
            get surfaceView() {return surfaceView;}, get tunnelView() {return tunnelView;}};
    }

    window.RailGoogleScene = {create, geoidGrid, geographicProjection, cameraPose, errorInfo};
})();
