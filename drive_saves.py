"""Versioned JSON snapshots. No executable deserialization or browser-provided paths."""
import copy
import json
import sqlite3
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from engine import Game, Route, ReverseRoute, service_train, rebuild_station_grades

GAME_FIELDS = """mode train_id t s v notch index reverse emergency door_side doors release
skipped_dwell stop_arrival results overspeed emergencies _departure_pending _departure_station
_last_prediction_update terminal_station schedule_adjustments initial_passengers initial_mass_t
environment_schedule_warning mission run_id run_number prior_report_count prior_advanced_sum
prior_traffic_penalty prior_emergencies prior_overspeed prior_incident_score service_result_offset signal_overrides
signal_override_until autopilot auto_used auto_status sky_epoch""".split()
ENV_FIELDS = """passengers weather cursor revision visibility_config visibility_seed visibility_since next_random_at
weather_history last_exchange exchanges""".split()
SAFETY_FIELDS = """brake_level emergency reason status ack_target ack_deadline interventions
emergency_interventions last_reason beacon_memory last_beacon""".split()
EVENT_FIELDS = 'records revision drawn won last_finished score_delta random_count'.split()


def fields(obj, names):
    return {k:getattr(obj,k) for k in names if hasattr(obj,k)}


def snapshot(g):
    # The route geometry, profile, physics caches and pending futures never
    # enter a checkpoint. Copy mutable data before releasing the physics lock.
    e, c, safety = g.environment, g.incidents, g.safety
    return copy.deepcopy(dict(
        version=1, traffic=g.world.snapshot(), game=fields(g,GAME_FIELDS), approached=list(g._approached),
        route=fields(g.route,'direction start_time start_station_id loop_seam origin stations'.split()),
        traction=fields(g.traction, ['temperature','brake_temperature','electric_brake_fraction']),
        environment=fields(e,ENV_FIELDS), events=fields(c,EVENT_FIELDS),
        rng=[r.getstate() for r in (e.passenger_rng,e.weather_rng,c.rng)],
        safety=fields(safety,SAFETY_FIELDS), acknowledged=list(safety.acknowledged),
        last_main=safety.authority.last_main, crossed=list(safety.authority.crossed),
        stats={k:v for k,v in vars(g.driving_results).items() if k!='samples'},
        count=len(g.driving_results.samples), added=list(g.prediction_planner.added_stops.items()),
        planning=g.prediction_planner.busy))


def recover(source, data, samples):
    if data['version']!=1:
        raise ValueError('本版不支援這份進度')
    values=data['game']
    r=Route(source['route'],editing=True)
    if data['route']['direction']=='backward':
        r=ReverseRoute(r)
    for key in ('origin','stations','start_time','start_station_id','loop_seam'):
        setattr(r,key,data['route'][key])
    rebuild_station_grades(r,service_train(r,values['train_id']),values['mode'])
    g=Game(r,values['train_id'],values['mode'],prepared_tracks=True,restoring=True)
    for obj,part,names in ((g,'game',GAME_FIELDS),(g.traction,'traction',vars(g.traction)),
                           (g.environment,'environment',ENV_FIELDS),(g.incidents,'events',EVENT_FIELDS),
                           (g.driving_results,'stats',vars(g.driving_results)),(g.safety,'safety',SAFETY_FIELDS)):
        for key in names:
            if key in data[part]:setattr(obj,key,data[part][key])
    g.canonical_route=source['canonical']
    g.driving_results.samples=samples
    g._approached=set(data['approached'])
    for rng,state in zip((g.environment.passenger_rng,g.environment.weather_rng,g.incidents.rng),data['rng']):
        rng.setstate((state[0],tuple(state[1]),state[2]))
    g.safety.authority.last_main=data['last_main']
    g.safety.authority.crossed=set(data['crossed'])
    g.safety.acknowledged=set(data['acknowledged'])
    g.environment.apply(replan=False)
    g.incidents._remember_stations()
    g.world.restore(data.get('traffic'))
    if g.safety.enabled:g.safety.refresh(force=True)
    if data['planning']:
        g.prediction_planner.added_stops=dict(data['added'])
        g.prediction_planner.request()
    g.paused=True
    g.message='已還原駕駛進度，按 P 繼續行駛'
    return g


def pack(value):
    return zlib.compress(json.dumps(value,ensure_ascii=False,separators=(',',':'),
                                    allow_nan=False).encode('utf8'),1)


def unpack(value):
    try:
        return json.loads(zlib.decompress(value))
    except (zlib.error, ValueError) as exc:
        raise ValueError('存檔資料損毀，已保留目前班次') from exc


class DriveSaves:
    """One live slot per service, plus an ordered station history for PageUp."""
    def __init__(self,path):
        self.path=path
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='drive-save')
        self.error=''
        self.pending=None
        self.last_slot=None
        self.sample_count=0
        self.last_time=0.
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS services(slot TEXT PRIMARY KEY, source BLOB NOT NULL,
                updated REAL NOT NULL, info TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS snapshots(slot TEXT, point INTEGER, position REAL,
                elapsed REAL, name TEXT, data BLOB NOT NULL, PRIMARY KEY(slot,point));
            CREATE TABLE IF NOT EXISTS samples(slot TEXT, num INTEGER, data TEXT, PRIMARY KEY(slot,num));
            CREATE TABLE IF NOT EXISTS recent(id INTEGER PRIMARY KEY AUTOINCREMENT,
                slot TEXT NOT NULL, elapsed REAL, info TEXT NOT NULL, data BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value INTEGER);
            """)
            with db:
                if not db.execute('SELECT 1 FROM settings WHERE name="interval"').fetchone():
                    db.execute("INSERT INTO settings VALUES ('interval',60)")
                    db.execute("""INSERT INTO recent(slot,elapsed,info,data)
                        SELECT slot,elapsed,info,data FROM
                        (SELECT * FROM services JOIN snapshots USING(slot)
                        WHERE point=-1 ORDER BY updated DESC LIMIT 5) ORDER BY updated""")
                self.interval=db.execute("SELECT value FROM settings WHERE name='interval'").fetchone()[0]

    def set_interval(self,seconds):
        if type(seconds) is not int or not 1<=seconds<=3600:
            raise ValueError('自動存檔間隔請輸入 1～3600 的整數秒')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE settings SET value=? WHERE name='interval'",(seconds,))
        self.interval=seconds

    @staticmethod
    def slot(g):
        return getattr(g,'save_slot',g.journal.session_id)

    def _write(self,slot,source,mark,name,info,data,samples):
        try:
            blob=pack(data)
            update=(info['updated'],json.dumps(info,ensure_ascii=False))
            start=data['count']-len(samples)
            with closing(sqlite3.connect(self.path)) as db, db:
                if source is not None:
                    db.execute('INSERT OR IGNORE INTO services VALUES (?,?,?,?)',(slot,pack(source),*update))
                db.execute('UPDATE services SET updated=?,info=? WHERE slot=?',(*update,slot))
                db.executemany('INSERT OR REPLACE INTO samples VALUES(?,?,?)',
                    ((slot,start+i,json.dumps(row,ensure_ascii=False)) for i,row in enumerate(samples)))
                for point in ([-1,mark] if mark is not None else [-1]):
                    db.execute('INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?,?,?)',
                               (slot,point,info['s'],info['elapsed'],name,blob))
                # A pause, pagehide and manual save at one simulation instant share one entry.
                db.execute('DELETE FROM recent WHERE slot=? AND elapsed=?',(slot,info['elapsed']))
                db.execute('INSERT INTO recent(slot,elapsed,info,data) VALUES(?,?,?,?)',
                           (slot,info['elapsed'],update[1],blob))
                expired=db.execute('SELECT id,slot FROM recent ORDER BY id DESC LIMIT -1 OFFSET 5').fetchall()
                for number,old in expired:
                    db.execute('DELETE FROM recent WHERE id=?',(number,))
                    if not db.execute('SELECT 1 FROM recent WHERE slot=?',(old,)).fetchone():
                        for table in ('samples','snapshots','services'):
                            db.execute(f'DELETE FROM {table} WHERE slot=?',(old,))
            self.error=''
        except Exception as exc:
            self.error='無法寫入駕駛進度：'+str(exc)
            raise

    def save(self,g,*,station=False,force=False,wait=False):
        if g.done or (g.paused and g.t==0 and not force):return
        slot=self.slot(g)
        fresh=self.last_slot!=slot
        now=time.monotonic()
        if not (fresh or force or station or now-self.last_time>=self.interval):return
        if not force and not station and g.paused:return
        if fresh or self.error or len(g.driving_results.samples)<self.sample_count:self.sample_count=0
        # Authored route data is immutable during play. Compress it just once
        # on the writer, independently of train movement.
        source=dict(route=g.route.data,canonical=g.canonical_route) if fresh or self.error else None
        name=''
        mark=None
        if station:
            mark=g.index
            name=g.results[-1]['station']
        elif g.t==0 and not g.results[getattr(g,'service_result_offset',0):]:
            name=(g.route.origin or {}).get('name','起點')
            mark=0
        info=dict(auto_used=g.auto_used,autopilot=g.autopilot,kind="站點" if station else "手動／暫停" if force else "自動",slot=slot,updated=time.time(),route=g.route.name,train=g.train['name'],
                  mission=(g.mission or {}).get('name'),direction=g.route.direction,
                  s=g.s,elapsed=g.t,clock=g.route.start_time+g.t,speed=g.v*3.6,
                  next=(g.target() or {}).get('name','終點'),index=g.index)
        rows=g.driving_results.samples
        data=snapshot(g)
        self.pending=self.worker.submit(self._write,slot,source,mark,name,info,data,rows[self.sample_count:])
        self.sample_count=len(rows)
        self.last_slot,self.last_time=slot,now
        if wait:self.flush()

    def flush(self):
        if self.pending:
            try:self.pending.result()
            except Exception as exc:raise ValueError(self.error or '儲存進度失敗') from exc

    def list(self):
        self.flush()
        with closing(sqlite3.connect(self.path)) as db:
            return [dict(json.loads(row[0]),recent_id=row[1],auto_used=bool(json.loads(row[2]).get('auto_used'))) for row in db.execute(
                'SELECT recent.info,recent.id,services.info FROM recent JOIN services USING(slot) ORDER BY recent.id DESC LIMIT 5')]

    def previous(self,g):
        self.flush()
        with closing(sqlite3.connect(self.path)) as db:
            rows=db.execute('SELECT point,name,elapsed,position FROM snapshots WHERE slot=? AND point>=0 AND point<=? ORDER BY point DESC',
                            (self.slot(g),g.index))
            for point,name,t,s in rows:
                if point==g.index and (abs(t-g.t)<1e-6 or (g.doors and abs(s-g.s)<.01)):continue
                return dict(point=point,name=name,clock=g.route.start_time+t)
        return None

    def load(self,slot,point=-1,recent_id=None):
        self.flush()
        with closing(sqlite3.connect(self.path)) as db:
            if point>=0:
                row=db.execute('SELECT source,data FROM services JOIN snapshots USING(slot) WHERE slot=? AND point=?',(slot,point)).fetchone()
            else:
                if recent_id is not None and type(recent_id) is not int:
                    raise ValueError('無效的存檔編號')
                row=db.execute("""SELECT source,data,id FROM services JOIN recent USING(slot)
                    WHERE slot=? AND (? IS NULL OR id=?) ORDER BY id DESC LIMIT 1""",
                    (slot,recent_id,recent_id)).fetchone()
            if not row:raise ValueError('找不到這份駕駛進度')
            data=unpack(row[1])
            samples=[json.loads(r[0]) for r in db.execute('SELECT data FROM samples WHERE slot=? AND num<? ORDER BY num',(slot,data['count']))]
            if len(samples)!=data['count']:raise ValueError('詳細駕駛紀錄不完整，已保留目前班次')
            g=recover(unpack(row[0]),data,samples)
            # A rewind cannot revoke an earlier consent in this service.
            info=json.loads(db.execute('SELECT info FROM services WHERE slot=?',(slot,)).fetchone()[0])
            if info.get('auto_used'):g.mark_unscored()
            g.save_slot=slot
            if point<0 and db.execute('SELECT 1 FROM recent WHERE slot=? AND id>?',(slot,row[2])).fetchone():
                g.branch_from=(slot,row[2])
                g.save_slot=g.journal.session_id
            return g

    def activate(self,g,point):
        slot=self.slot(g)
        self.flush()
        if hasattr(g,'branch_from'):
            # Branch on older saves. Future station marks and telemetry belong
            # only to the old timeline, which remains readable until eviction.
            old,number=g.branch_from
            with closing(sqlite3.connect(self.path)) as db,db:
                saved=db.execute('SELECT info,data FROM recent WHERE slot=? AND id=?',(old,number)).fetchone()
                if not saved:raise ValueError('這份進度已過期，請重新開啟清單')
                info=dict(json.loads(saved[0]),slot=slot,auto_used=g.auto_used)
                text=json.dumps(info,ensure_ascii=False)
                db.execute('INSERT INTO services SELECT ?,source,?,? FROM services WHERE slot=?',(slot,info['updated'],text,old))
                db.execute('UPDATE recent SET slot=?,info=? WHERE id=?',(slot,text,number))
                db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?,?)',(slot,-1,g.s,g.t,'',saved[1]))
                db.execute('INSERT INTO snapshots SELECT ?,point,position,elapsed,name,data FROM snapshots WHERE slot=? AND point BETWEEN 0 AND ? AND elapsed<=?',(slot,old,g.index,g.t))
                db.execute('INSERT INTO samples SELECT ?,num,data FROM samples WHERE slot=? AND num<?',(slot,old,len(g.driving_results.samples)))
            del g.branch_from
        if point>=0:
            # Drop the superseded future only after successful reconstruction.
            with closing(sqlite3.connect(self.path)) as db,db:
                db.execute('DELETE FROM recent WHERE slot=? AND elapsed>?',(slot,g.t))
                db.execute('DELETE FROM snapshots WHERE slot=? AND point>?',(slot,point))
                db.execute('DELETE FROM samples WHERE slot=? AND num>=?',(slot,len(g.driving_results.samples)))
                db.execute('DELETE FROM snapshots WHERE slot=? AND point=-1',(slot,))
                db.execute('INSERT INTO snapshots SELECT slot,-1,position,elapsed,name,data FROM snapshots WHERE slot=? AND point=?',(slot,point))
        self.last_slot=slot
        self.sample_count=len(g.driving_results.samples)
        self.last_time=time.monotonic()
        if point>=0:self.save(g,force=True,wait=True)

    def close(self):
        self.worker.shutdown(wait=True)
