"""Normal signal envelope without running, disclosing or drawing incidents.

Heads are evaluated on approach after earlier station stops have completed.
Routine station cautions use the shared train/leg position plan; other red/off
heads retain bounded warning propagation. Authored red/off signals have no
predictable opening time and are reported, never invented.
"""
import bisect
import copy
import math
from types import SimpleNamespace
from dynamic_signals import SignalController
from safety_patterns import SafetyPatterns
from safety_profiles import resolved_settings, warning_sequence


class NormalSignalPlan:
    def __init__(self, route, train, start, check=lambda: None):
        self.config=resolved_settings(route.data,train)
        self.enabled=self.config['system']!='off'
        self.warnings=[];self.codes=[];self.targets=[];self.holds=[]
        if not self.enabled:return
        self.patterns=SafetyPatterns(route,train,self.config)
        self.route,self.train,self.start=route,train,start
        g=SimpleNamespace(route=route,train=train,s=start,v=train['vmax']/3.6,
                          failure=None,emergency=False,reverse=False,doors=False,
                          index=0,t=0.,release=0.,done=False,_departure_station=route.origin)
        g.route=copy.copy(route);g.route.safety_config=self.config
        controller=SignalController(g)
        controller.approaches.patterns=self.patterns
        positions=[st['center']+train['length']/2 for st in route.stations]
        stopped=[(i,s) for i,(st,s) in enumerate(zip(route.stations,positions)) if st['stop_enabled']]
        stop_positions=[p for j,p in stopped]
        warning=warning_sequence(self.config)
        rank=lambda a:999 if a in ('red','off') else 400-self.config['aspect_speeds'].get(a,400)
        for i,obj in enumerate(controller.main):
            if i%32==0:check()
            if obj['s']<=start:continue
            g.s=obj['s']-1e-6;g.index=bisect.bisect_right(positions,g.s)
            before=bisect.bisect_right(stop_positions,g.s)-1
            g._departure_station=route.stations[stopped[before][0]] if before>=0 else route.origin
            horizon,target=controller._context(g)
            following=None;following_station=None
            for head in reversed(controller.main[i:i+4]):
                aspect=controller._base(head,g,horizon,target)[0] if head['control']=='automatic' else head['aspect']
                station=controller.routine_station(head,g,target,aspect)
                if head['control']=='automatic' and following_station is None and following in warning and rank(warning[following])>rank(aspect):
                    aspect=warning[following]
                    station=None
                following=aspect;following_station=station
            if following in ('red','off'):
                self.warnings.append(obj['name']+'：停止／熄燈無固定開放時間，時刻估算不包含人工開放等候')
                speed=train['vmax']
            else:speed=min(train['vmax'],self.config['aspect_speeds'].get(following,train['vmax']))
            self.codes.append((obj['s'],speed))
            if speed<train['vmax']:self.targets.append(dict(s=obj['s'],speed=speed))
            if obj['control']=='automatic' and obj['type']=='departure':
                station=controller.bound.get(obj['id'])
                if station and station['index']>=0 and station['stop_enabled']:
                    stop=positions[station['index']]
                    previous_index=bisect.bisect_left(stop_positions,stop)-1
                    previous=max(start,stop_positions[previous_index]) if previous_index>=0 else start
                    if obj['s']-self.config['stop_margin_m']<=stop:
                        self.warnings.append(obj['name']+'：出發號誌停止餘量侵入停車線，請將號誌後移')
                    else:self.holds.append((previous,stop,dict(s=obj['s'],speed=0.)))
        self.targets.extend(dict(s=e['s'],speed=e['limit']) for e in route.speed_events(train) if not e['release'] and e['s']>start)
        self.targets.append(dict(s=route.length,speed=0.))

    def apply(self,xs,speeds,check=lambda: None):
        if not self.enabled:return speeds
        result=list(speeds);index=0;code=self.train['vmax']
        for i,x in enumerate(xs):
            if i%2048==0:check()
            while index<len(self.codes) and self.codes[index][0]<=x+1e-7:
                code=self.codes[index][1];index+=1
            result[i]=min(result[i],code/3.6)
        for target in self.targets:
            check()
            i=bisect.bisect_right(xs,target['s'])-1
            for j in range(min(i,len(xs)-1),-1,-1):
                value=self.patterns.allowed(xs[j],target)
                result[j]=min(result[j],value/3.6)
                if value>=self.train['vmax']:break
        for lo,stop,target in self.holds:
            check()
            for j in range(bisect.bisect_right(xs,stop)-1,bisect.bisect_left(xs,lo)-1,-1):
                value=self.patterns.allowed(xs[j],target)
                result[j]=min(result[j],value/3.6)
                if value>=self.train['vmax']:break
        if self.config['system']=='ATC':result=[math.floor(v*3.6/5+1e-9)*5/3.6 for v in result]
        return result
