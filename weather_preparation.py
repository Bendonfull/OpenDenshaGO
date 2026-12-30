"""Bounded, session-local weather physics and approach preparations.

Long services prepare five weather variants while the loading screen is up.
New passenger/stop configurations warm later outside the simulation lock.
"""
from collections import OrderedDict
import time
from runtime_planning import snapshot_route,LONG_ROUTE_METERS


def prepare(job):
    from environment import WEATHER,spatial_train,effective_dynamics
    from track_environment import exposure_profile
    from safety_patterns import SafetyPatterns
    from station_approach import StationApproaches
    route,base,config=job['route'],job['base'],job['config']
    result={};equivalent={}
    for weather in WEATHER:
        if exposure_profile(route).intervals:
            train=spatial_train(route,base,config,job['train_id'],weather,[0.],[job['count']])
        else:train=effective_dynamics(base,config,job['count'],weather,job['train_id'])
        samples=train.get('_dynamics_plan',{}).get('trains',[train])
        signature=tuple((t['brake'],t.get('_dynamics',{}).get('traction_raw',t['accel']),
                         min(t.get('_dynamics',{}).get('traction_raw',t['accel']),t.get('_dynamics',{}).get('traction_cap',t['accel']))) for t in samples)
        if signature in equivalent:patterns,approaches=equivalent[signature]
        else:
            patterns=SafetyPatterns(route,train,job['safety'])
            approaches=StationApproaches(route,train);approaches.patterns=patterns
            if job['automatic']:
                for i in range(len(route.stations)):approaches.for_station(i)
            equivalent[signature]=(patterns,approaches)
        result[(weather,job['count'],job['stops'])]=(train,patterns,approaches)
    return result


class WeatherPreparations:
    def __init__(self,game):
        self.game=game;self.cache=OrderedDict();self.future=None;self.running=None;self.pending=None

    def key(self):
        return self.game.environment.passengers,(self.game.mode, tuple((s['center'],s['stop_enabled'],s.get('track_revision',0)) for s in self.game.route.stations))

    def job(self):
        g=self.game;count,stops=self.key()
        return dict(route=snapshot_route(g),base=dict(g.base_train),config=g.environment.config,
                    train_id=g.train_id,count=count,stops=stops,safety=dict(g.safety.config),
                    automatic=any(o['control']=='automatic' for o in g._signal_controller.signals))

    def remember(self,result):
        for key,bundle in result.items():
            self.cache[key]=bundle;self.cache.move_to_end(key)
        while len(self.cache)>10:self.cache.popitem(last=False)

    def initialize(self):
        self.remember(prepare(self.job()))

    def take(self,weather):
        self.poll();count,stops=self.key();key=(weather,count,stops)
        bundle=self.cache.get(key)
        if bundle is not None:self.cache.move_to_end(key)
        return bundle

    def schedule(self):
        if self.game.route.length<=LONG_ROUTE_METERS:return
        from environment import WEATHER
        count,stops=self.key()
        if all((w,count,stops) in self.cache for w in WEATHER):return
        if self.running and (self.running['count'],self.running['stops'])==(count,stops):return
        self.pending=self.job();self.pending['ready_at']=time.monotonic()+1.25

    def poll(self):
        if self.game.done:
            self.pending=None
            if self.future:self.future.cancel()
            self.future=self.running=None
            return
        if self.future is not None and self.future.done():
            try:
                result=self.future.result()
                if (self.running['count'],self.running['stops'])==self.key():self.remember(result)
            except Exception:
                pass  # Optional warming never changes the live physics or forecasts.
            self.future=self.running=None
        if self.future is None and self.pending is not None and time.monotonic()>=self.pending['ready_at']:
            from runtime_planning import _executor
            self.running,self.pending=self.pending,None
            self.future=_executor.submit(prepare,self.running)
