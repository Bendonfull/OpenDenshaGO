"""Coalesced prediction work outside the simulation/server lock.

Only immutable geometry is shared. Workers receive private station, incident
and cache snapshots and never read or write the running game. Protection and
physical train dynamics always update synchronously in the simulation.
"""
import copy
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

LONG_ROUTE_METERS = 20000
DEFER_SECONDS = 1.0


def use_lightweight(route, profile, train):
    return (route.length > 30000 or len(route.stations) > 100
            or len(route.segments) > 1000 or len(route.ground_s) > 6000
            or sum(len(s.get('height_points',())) for s in route.segments)>6000
            or bool(profile and profile.intervals and len(profile.positions(train['length']))>6000))


_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='rail-prediction')


def snapshot_route(g):
    route=copy.copy(g.route)
    route.stations=copy.deepcopy(g.route.stations)
    route.origin=copy.deepcopy(g._departure_station or g.route.origin)
    route._speed_cache=dict(getattr(g.route,'_speed_cache',{}))
    route._safety_geometry_cache=dict(getattr(g.route,'_safety_geometry_cache',{}))
    route._approach_geometry_cache={key:(grid,dict(legs)) for key,(grid,legs) in getattr(g.route,'_approach_geometry_cache',{}).items()}
    incidents=copy.copy(g.incidents)
    incidents.records=copy.deepcopy(g.incidents.records)
    incidents.runtime_stations=copy.deepcopy(g.incidents.runtime_stations)
    incidents.game=SimpleNamespace(train=dict(g.base_train))
    route._operational_events=incidents
    return route


def calculate(job):
    from engine import automatic_schedule
    schedule = automatic_schedule(job['route'].data, job['train'], job['difficulty'],
        job['mode'], True, job['route'].direction, _route=job['route'],
        _start=job['position'], _initial_speed=job['speed'],
        _environment_start=job['environment'])
    legs=schedule['legs']
    speed_ids=set(job.get('speed_ids',[]))
    if speed_ids:
        baseline=copy.copy(job['route']);incidents=copy.copy(baseline._operational_events)
        incidents.records=copy.deepcopy(incidents.records)
        for event in incidents.records:
            if event['id'] in speed_ids:event['status']='completed'
        baseline._operational_events=incidents
        free=automatic_schedule(baseline.data,job['train'],job['difficulty'],job['mode'],True,baseline.direction,_route=baseline,_start=job['position'],_initial_speed=job['speed'],_environment_start=job['environment'])['legs']
        for leg,other,station in zip(legs,free,job['route'].stations):
            slack=max(0,station.get('operational_arrival',station['scheduled_arrival'])-(job['offset']+other['arrival']))
            leg['speed_delay_seconds']=max(0,leg['arrival']-other['arrival']-slack)
    return legs


class RuntimePlanner:
    def __init__(self, game):
        self.game = game
        self.generation = 0
        self.future = None
        self.running = None
        self.pending = None
        self.added_stops = {}

    @property
    def busy(self):
        return self.future is not None or self.pending is not None

    def request(self, kind='environment', changed_index=None, old_dwell=None):
        g = self.game
        if kind=='stop':self.added_stops.setdefault(changed_index,old_dwell)
        self.added_stops={i:dwell for i,dwell in self.added_stops.items() if i>=g.index}
        if self.added_stops:kind='stop'
        self.generation += 1
        route = snapshot_route(g)
        route.stations=route.stations[g.index:]
        offset = max(g.t, g.release if g.doors else g.t)
        # Remove provisional allowances from the comparison baseline.
        for event in route._operational_events.speed_limits():
            if event.get('schedule_booked'):continue
            for key,seconds in event.get('speed_preview',{}).items():
                ix=int(key)-g.index
                if 0<=ix<len(route.stations):
                    st=route.stations[ix]
                    st['operational_arrival']=st.get('operational_arrival',st['scheduled_arrival'])-seconds
        self.pending = dict(generation=self.generation, kind=kind, route=route,
            index=g.index, position=g.s, speed=g.v, offset=offset,ready_at=time.monotonic()+DEFER_SECONDS,
            train=g.train_id, difficulty=g.route.data.get('schedule_difficulty', 'normal'),
            mode=g.mode, changed_index=dict(self.added_stops), old_dwell=old_dwell,
            speed_ids=[e['id'] for e in route._operational_events.speed_limits() if not e.get('schedule_booked')],
            station_key=self.station_key(),
            environment=dict(count=g.environment.passengers, weather=g.environment.weather, elapsed=offset))
        self._start()

    def station_key(self):
        return tuple((s['center'], s['stop_enabled'], s['dwell']) for s in self.game.route.stations)

    def _start(self):
        if self.future is None and self.pending is not None and time.monotonic()>=self.pending['ready_at']:
            self.running, self.pending = self.pending, None
            self.future = _executor.submit(calculate, self.running)

    def poll(self):
        if self.game.done:
            self.pending=None;self.added_stops.clear()
            if self.future is not None:self.future.cancel()
            self.future=self.running=None
            return
        self._start()
        if self.future is None or not self.future.done():
            return
        g = self.game
        future, job = self.future, self.running
        self.future = self.running = None
        if job['generation'] != self.generation or g.done:
            self._start()
            return
        if job['index'] != g.index or job['station_key'] != self.station_key():
            self.request()
            return
        try:
            legs = future.result()
            g.apply_speed_schedule(legs,job.get('speed_ids',[]))
            if job['kind'] == 'stop':
                from engine import apply_remaining_schedule
                apply_remaining_schedule(g, legs, job['changed_index'], job['old_dwell'], job['offset'])
                self.added_stops.clear()
            else:
                g.apply_environment_schedule(legs, job['offset'])
        except ValueError as exc:
            g.environment_schedule_warning = '目前天氣／載重無法安全排時：' + str(exc)
        except Exception:
            g.environment_schedule_warning = '預測時刻更新失敗；保安與實際動力仍正常運作，請重新切換天氣重試'
        self._start()
