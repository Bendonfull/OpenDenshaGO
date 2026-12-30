"""Local-only stdlib server. Run: python app.py [--port 8765] [--no-browser]."""
import argparse, csv, io, json, mimetypes, threading, time, webbrowser, tempfile, secrets, os, sqlite3
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
from environment_packs import Packs
from engine import Route, Game, TRAINS, from_coordinates, automatic_schedule, create_game, split_route, continue_service, service_route
from terrain_tools import export_route, convert_csv
from terrain_processing import sample_geotiff, smooth_terrain, raster_support
import gsi_jobs
import sound_packs
import train_catalog
from route_simplify import simplify_route
from route_trains import legacy_recommendation, skyliner_terminal_extension
from route_objects import migrate, inspect_route, ASPECTS
from dynamic_signals import set_signal
from safety import SafetyController
from safety_profiles import settings as safety_settings, recommended
from wayside_generator import generate_objects
from timetable_jobs import TimetableJobs
from drive_history import DriveHistory, FILTERS
from missions import PRESETS, normalize as normalize_mission, configure as configure_mission

ROOT=Path(__file__).resolve().parent
PACKS=Packs(ROOT/'environment_packs')
DEMO_PATH=ROOT/'routes'/'example'/'demo.json'
LOCK=threading.RLock()
GAME=None
HISTORY=None
SAVES=None
SAVE_ERROR=""
TIMETABLE=TimetableJobs()
DTM_JOBS={}
DTM_LOCK=threading.Lock()
MAX_TIFF=2*1024**3
LAST_CLIENT=time.monotonic()

def library_routes():
    # Choose from a server-side allowlist only. Never resolve a client path.
    folder=ROOT/'routes'
    return {p.name:p for p in sorted(folder.glob('*.json')) if p.is_file() and not p.is_symlink()}


import special_services

def route_menu():
    choices=[]
    warnings=list(train_catalog.WARNINGS)
    for name,path in library_routes().items():
        try:
            route=json.loads(path.read_text(encoding='utf-8-sig'))
            start=route.get('start_station') or {}
            end=route['stations'][-1]
            choices.append(dict(file=name,night=special_services.profile(route),title=route.get('name',path.stem),
                                train=route.get('recommended_train','metro'),start=start.get('name','起點'),
                                end=end['name'],stations=len(route['stations'])+bool(start),
                                km=round((float(end['center'])-float(start.get('center',0)))/1000,1)))
        except (OSError,ValueError,AttributeError,KeyError,IndexError,TypeError):
            warnings.append(name+' 無法讀取')
    return dict(routes=choices,warnings=warnings)


def payload(game=None, progress=None):
    game = GAME if game is None else game
    if progress:progress(99, '建立駕駛場景與班次資料')
    game.route.data=migrate(game.route.data)
    return dict(route=game.canonical_route or game.route.data, profile=game.route.profile(),
                trains=TRAINS, state=game.state())


def prepare_route_train(route, filename=None):
    if not isinstance(route, dict):
        raise ValueError('路線設定必須為物件')
    recommendation = legacy_recommendation(route, filename)
    selected = recommendation or route.get('recommended_train')
    train = selected if isinstance(selected, str) and selected in TRAINS else 'metro'
    extension = None
    if recommendation:
        route = {**route, 'recommended_train':recommendation}
        if recommendation == 'keisei_ae':
            extension = skyliner_terminal_extension(route, TRAINS[train]['length'])
            if extension:
                route['segments'] = [*route['segments'], extension]
    return route, train, recommendation, extension


def schedule_request(data, progress=None):
    source, train, _, _ = prepare_route_train(data['route'])
    route = migrate(source)
    direction = data.get('direction','forward')
    view = service_route(route,direction) if direction == 'backward' else None
    return automatic_schedule(route, data.get('train', train), data.get('difficulty','normal'),
                              data.get('mode','simple'), data.get('recompute',False), direction,
                              _route=view, progress=progress)


def load_request(data, progress=None):
    route_data, train, _, _ = prepare_route_train(data['route'])
    train = data.get('train', train)
    record = data.get('record_detail', False)
    if not isinstance(record, bool):raise ValueError('詳細採樣設定必須為布林值')
    auto=data.get('autopilot',False)
    if type(auto) is not bool:raise ValueError('自動駕駛設定無效')
    if auto and data.get('agreed') is not True:raise ValueError('請先同意本班不計分')
    game=create_game(route_data,train,data.get('mode','simple'),data.get('direction','forward'),
                       data.get('start_station'),progress=progress,mission_id=data.get('mission_id'),record_detail=record,player_trip=data.get('player_trip'))
    if auto:game.set_autopilot(True,True)
    return game


def remember(game, *, force=False, station=False, wait=False):
    if SAVES is not None and game is GAME:
        SAVES.save(game,force=force,station=station,wait=wait)


def save_before_switch():
    if GAME is not None and GAME.t>0 and not GAME.done:remember(GAME,force=True)


def archive_finished():
    if HISTORY is None or not GAME.done or GAME.history_seq == GAME.journal.seq:
        return
    now = time.monotonic()
    if GAME.history_retry_at > now:
        return
    try:
        HISTORY.save(GAME)
        GAME.history_seq, GAME.history_error = GAME.journal.seq, ''
    except (sqlite3.Error, OSError) as exc:
        GAME.history_error = '無法儲存駕駛紀錄：' + str(exc)
        GAME.history_retry_at = now + 2


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,body,status=200,kind='application/json; charset=utf-8'):
        if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            self.close_connection=True
    def do_GET(self):
        global LAST_CLIENT
        path=urlparse(self.path).path
        # Disk reads and ZIP streaming must not acquire the simulation lock.
        if path=='/api/route-menu':
            self.send(route_menu());return
        if path=='/api/route-file':
            key=parse_qs(urlparse(self.path).query).get('file',[''])[0]
            file=library_routes().get(key)
            if not file:self.send({'error':'找不到路線'},404);return
            try:self.send(file.read_text(encoding='utf-8-sig').encode('utf8'))
            except OSError as exc:self.send({'error':str(exc)},400)
            return
        if path == '/api/soundpacks':
            self.send(sound_packs.catalog())
            return
        if path.startswith('/api/soundpacks/'):
            try:
                bank, clip = path[len('/api/soundpacks/'):].split('/', 1)
                sample = sound_packs.resolve_clip(bank, clip)
                mime = {'.wav':'audio/wav', '.ogg':'audio/ogg', '.mp3':'audio/mpeg'}
                self.send(sample.read_bytes(), kind=mime[sample.suffix.lower()])
            except (OSError, ValueError, RuntimeError):
                self.send({'error':'無法讀取音檔'}, 404)
            return
        if path.startswith('/api/packs/'):
            try:
                token=path.rsplit('/',1)[-1]
                if path.startswith('/api/packs/tile/'):
                    raw=PACKS.tile(path[len('/api/packs/tile/'):])
                    if raw is None:self.send(b'',204,'application/octet-stream')
                    else:self.send(raw,kind='application/octet-stream')
                elif path.startswith('/api/packs/status/'):
                    self.send(PACKS.status(token))
                elif path.startswith('/api/packs/export/'):
                    info=PACKS.export_info(token)
                    safe=''.join(c for c in info['route'] if c.isalnum() or c in ' _-') or 'route'
                    name=quote(safe+'_環境包.zip')
                    self.send_response(200)
                    self.send_header('Content-Type','application/zip')
                    self.send_header('Content-Disposition',f"attachment; filename=environment.zip; filename*=UTF-8''{name}")
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Connection','close')
                    self.end_headers()
                    self.close_connection=True
                    try:PACKS.export(info,self.wfile)
                    except (ValueError,OSError,sqlite3.Error):return
                else:self.send({'error':'找不到環境作業'},404)
            except (ValueError,OSError,sqlite3.Error) as exc:self.send({'error':str(exc)},400)
            return
        if path.startswith('/api/gsi-status/'):
            try:self.send(gsi_jobs.status(path.rsplit('/',1)[-1]))
            except ValueError as exc:self.send({'error':str(exc)},400)
            return
        if path.startswith('/api/timetable-status/'):
            try:self.send(TIMETABLE.status(path.rsplit('/',1)[-1]))
            except ValueError as exc:self.send({'error':str(exc)},400)
            return
        if path=='/api/mission-presets':
            self.send(PRESETS);return
        if path == '/api/history' or path.startswith('/api/history/'):
            try:
                if HISTORY is None:raise ValueError('駕駛紀錄無法使用')
                query=parse_qs(urlparse(self.path).query)
                filters={key:query.get(key,[''])[0] for key in FILTERS}
                if path=='/api/history':
                    page=int(query.get('page',['0'])[0])
                    if not 0<=page<=1000000:raise ValueError('歷史紀錄頁碼無效')
                    self.send(HISTORY.select(filters,page=page))
                elif path=='/api/history/export':
                    self.send(HISTORY.summary_csv(filters),kind='text/csv; charset=utf-8')
                elif path.endswith('/samples'):
                    self.send(HISTORY.detail_csv(path.split('/')[3]),kind='text/csv; charset=utf-8')
                else:
                    self.send(HISTORY.get(path.rsplit('/',1)[-1]))
            except (ValueError,sqlite3.Error,OSError) as exc:self.send({'error':str(exc)},400)
            return
        with LOCK:
            if path=='/api/dtm-support': self.send(raster_support()); return
            if path=='/api/events':
                query=parse_qs(urlparse(self.path).query)
                try: self.send(GAME.journal.read(query.get('session_id',[''])[0],int(query.get('after',['0'])[0])))
                except ValueError as exc: self.send({'error':str(exc)},400)
                return
            if path=='/api/state':
                LAST_CLIENT=time.monotonic()
                self.send(dict(GAME.state(False),save_interval=SAVES.interval if SAVES else None,save_error=SAVES.error if SAVES else SAVE_ERROR))
                return
            if path=='/api/progress':
                try:
                    if SAVES is None:raise ValueError(SAVE_ERROR or '駕駛存檔未啟用')
                    self.send(dict(slots=SAVES.list()))
                except (ValueError,sqlite3.Error,OSError) as exc:self.send({'error':str(exc)},400)
                return
            if path=='/api/init': self.send(payload()); return
            if path=='/api/results':
                out=io.StringIO(); writer=csv.DictWriter(out,fieldnames=['station','error_cm','time_delta','arrival','scheduled_arrival','operational_arrival','predicted_arrival','actual_arrival','service_start_time','ontime','missed','passed','score','door_side'])
                writer.writeheader(); writer.writerows(GAME.results)
                self.send(('\ufeff'+out.getvalue()).encode(),kind='text/csv; charset=utf-8'); return
        if path=='/': path='/index.html'
        file=(ROOT/'static'/path.lstrip('/')).resolve()
        if not file.is_relative_to(ROOT/'static') or not file.is_file(): self.send({'error':'找不到檔案'},404); return
        self.send(file.read_bytes(),kind=mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
    def do_POST(self):
        global GAME,LAST_CLIENT
        # Reject cross-origin browser requests; bind exclusively to loopback.
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):
            self.send({'error':'來源不允許'},403); return
        try:
            if self.path.startswith('/api/packs/import/'):
                self.connection.settimeout(120)
                self.send(PACKS.receive(self.path.rsplit('/',1)[-1],self.rfile,int(self.headers.get('Content-Length',0))))
                return
            if self.path.startswith('/api/dtm-upload/'):
                self.receive_dtm();return
            if self.path.startswith('/api/gsi-upload/'):
                self.receive_gsi();return
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=33554432: raise ValueError('請求大小錯誤，限制 32 MiB')
            data=json.loads(self.rfile.read(size))
            if self.path=='/api/train-add':
                if self.headers.get_content_type()!='application/json' or size>1048576:
                    raise ValueError('車型請使用 1 MiB 以內的 JSON')
                with LOCK:
                    item=train_catalog.install(TRAINS,data['id'],data['train'])
                self.send(dict(train=item));return
            if self.path=='/api/traffic-plan':
                self.send(load_request(data).world.timetable());return
            if self.path=='/api/packs/plan':
                self.send(PACKS.plan(data['route']));return
            if self.path=='/api/packs/start':
                self.send(PACKS.start(data['token'],data.get('layer','both')));return
            if self.path=='/api/packs/pause':
                self.send(PACKS.pause(data['token']));return
            if self.path in ('/api/gsi-preview','/api/gsi-start'):
                self.send(gsi_jobs.create(data,upload=self.path=='/api/gsi-start'));return
            if self.path=='/api/gsi-cancel':
                self.send(gsi_jobs.cancel(data['token']));return
            if self.path=='/api/dtm-start':
                support=raster_support()
                if not support['available']:raise ValueError(support['message'])
                Route(data['route'],editing=True)
                with DTM_LOCK:
                    for key in list(DTM_JOBS):
                        if time.monotonic()-DTM_JOBS[key][0]>600:del DTM_JOBS[key]
                    if len(DTM_JOBS)>=4:raise ValueError('已有待處理的 DTM 匯入，請稍後重試')
                    token=secrets.token_urlsafe(24);DTM_JOBS[token]=(time.monotonic(),data)
                self.send(dict(token=token));return
            if self.path=='/api/smooth-terrain':
                self.send(smooth_terrain(data['route'],data.get('width',100),data.get('strength',1)));return
            if self.path=='/api/simplify-route':
                self.send(simplify_route(data['route'],data.get('tolerance',5)));return
            if self.path=='/api/generate-objects':
                self.send(generate_objects(data['route'],data.get('train','metro'),data.get('options')));return
            if self.path=='/api/schedule':
                self.send(schedule_request(data));return
            if self.path=='/api/timetable-cancel':
                self.send(TIMETABLE.cancel(data['token']));return
            if self.path=='/api/mission-check':
                canonical=migrate(data['route'])
                mission=normalize_mission(data['mission'],TRAINS)
                canonical['missions']=[mission]
                configure_mission(canonical,mission['id'],TRAINS)
                self.send(mission);return
            if self.path=='/api/timetable-start':
                action=data.get('action','schedule')
                if action not in ('schedule','load','continue'):raise ValueError('不支援的排時作業')
                with LOCK:
                    parent=GAME
                    if action!='schedule' and data.get('session_id')!=parent.journal.session_id:
                        raise ValueError('班次已變更，請重新操作')
                    if action!='schedule':archive_finished()
                    def work(progress):
                        if action=='schedule':return schedule_request(data,progress)
                        game=load_request(data,progress) if action=='load' else continue_service(parent,data.get('continuation','turnback'),progress=progress)
                        return game,payload(game,progress)
                    result=TIMETABLE.submit(action,parent,work)
                    if action!='schedule':
                        save_before_switch()
                        parent.paused=True
                self.send(result);return
            if self.path=='/api/timetable-take':
                with LOCK:
                    action,result=TIMETABLE.take(data['token'],GAME)
                    if action!='schedule':
                        archive_finished()
                        GAME,result=result
                        LAST_CLIENT=time.monotonic()
                self.send(result);return
            with LOCK:
                LAST_CLIENT=time.monotonic()
                if self.path=='/api/save-interval':
                    if SAVES is None:raise ValueError(SAVE_ERROR or '駕駛存檔未啟用')
                    SAVES.set_interval(data.get('seconds'))
                    self.send(dict(seconds=SAVES.interval));return
                if self.path in ('/api/save','/api/previous','/api/restore','/api/suspend'):
                    if data.get('session_id')!=GAME.journal.session_id:
                        raise ValueError('班次已變更，請重新操作')
                    if self.path=='/api/suspend':
                        GAME.paused=True
                        save_before_switch()
                        self.send(dict(ok=True));return
                    if SAVES is None:raise ValueError(SAVE_ERROR or '駕駛存檔未啟用')
                    if self.path=='/api/save':
                        if GAME.done:raise ValueError('已結束的班次請查看駕駛紀錄')
                        GAME.paused=True
                        remember(GAME,force=True,wait=True)
                        self.send(GAME.state());return
                    if self.path=='/api/previous':
                        mark=SAVES.previous(GAME)
                        running=not GAME.paused and not GAME.done
                        if mark:GAME.paused=True
                        self.send(dict(mark=mark,running=running));return
                    point=data.get('point',-1)
                    slot=data.get('slot')
                    if point!=-1:
                        if not isinstance(point,int) or point<0 or point!=(SAVES.previous(GAME) or {}).get('point'):
                            raise ValueError('站點已變更，請重新確認')
                        slot=SAVES.slot(GAME)
                    elif not isinstance(slot,str):raise ValueError('請選擇進度')
                    GAME.paused=True
                    restored=SAVES.load(slot,point,data.get('recent_id'))
                    if slot!=SAVES.slot(GAME):save_before_switch()
                    result=payload(restored)
                    SAVES.activate(restored,point)
                    GAME=restored
                    LAST_CLIENT=time.monotonic()
                    self.send(result);return
                if self.path=='/api/interlocking':
                    if data.get('session_id')!=GAME.journal.session_id:raise ValueError('班次已變更')
                    panel=GAME.world.control
                    if data.get('action')=='panel':
                        self.send(panel.panel(data.get('train','')));return
                    if data.get('action')=='hold_train':
                        import dispatch_orders
                        dispatch_orders.issue(GAME.world,data)
                    else:panel.change(data)
                    remember(GAME,force=True)
                    self.send(GAME.state());return
                if self.path=='/api/autopilot':
                    if data.get('session_id')!=GAME.journal.session_id:raise ValueError('班次已變更，請重新確認')
                    GAME.set_autopilot(data.get('enabled'),data.get('agreed'))
                    LAST_CLIENT=time.monotonic()
                    remember(GAME,force=True)
                    self.send(GAME.state());return
                if self.path=='/api/command':
                    if data.get('session_id',GAME.journal.session_id)!=GAME.journal.session_id:
                        raise ValueError('班次已變更')
                    archive_finished()
                    index=GAME.index
                    GAME.command(data['command'])
                    if GAME.index>index:remember(GAME,station=True)
                    elif data['command']=='pause' or GAME.paused and GAME.t>0:
                        remember(GAME,force=True)
                    archive_finished()
                    # Like polling, cab controls can reuse the local station table.
                    # Full replies remain the default for existing clients.
                    self.send(GAME.state(include_stations=data.get('include_stations') is not False))
                elif self.path=='/api/record-detail':
                    if data.get('session_id')!=GAME.journal.session_id or GAME.t or GAME.done:
                        raise ValueError('請在新班次發車前設定詳細採樣')
                    enabled=data.get('enabled')
                    if not isinstance(enabled,bool):raise ValueError('詳細採樣設定必須為布林值')
                    if enabled!=GAME.driving_results.detail:
                        GAME.driving_results.detail=enabled
                        GAME.driving_results.samples.clear()
                        GAME.driving_results.sample(GAME,'service.ready')
                    self.send(GAME.state())
                elif self.path=='/api/environment':
                    if data.get('session_id')!=GAME.journal.session_id:raise ValueError('班次已變更，請重新操作')
                    if GAME.done:raise ValueError('本班次已結束，請先重新開始')
                    if GAME.mission and data.get('action') in ('weather','passengers'):
                        raise ValueError('營運任務使用任務指定的天氣與載客設定')
                    if data.get('action')=='weather':GAME.environment.set_weather(data.get('weather'))
                    elif data.get('action')=='passengers':GAME.environment.set_passengers(data.get('passengers'))
                    elif data.get('action')=='visibility':GAME.environment.set_visibility(data.get('visibility'))
                    else:raise ValueError('天氣／載客操作無效')
                    self.send(GAME.state())
                elif self.path=='/api/safety-preview':
                    preview=create_game(data['route'],data.get('train','metro'),data.get('mode','simple'),data.get('direction','forward'),data.get('start_station'))
                    from engine import number
                    preview.s=number(data.get('position',preview.s),preview.train['length'],preview.route.length)
                    preview.v=number(data.get('speed',0),0,400)/3.6
                    preview.safety=SafetyController(preview)
                    preview.safety.step()
                    self.send(dict(safety=preview.safety.state(),config=preview.safety.config,train=preview.train['name'],direction=preview.route.direction))
                elif self.path=='/api/check-route':
                    self.send(inspect_route(data['route'],data.get('train')) )
                elif self.path=='/api/signal':
                    if data.get('session_id')!=GAME.journal.session_id: raise ValueError('班次已變更，請重新操作')
                    set_signal(GAME,data.get('id'),data.get('aspect'),data.get('seconds',30),data.get('reset',False))
                    self.send(GAME.state())
                elif self.path=='/api/load':
                    archive_finished()
                    new=load_request(data)
                    result=payload(new)
                    save_before_switch()
                    GAME=new;LAST_CLIENT=time.monotonic();self.send(result)
                elif self.path=='/api/continue':
                    archive_finished()
                    new=continue_service(GAME,data.get('action','turnback'))
                    result=payload(new)
                    save_before_switch()
                    GAME=new;LAST_CLIENT=time.monotonic();self.send(result)
                elif self.path=='/api/split':
                    self.send(split_route(data['route'],data['position']))
                elif self.path=='/api/export-terrain':
                    self.send(export_route(data['route'],data.get('format','geojson'),data.get('spacing',25)))
                elif self.path=='/api/convert-terrain':
                    length=sum(float(s['length']) for s in data['route']['segments'])
                    self.send(convert_csv(data['text'],data.get('z_column',''),route_length=length))
                elif self.path=='/api/mode':
                    if data.get('mode') not in ('simple','classic'):raise ValueError('不支援的遊戲模式')
                    if GAME.mode != data['mode']:
                        if GAME.mission:raise ValueError('營運任務使用指定的駕駛模式')
                        GAME.mode=data['mode']
                        GAME.refresh_station_grades()
                    self.send(GAME.state())
                elif self.path=='/api/preview':
                    if not data['route'].get('segments'):
                        self.send(dict(warnings=[]) if data.get('warnings_only') is True else dict(profile=[],length=0))
                        return
                    source = data['route']
                    if data.get('warnings_only') is True:
                        self.send(dict(warnings=Route(source, editing=True).warnings))
                        return
                    source, train_id, recommendation, extension = prepare_route_train(source, data.get('source_name'))
                    route=Route(source,editing=True)
                    train=TRAINS[data.get('train', train_id)]
                    limits=[route.speed_limit(seg['s']+.001,train) for seg in route.segments]
                    self.send(dict(profile=route.profile(),length=route.length,limits=limits,warnings=route.warnings,
                                   recommended_train=recommendation,terminal_extension=extension))
                elif self.path=='/api/coordinates':
                    route=migrate(from_coordinates(data['coordinates'],data.get('radius',300),data.get('name','地圖自訂路線')))
                    self.send(dict(route=route,profile=Route(route).profile()))
                elif self.path=='/api/demo':
                    archive_finished()
                    save_before_switch()
                    GAME=create_game(json.loads(DEMO_PATH.read_text(encoding='utf-8')),data.get('train','metro'),data.get('mode','simple'),data.get('direction','forward')); self.send(payload())
                else: self.send({'error':'不支援的操作'},404)
        except (ValueError,TypeError,KeyError,IndexError,OverflowError,sqlite3.Error,OSError) as exc: self.send({'error':str(exc)},400)


    def receive_gsi(self):
        token=self.path.rsplit('/',1)[-1]
        gsi_jobs.claim_upload(token)
        path=None
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 4<=size<=MAX_TIFF:
                raise ValueError('單一 GSI ZIP 需介於 4 bytes 與 2 GiB；大量資料請使用本機資料夾路徑')
            with tempfile.NamedTemporaryFile(suffix='.zip',delete=False) as file:
                path=file.name;remaining=size;first=True
                self.connection.settimeout(120)
                while remaining:
                    if gsi_jobs.status(token)['state']=='cancelling':
                        raise ValueError('已取消 GSI 匯入，原路線未變更')
                    block=self.rfile.read(min(1024*1024,remaining))
                    if not block:raise ValueError('ZIP 傳輸中斷，原路線未變更')
                    if first and block[:4] not in (b'PK\x03\x04',b'PK\x05\x06'):
                        raise ValueError('檔案不是 ZIP，請選擇日本國土地理院 DEM ZIP')
                    first=False;file.write(block);remaining-=len(block)
            gsi_jobs.upload_finished(token,path)
            path=None # The worker owns and removes the temporary ZIP.
            self.send(dict(token=token))
        except (OSError,ValueError,TypeError) as exc:
            gsi_jobs.fail(token,exc)
            raise ValueError('GSI ZIP 傳輸／讀取失敗：'+str(exc)) from exc
        finally:
            if path:
                try:os.unlink(path)
                except OSError:pass


    def receive_dtm(self):
        token=self.path.rsplit('/',1)[-1]
        with DTM_LOCK:job=DTM_JOBS.pop(token,None)
        if not job or time.monotonic()-job[0]>600:raise ValueError('DTM 匯入已逾時，請重新選取檔案')
        size=int(self.headers.get('Content-Length',0))
        if not 8<=size<=MAX_TIFF:raise ValueError('單一 GeoTIFF 需介於 8 bytes 與 2 GiB；更大資料請先裁切至路線範圍')
        data=job[1];path=None
        try:
            with tempfile.NamedTemporaryFile(suffix='.tif',delete=False) as f:
                path=f.name;remaining=size;first=True
                self.connection.settimeout(120)
                while remaining:
                    block=self.rfile.read(min(1024*1024,remaining))
                    if not block:raise ValueError('檔案傳輸中斷，未套用地形')
                    if first and block[:4] not in (b'II*\x00',b'MM\x00*',b'II+\x00',b'MM\x00+'):
                        raise ValueError('檔案不是 TIFF／BigTIFF；請選擇實際的高程 GeoTIFF')
                    first=False;f.write(block);remaining-=len(block)
            result=sample_geotiff(path,data['route'],data.get('spacing',25),data.get('band',1),data.get('method','bilinear'),data.get('unit','m'),data.get('crs_override',''))
            result['route']['terrain_source']['filename']=str(data.get('filename','DTM.tif'))[:200]
            self.send(result)
        except OSError as exc:raise ValueError('DTM 檔案讀取／暫存失敗：'+str(exc)) from exc
        finally:
            if path:
                try:os.unlink(path)
                except OSError:pass


def advance_physics(game, elapsed, client_idle, accumulator):
    """Caller holds LOCK. Only client inactivity requests a pause.

    Limit catch-up after a late frame, keeping the fixed 10 ms integration.
    """
    if client_idle>3 and not game.paused:
        game.paused=True
        remember(game,force=True)
    accumulator+=min(elapsed,.1)
    while accumulator>=.01:
        index=game.index
        game.tick(.01)
        if game.index>index and (game.results[-1].get('passed') or game.doors):
            remember(game,station=True)
        accumulator-=.01
    return accumulator


def run():
    global GAME,HISTORY,SAVES,SAVE_ERROR
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8765); parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--history-db',type=Path,default=ROOT/'driving_history.sqlite3')
    parser.add_argument('--save-db',type=Path)
    args=parser.parse_args()
    from drive_saves import DriveSaves
    try:SAVES=DriveSaves(args.save_db or args.history_db.with_name('driving_saves.sqlite3'))
    except (sqlite3.Error,OSError) as exc:SAVE_ERROR='無法開啟駕駛進度：'+str(exc)
    history_error=''
    try:
        HISTORY=DriveHistory(args.history_db)
    except (OSError,sqlite3.Error) as exc:
        history_error='無法開啟駕駛紀錄：'+str(exc)
        print(history_error)
    GAME=create_game(json.loads(DEMO_PATH.read_text(encoding='utf-8')))
    GAME.history_error=history_error
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    running=threading.Event(); running.set()
    def physics():
        previous=time.monotonic(); accumulator=0
        while running.wait(0.01):
            now=time.monotonic(); elapsed=now-previous; previous=now
            with LOCK:
                accumulator=advance_physics(GAME,elapsed,now-LAST_CLIENT,accumulator)
                if not GAME.paused:remember(GAME)
                archive_finished()
            time.sleep(.005)
    thread=threading.Thread(target=physics,daemon=True); thread.start()
    url=f'http://127.0.0.1:{args.port}'
    print(f'OpenDenshaGO — {url}\nCtrl+C to quit. Python simulation; browser cockpit.')
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        PACKS.stop.set()
        running.clear()
        thread.join()
        server.server_close()
        with LOCK:
            save_before_switch()
            if SAVES:SAVES.close()

if __name__=='__main__': run()
