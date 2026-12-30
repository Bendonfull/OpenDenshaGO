"""Session incidents: one service lottery, warning gates and serialized random jobs."""
from incident_braking import notice_plan,response_state,reaction_seconds

import incident_timing
import copy
import random
import math
from route_objects import ASPECTS, finite
from visibility import DENSE_FOG_VISIBILITY_M, DENSE_FOG_SPEED_KMH, DENSE_FOG_MAX_SPEED_KMH

KINDS = {'temporary_limit':'臨時限速', 'construction':'施工慢行', 'dense_fog':'特濃霧', 'extended_dwell':'延長停留',
         'skip_stop':'臨時不停靠', 'temporary_hold':'臨時停靠待避', 'signal_change':'號誌臨時切換', 'signal_fault':'號誌故障顯示',
         'signal_section_fault':'區間號誌全部故障', 'track_obstruction':'軌道異物阻塞'}
SPEED_KINDS = ('temporary_limit', 'construction', 'dense_fog')
RANGE_KINDS = SPEED_KINDS + ('signal_section_fault',)
SIGNAL_KINDS = ('signal_change', 'signal_fault', 'signal_section_fault')
FAULT_KINDS = ('signal_fault', 'signal_section_fault')
FAULT_STOP_METERS = 10.
FAULT_STOP_SECONDS = 2.
STATION_KINDS = ('extended_dwell', 'skip_stop', 'temporary_hold')

def chainage(s):
    meters = max(0, int(math.floor(s + .5)))
    return f'{meters // 1000}K+{meters % 1000:03d}'

def settings(data):
    raw = data.get('operational_events', {})
    if not isinstance(raw, dict): raise ValueError('臨時事件設定必須為物件')
    enabled = raw.get('random_enabled', False)
    if not isinstance(enabled, bool): raise ValueError('隨機事件開關必須為布林值')
    multi = raw.get('multi_task', False)
    if not isinstance(multi, bool): raise ValueError('多任務開關必須為布林值')
    out = dict(multi_task=multi, random_enabled=enabled, probability_percent=finite(raw.get('probability_percent', .01), .0001, 100), types={})
    types = raw.get('types', {})
    if not isinstance(types, dict): raise ValueError('事件類型設定必須為物件')
    for kind in KINDS:
        item = types.get(kind, {})
        if not isinstance(item, dict) or not isinstance(item.get('enabled', True), bool): raise ValueError('事件類型開關格式無效')
        out['types'][kind] = dict(enabled=item.get('enabled', kind!='dense_fog'), weight=finite(item.get('weight', 1), 0, 10000))
    for key, default, lo, hi in [('speed_kmh',40,5,400), ('length_m',500,10,100000),
                                ('extra_dwell_seconds',30,1,3600), ('duration_seconds',60,1,3600), ('announce_m',1500,0,30000),
                                ('task_interval_seconds',180,180,86400), ('reaction_seconds',3,0,30),
                                ('obstruction_bonus',10,0,1000), ('obstruction_penalty',20,0,1000)]:
        out[key] = finite(raw.get(key, default), lo, hi)
    return out

def definitions(data):
    """Validate new executable definitions; old disabled reservations round-trip intact."""
    config = settings(data)
    rows = data.get('event_definitions', [])
    if not isinstance(rows, list) or len(rows)>20000: raise ValueError('事件最多 20000 筆')
    total = sum(float(s['length']) for s in data.get('segments', []))
    stations = {s.get('id'):s for s in data.get('stations', [])}
    if data.get('start_station'): stations[data['start_station'].get('id')] = data['start_station']
    signals = {o['id']:o for o in data.get('objects', []) if o.get('kind')=='signal'}
    out=[]; ids=set()
    for raw in rows:
        if not isinstance(raw, dict): raise ValueError('事件項目必須為物件')
        if raw.get('kind') not in KINDS:
            if raw.get('enabled') is False: continue
            raise ValueError('不支援的事件類型；舊預留事件請先停用')
        e=copy.deepcopy(raw); key=e.get('id')
        if not isinstance(key,str) or not 1<=len(key)<=100 or key in ids: raise ValueError('事件 ID 無效或重複')
        ids.add(key)
        if not isinstance(e.get('enabled',True),bool): raise ValueError('事件開關必須為布林值')
        e.setdefault('enabled',True); e.setdefault('direction','both')
        if not e['enabled']:continue
        anchors=e.get('anchors',{})
        if not isinstance(anchors,dict) or any(not isinstance(a,dict) for a in anchors.values()):raise ValueError('事件錨點格式無效')
        for a in anchors.values():
            if a.get('orphaned') or a.get('segment_id') not in {s.get('id') for s in data.get('segments',[])}:raise ValueError('事件錨點區段已刪除，請重新指定里程')
        if e['direction'] not in ('both','forward','backward'): raise ValueError('事件方向無效')
        e['name']=str(e.get('name',KINDS[e['kind']]))[:100]
        e['announce_m']=finite(e.get('announce_m',1500),0,30000)
        e['duration_seconds']=finite(e.get('duration_seconds',60),1,3600)
        e.setdefault('release','rear' if e['kind'] in SPEED_KINDS else 'duration')
        if e['release'] not in ('rear','duration'): raise ValueError('事件解除方式無效')
        e.setdefault('precondition','always')
        if e['precondition'] not in ('always','moving','stopped','doors_open'): raise ValueError('事件前置狀態無效')
        if not isinstance(e.get('depends_on',''),str): raise ValueError('前置事件 ID 格式無效')
        trigger=e.setdefault('trigger',{'type':'distance','s':e.get('start_s',0)})
        if not isinstance(trigger,dict) or trigger.get('type') not in ('distance','time','station'): raise ValueError('事件觸發條件無效')
        if trigger['type']=='distance': trigger['s']=finite(trigger.get('s'),0,total)
        if trigger['type']=='time': trigger['seconds']=finite(trigger.get('seconds'),0,86400)
        if trigger['type']=='station' and trigger.get('station_id') not in stations: raise ValueError('事件觸發車站已刪除')
        if e['kind'] in RANGE_KINDS:
            e['start_s']=finite(e.get('start_s'),0,total);e['end_s']=finite(e.get('end_s'),0,total)
            if e['end_s']<=e['start_s']: raise ValueError('事件終點里程必須大於起點')
            if e['kind']=='dense_fog':
                e['speed_kmh']=finite(e.get('speed_kmh',DENSE_FOG_SPEED_KMH),5,DENSE_FOG_MAX_SPEED_KMH)
                e['release']='rear'
            elif e['kind'] in SPEED_KINDS: e['speed_kmh']=finite(e.get('speed_kmh',40),5,400)
        if e['kind'] in STATION_KINDS:
            if e.get('station_id') not in stations: raise ValueError('事件目標車站已刪除')
            e['extra_dwell_seconds']=finite(e.get('extra_dwell_seconds',30),1,3600)
        if e['kind'] in ('signal_change','signal_fault'):
            if e.get('signal_id') not in signals: raise ValueError('事件目標號誌已刪除')
            if e['kind']=='signal_change' and e.get('aspect','yellow') not in ASPECTS: raise ValueError('事件燈號無效')
            e.setdefault('aspect','yellow')
        if e['kind'] in SPEED_KINDS+('track_obstruction',):
            e['reaction_seconds']=finite(e.get('reaction_seconds',config['reaction_seconds']),0,30)
        out.append(e)
    by_id={e['id']:e for e in out}
    for e in out:
        seen={e['id']}; prev=e.get('depends_on')
        while prev:
            if prev not in by_id: raise ValueError('前置事件不存在')
            if prev in seen: raise ValueError('前置事件不可循環相依')
            seen.add(prev);prev=by_id[prev].get('depends_on')
    return config,out

class OperationalEvents:
    def __init__(self, game, rng=None, *, restoring=False):
        self.game=game; self.rng=rng or random.Random(); self.config,rows=definitions(game.route.data)
        self.records=[]; self.revision=0; self.drawn=False; self.won=False; self.station_updates={}
        self.last_finished=None; self.score_delta=0.; self.random_count=0
        self.station_ids={s.get('id'):s for s in game.route.data.get('stations',[])}
        if game.route.data.get('start_station'):
            self.station_ids[game.route.data['start_station'].get('id')]=game.route.data['start_station']
        ids_by_center={round(float(s['center']),5):k for k,s in self.station_ids.items()}
        self.runtime_stations={}
        for st in game.route.stations:
            key=ids_by_center.get(round(self.original(st['center']),5))
            self.runtime_stations[key]=st
        self.signals={o['id']:dict(o,s=self.original(o['s'])) for o in game.route.data.get('objects',[])
                      if o['kind']=='signal' and o['direction'] in (game.route.direction,'both')}
        if restoring:return
        for e in rows:
            if e['enabled'] and (e['kind']=='dense_fog' or self.config['types'][e['kind']]['enabled']) and e['direction'] in (game.route.direction,'both'):
                self.records.append(self._prepare(e))
        if self.config['random_enabled']:
            # Exactly ONE Bernoulli draw for the whole service. Multi-task uses
            # this same lottery; subsequent choices select jobs, never re-roll it.
            self.drawn=True; self.won=self.rng.random()<self.config['probability_percent']/100
            if self.won:
                if self.config['multi_task']:
                    self.records.extend(self._plan_multi())
                else:
                    candidates=self._random_candidates(game.s+(self.terminal()-game.s)*.25)
                    if candidates:self.records.append(self._choose(candidates))
                self.random_count=sum(e['random'] for e in self.records)

    def original(self,s):
        return self.game.route.length-s if self.game.route.direction=='backward' else s

    def terminal(self):
        g=self.game
        return g.route.stations[-1]['center']+g.train['length']/2

    def _prepare(self,event,random_event=False):
        e=copy.deepcopy(event); e.update(status='pending',random=random_event,started_at=None,notified=False)
        g=self.game
        if g.route.direction=='backward':
            if e['kind'] in RANGE_KINDS:
                e['start_s'],e['end_s']=g.route.length-e['end_s'],g.route.length-e['start_s']
            if e['trigger']['type']=='distance':
                e['trigger']['s']=self.original(e['trigger']['s'])
                if e['kind'] in RANGE_KINDS and event['trigger']['s']<=event['start_s']:
                    e['trigger']['s']=max(0,e['start_s']-(event['start_s']-event['trigger']['s']))
        kind=e['kind']
        if kind in SPEED_KINDS and e['end_s']+g.train['length']<=g.s:e['status']='skipped'
        if kind in STATION_KINDS:
            st=self.runtime_stations.get(e['station_id'])
            if not st or kind=='skip_stop' and (st is g.route.stations[-1] or not st['stop_enabled']) or kind=='temporary_hold' and st is g.route.stations[-1]:e['status']='skipped'
        if kind in ('signal_change','signal_fault'):
            if e['signal_id'] not in self.signals or self.signals[e['signal_id']]['s']<=g.s:e['status']='skipped'
        if kind=='signal_section_fault':
            e['signal_ids']=[k for k,o in self.signals.items() if e['start_s']<=o['s']<=e['end_s'] and o['s']>g.s]
            if not e['signal_ids']:e['status']='skipped'
        if e['trigger']['type']=='station' and e['trigger']['station_id'] not in self.runtime_stations:e['status']='skipped'
        return e

    def _choose(self,rows):
        return copy.deepcopy(self.rng.choices(rows,weights=[self.config['types'][e['kind']]['weight'] for e in rows],k=1)[0])

    def _random_candidates(self,cursor):
        g=self.game; c=self.config; result=[]; terminal=self.terminal(); span=terminal-cursor
        if span<20:return result
        for kind in KINDS:
            rule=c['types'][kind]
            if not rule['enabled'] or rule['weight']<=0:continue
            e=dict(id='random_incident',name=KINDS[kind],kind=kind,enabled=True,direction='both',announce_m=c['announce_m'],
                   duration_seconds=c['duration_seconds'],release='rear',precondition='always',status='pending',random=True,
                   started_at=None,notified=False)
            trigger=cursor; finish=None
            if kind in SPEED_KINDS:
                target_speed=DENSE_FOG_SPEED_KMH if kind=='dense_fog' else c['speed_kmh']
                speed=g.train['vmax']*g.train['derailment']['absolute_speed_ratio']/3.6
                plan=self.braking_plan(cursor,speed,target_speed,c['reaction_seconds'],train=self.reservation_train())
                if plan is None:continue
                start=max(cursor+c['announce_m'],plan['target_s'])
                end=min(terminal-g.train['length']-5,start+c['length_m'])
                if end-start<10:continue
                e.update(start_s=start,end_s=end,speed_kmh=target_speed);finish=end+g.train['length']
            elif kind in STATION_KINDS:
                if kind=='temporary_hold':
                    speed=g.train['vmax']/3.6
                    e['announce_m']=max(e['announce_m'],speed*speed/(1.5*g.train['brake'])+speed*2+g.train['length']+50)
                eligible=[(k,st) for k,st in self.runtime_stations.items() if (st['stop_enabled'] or kind=='temporary_hold')
                          and cursor+10<st['center']+g.train['length']/2<terminal-1]
                if not eligible:continue
                key,st=self.rng.choice(eligible); point=st['center']+g.train['length']/2
                e.update(station_id=key,extra_dwell_seconds=c['extra_dwell_seconds'])
                trigger=max(cursor,point-e['announce_m']);finish=point+2
            elif kind in SIGNAL_KINDS:
                eligible=[o for o in self.signals.values() if cursor+10<o['s']<terminal-5]
                if not eligible:continue
                obj=self.rng.choice(eligible);point=obj['s'];trigger=max(cursor,point-c['announce_m']);finish=point+1
                if kind=='signal_section_fault':
                    end=min(terminal-5,point+c['length_m'])
                    ids=[k for k,o in self.signals.items() if point<=o['s']<=end]
                    e.update(start_s=point,end_s=end,signal_ids=ids)
                    finish=max(self.signals[k]['s'] for k in ids)+1
                else:e.update(signal_id=obj['id'],aspect='yellow')
            else:
                # Reserve enough room even at the fastest non-derailed speed.
                speed=g.train['vmax']*g.train['derailment']['absolute_speed_ratio']/3.6
                forecast=self.obstruction_position(cursor,speed,c['reaction_seconds'],train=self.reservation_train())
                if forecast is None:continue
                e.update(reaction_seconds=c['reaction_seconds'],precondition='moving');finish=forecast
            if finish>=terminal-1:continue
            e.update(trigger=dict(type='distance',s=trigger),finish_bound=finish)
            result.append(e)
        return result

    def _plan_multi(self):
        g=self.game
        # Spatial reservations guarantee that driving to a later job cannot use
        # up the cooldown before it is published, even at the accident threshold.
        reserve_speed=g.train['vmax']*g.train['derailment']['absolute_speed_ratio']/3.6
        gap=reserve_speed*(self.config['task_interval_seconds']+2)
        cursor=g.s+30
        candidates=self._random_candidates(cursor)
        candidates=[e for e in candidates if any(n['kind']!=e['kind'] for n in self._random_candidates(e['finish_bound']+gap))]
        if not candidates:
            raise ValueError('多任務需要至少兩種可用事件及足夠行駛區間；請增加事件類型、縮短事件間隔或選擇較長路線')
        first=self._choose(candidates); jobs=[first];used={first['kind']}
        fog=self.config['types']['dense_fog']
        max_jobs=len(KINDS)-(not fog['enabled'] or fog['weight']<=0)
        target=self.rng.choice(list(range(2,max_jobs+1)))
        while len(jobs)<target:
            cursor=jobs[-1]['finish_bound']+gap
            candidates=[e for e in self._random_candidates(cursor) if e['kind'] not in used]
            if not candidates:break
            e=self._choose(candidates);jobs.append(e);used.add(e['kind'])
        for i,e in enumerate(jobs):e['id']=f'random_incident_{i+1}'
        return jobs

    def _notify(self,e,phase,message):
        e['message']=message
        self.game.emit('incident.'+phase,event_id=e['id'],event_kind=e['kind'],name=e['name'],message=message,random=e['random'])
        self.game.message=message

    @staticmethod
    def _station_name(st):
        name=st['name']
        return name if name.endswith('站') else name+'站'

    def _location(self,start,end):
        g=self.game
        stations=([g.route.origin] if g.route.origin else [])+g.route.stations
        across=[st for st in stations if start<=st['center']<=end]
        if len(across)==1:return self._station_name(across[0])+'前後區間'
        if across:return self._station_name(across[0])+'至'+self._station_name(across[-1])+'區間'
        before=next((st for st in reversed(stations) if st['center']<start),None)
        after=next((st for st in stations if st['center']>end),None)
        if before and after:return self._station_name(before)+'至'+self._station_name(after)+'區間'
        return self._station_name(before or after)+'前後區間' if before or after else '前方區間'

    def _chainage_range(self,e):
        a,b=sorted((self.original(e['start_s']),self.original(e['end_s'])))
        return chainage(a)+'～'+chainage(b)

    def _signal_end(self,e):
        ids=e.get('signal_ids',[e.get('signal_id')])
        return max(self.signals[k]['s'] for k in ids)

    def _fault_stop_range(self):
        safety=self.game.safety
        return max(FAULT_STOP_METERS,safety.config['stop_margin_m']+2) if safety.enabled else FAULT_STOP_METERS

    def _at_fault_stop(self,key):
        g=self.game;point=self.signals[key]['s'];distance=point-g.s
        if g.v>.001 or distance<=0:return False
        if distance<=self._fault_stop_range():return True
        # ATC rounds its speed curve down to 5 km/h steps. In low adhesion its
        # zero-code holding point can lie upstream of the usual ten-metre zone.
        # Accept that same protected endpoint instead of demanding impossible creep.
        return (g.safety.system=='ATC' and
                g.safety.patterns.allowed(g.s,dict(s=point,speed=0))<5)

    def _repair_fault(self,e):
        g=self.game;repaired=e.get('repaired_signal_ids',[])
        ahead=sorted((key for key in e.get('signal_ids',[e.get('signal_id')])
                      if key not in repaired and self.signals[key]['s']>g.s),
                     key=lambda key:self.signals[key]['s'])
        if not ahead:
            self._complete(e);return
        key=ahead[0]
        if not self._at_fault_stop(key):
            e.pop('repair_started_at',None);e.pop('repair_signal_id',None);return
        if e.get('repair_signal_id')!=key:
            e.update(repair_signal_id=key,repair_started_at=g.t)
        if g.t-e['repair_started_at']<FAULT_STOP_SECONDS-1e-9:return
        incident_timing.shift(g,g.index,FAULT_STOP_SECONDS)
        e.setdefault('repaired_signal_ids',[]).append(key)
        e.pop('repair_started_at',None);e.pop('repair_signal_id',None)
        message=self.signals[key]['name']+' 已確認停妥，故障修復並恢復原號誌控制'
        if g.safety.emergency:message+='；保安 EB 請回 N 後按 K 復歸'
        if g.emergency:message+='；駕駛緊急制動請按 X 解除'
        if len(ahead)==1:self._complete(e,message)
        else:
            self.revision+=1
            self._notify(e,'updated',message+'；前方其餘故障號誌仍須逐架停車確認')

    def _warning_point(self,e):
        g=self.game;kind=e['kind']
        if e.get('random') and kind in SPEED_KINDS:return e['trigger']['s']
        if kind in RANGE_KINDS:return e['start_s']-e['announce_m']
        if kind in SIGNAL_KINDS:return self.signals[e['signal_id']]['s']-e['announce_m']
        if kind in STATION_KINDS:
            st=self.runtime_stations.get(e['station_id'])
            return st['center']+g.train['length']/2-e['announce_m'] if st else math.inf
        return -math.inf

    def _finish_bound(self,e):
        g=self.game;kind=e['kind']
        if kind in SPEED_KINDS:return e['end_s']+g.train['length']
        if kind in SIGNAL_KINDS:return self._signal_end(e)
        if kind in STATION_KINDS:
            st=self.runtime_stations.get(e['station_id'])
            return st['center']+g.train['length']/2+2 if st else math.inf
        return self.obstruction_position(g.s,g.v,e.get('reaction_seconds',self.config['reaction_seconds'])) or math.inf

    def _triggered(self,e):
        g=self.game;tr=e['trigger']
        if tr['type']=='time':ready=g.t>=tr['seconds']
        elif tr['type']=='distance':ready=g.s>=tr['s']
        else:
            st=self.runtime_stations.get(tr['station_id'])
            ready=bool(st and g.s>=st['center']+g.train['length']/2-e['announce_m'])
        if e['kind'] in SPEED_KINDS and not e['random'] and g.v*3.6>e['speed_kmh']+.1:
            # Fixed locations stay fixed. Distance/station notices may advance;
            # time triggers are never disclosed before their authored time.
            if ready or tr['type']!='time':
                response=self.reaction_forecast(e.get('reaction_seconds',self.config['reaction_seconds']))
                if response is None:return True
                position,speed=response
                patterns=self.notice_patterns()
                if patterns.allowed(position,dict(s=e['start_s'],speed=e['speed_kmh']))<=speed*3.6+10:return True
        return ready and g.s>=self._warning_point(e)

    def reservation_train(self):
        if not hasattr(self,'_reservation_train'):
            from environment import vehicle_model,planning_weather,spatial_train,passengers_enabled
            g=self.game;c=g.environment.config;model=vehicle_model(g.base_train,c,g.train_id) if c['enabled'] else None
            if model:
                count=model['max_passengers'] if passengers_enabled(c) else 0
                self._reservation_train=spatial_train(g.route,g.base_train,c,g.train_id,planning_weather(c),[0.],[count])
            else:self._reservation_train=g.base_train
        return self._reservation_train

    def braking_plan(self,start,speed,target,reaction,train=None,end=None):
        g=self.game
        return notice_plan(g.route,train or g.train,start,speed,target,reaction,
                           min(self.terminal()-g.train['length']-5,end) if end is not None else self.terminal()-g.train['length']-5)

    def reaction_forecast(self,requested):
        g=self.game
        key=(int(g.t*10),int(g.s/20),int(g.v*3.6/5),g.environment.revision,requested)
        if getattr(self,'_reaction_key',None)!=key:
            self._reaction_key=key
            self._reaction_value=response_state(g.route,g.train,g.s,g.v,reaction_seconds(requested),self.terminal())
        return self._reaction_value

    def notice_patterns(self):
        g=self.game;plan=g.train.get('_dynamics_plan')
        key=id(plan) if plan else (g.train['brake'],g.train['accel'])
        if getattr(self,'_notice_key',None)!=key:
            from safety_patterns import SafetyPatterns
            self._notice_key=key
            self._notice_patterns=SafetyPatterns(g.route,dict(g.train),g.safety.config,design_ratio=.60)
        return self._notice_patterns

    def _skip_unsafe(self,e):
        e.update(status='skipped',notified=True,completed_at=self.game.t,skip_reason='insufficient_braking_distance')
        self.revision+=1;self.last_finished=self.game.t
        self._notify(e,'updated',e['name']+'：剩餘距離不足以預留反應及制動，本次不發布限制；未扣分')

    def _place_speed_event(self,e):
        g=self.game;requested=e.get('reaction_seconds',self.config['reaction_seconds'])
        if not e['random'] and g.v*3.6<=e['speed_kmh']+.1:
            e['braking_notice']=dict(required_distance_m=0,reaction_seconds=max(3.,requested),delivery_seconds=.5,target_speed_kmh=e['speed_kmh'])
            return True
        ceiling=self.terminal()-g.train['length']-5
        length=e['end_s']-e['start_s']
        if e['random']:
            following=[r for r in self.records if r['random'] and r['status']=='pending' and r['trigger']['s']>e['trigger']['s']]
            if following:
                reserve=g.train['vmax']*g.train['derailment']['absolute_speed_ratio']/3.6
                ceiling=min(ceiling,min(r['trigger']['s'] for r in following)-reserve*(self.config['task_interval_seconds']+2)-g.train['length'])
        plan=self.braking_plan(g.s,g.v,e['speed_kmh'],requested,end=ceiling-length if e['random'] else ceiling)
        if plan is None:return False
        if e['random']:
            start=max(g.s+e['announce_m'],plan['target_s'])
            if start+length>ceiling+1e-6:return False
            e.update(start_s=start,end_s=start+length)
        elif plan['target_s']>e['start_s']+1e-6:return False
        e['braking_notice']=plan
        return True

    def update(self):
        g=self.game
        if g.t<=0 or g.done:return  # No incident voice/subtitle before operation starts.
        for e in self.records:
            if e['status']!='active':continue
            kind=e['kind']
            if kind in SPEED_KINDS:
                occupied=e['start_s']<=g.s<e['end_s']+g.train['length']
                expired=e['release']=='duration' and g.t>=e['started_at']+e['duration_seconds']
                if g.s>=e['end_s']+g.train['length'] or expired and not occupied:self._complete(e)
            elif kind in SIGNAL_KINDS:
                if g.s>=self._signal_end(e):self._complete(e)
                elif kind in FAULT_KINDS:self._repair_fault(e)
                elif g.route.safety_config['system']!='off':
                    # Authored temporary stop indications keep their configured
                    # wait; faults above use the short per-head stop confirmation.
                    blocked=e.get('aspect') in ('red','off')
                    first=min(self.signals[key]['s'] for key in e.get('signal_ids',[e.get('signal_id')]) if self.signals[key]['s']>=g.s)
                    if blocked and g.v<=.001 and 0<=first-g.s<=max(50,g.train['length']):
                        e.setdefault('repair_started_at',g.t)
                        if g.t>=e['repair_started_at']+e['duration_seconds']:
                            incident_timing.shift(g,g.index,e['duration_seconds'])
                            self._complete(e,e['name']+' 已完成停車等待修復，恢復原號誌控制')
                    else:e.pop('repair_started_at',None)
            elif kind=='track_obstruction':
                if g.s>=e['obstruction_s']:
                    g.s=e['obstruction_s']
                    self.score_delta-=self.config['obstruction_penalty'];e.update(status='failed',completed_at=g.t)
                    self.revision+=1;self.last_finished=g.t
                    self._notify(e,'failed',f"撞上軌道異物，事件扣 {self.config['obstruction_penalty']:g} 分")
                    g.fail('track_obstruction_collision','撞上軌道異物');return
                if e.get('seen_moving') and g.v<=.001:
                    # Add only this incident's delay: stopping time versus travel
                    # at publication speed. Existing timetable lateness is retained.
                    elapsed=max(0,g.t-e['started_at'])
                    free=(g.s-e['published_s'])/max(.02,e['published_speed'])
                    delay=max(0,elapsed-free)
                    incident_timing.shift(g,g.index,delay)
                    self.score_delta+=self.config['obstruction_bonus'];e['delay_seconds']=delay
                    self._complete(e,f"已在異物前完全停車，障礙解除；加 {self.config['obstruction_bonus']:g} 分，後續時刻順延 {delay:.1f} 秒；可原地續行")
            else:
                st=self.runtime_stations.get(e['station_id'])
                index=next((i for i,s in enumerate(g.route.stations) if s is st),-1)
                if kind=='extended_dwell':
                    if index<g.index and not g.doors:self._complete(e)
                elif kind=='temporary_hold':
                    current=bool(g._departure_station and st and g._departure_station['center']==st['center'])
                    if index<g.index:
                        if current and g.doors:
                            e['wait_started_at']=g.t if 'wait_started_at' not in e else e['wait_started_at']
                        elif e.get('wait_started_at') is not None or current:
                            self._complete(e,self._station_name(st)+' 待避結束，可以續行；後續時刻已調整')
                        else:
                            e.update(status='failed',completed_at=g.t);self.revision+=1;self.last_finished=g.t
                            self._notify(e,'failed',self._station_name(st)+' 未完成臨時停靠待避')
                elif st and g.s>=st['center']+g.train['length']/2:self._complete(e)
        multi=self.config['multi_task']
        if multi and (any(e['status']=='active' for e in self.records) or
                      self.last_finished is not None and g.t<self.last_finished+self.config['task_interval_seconds']):return
        for e in self.records:
            if e['status']!='pending':continue
            if e.get('depends_on') and not any(x['id']==e['depends_on'] and x['status']=='completed' for x in self.records):continue
            if not {'always':True,'moving':g.v>.02 and not g.reverse,'stopped':g.v<=.001,'doors_open':g.doors}[e['precondition']]:continue
            if self._triggered(e):
                if multi and not e['random']:
                    reserved=next((job for job in self.records if job['random'] and job['status']=='pending'),None)
                    if reserved:
                        speed=g.train['vmax']*g.train['derailment']['absolute_speed_ratio']/3.6
                        next_point=max(reserved['trigger']['s'],self._warning_point(reserved))
                        # A fixed script may use the gap only if it leaves the
                        # promised random jobs their full cooldown and track.
                        if self._finish_bound(e)+speed*(self.config['task_interval_seconds']+2)>next_point:continue
                self._activate(e)
                if multi and e['status']=='active':break

    def _remember_stations(self):
        for st in self.game.route.stations:
            self.station_updates[st['center']]=dict(center=st['center'],stop_enabled=st['stop_enabled'],arrival=st['arrival'],scheduled_arrival=st['scheduled_arrival'],predicted_arrival=st['predicted_arrival'],actual_arrival=st['actual_arrival'],operational_arrival=st.get('operational_arrival',st['scheduled_arrival']),operational_delay_seconds=st.get('operational_delay_seconds',0),dwell=st['dwell'],planned_dwell=st.get('planned_dwell'),planned_passengers=st.get('planned_passengers'))
            if st.get('track_revision'):
                self.station_updates[st['center']].update(station_scene=copy.deepcopy(st['station_scene']),platform_side=st['platform_side'],track_revision=st['track_revision'])

    def _shift_schedule(self,seconds,index):
        for st in self.game.route.stations[index:]:st['predicted_arrival']+=seconds
        self._remember_stations()

    def _station_track_choice(self,e,station,stopping):
        from station_scenery import resolve_stopping_track
        scene=copy.deepcopy(station.get('station_scene'))
        old=station.get('station_scene',{}).get('resolved_tracks',{}).get(self.game.route.direction) if station.get('station_scene') else None
        try:
            chosen=resolve_stopping_track(scene,self.game.route.direction,exit=station is not self.game.route.stations[-1],stop_enabled=stopping,preserve=True)
            if chosen!=old:
                links=scene.get('mainline_connections',{})
                boundary=self.game.route.station_grades.boundaries.get(station['center'],station['center'])
                for row in links.get('crossover_overrides',{}).values():
                    if not row.get('disabled') and row.get('s') is not None:
                        begin=row['s'] if self.game.route.direction=='forward' else self.game.route.length-row['s']-row['length_m']
                        boundary=min(boundary,begin)
                if self.game.s>=boundary:raise ValueError('列車已進入本站銜接範圍，無法安全改換用途不同的軌道')
        except ValueError as exc:
            e.update(status='skipped',notified=True,completed_at=self.game.t,skip_reason='track_usage_unavailable');self.revision+=1;self._notify(e,'updated',e['name']+' 未執行：'+str(exc));return False,None
        return True,scene

    def _commit_station_track(self,station,scene):
        from station_scenery import stopping_side
        if scene is None:return
        old = station['station_scene'].get('resolved_tracks')
        station['station_scene']=scene
        if scene.get('resolved_tracks') != old:
            self.game.refresh_station_grades()
        side=stopping_side(scene,self.game.route.direction) or station['platform_side_'+self.game.route.direction]
        station['platform_side']=station.get('platform_side','right') if side=='random' else side
        station['track_revision']=station.get('track_revision',0)+1

    def _activate(self,e):
        g=self.game;kind=e['kind'];message=e['name']
        if kind in STATION_KINDS:
            st=self.runtime_stations.get(e['station_id'])
            index=next((i for i,s in enumerate(g.route.stations) if s is st),None)
            current=bool(st and g.doors and g._departure_station and st['center']==g._departure_station['center'])
            if index is None or index<g.index and not (kind in ('extended_dwell','temporary_hold') and current) or kind=='skip_stop' and (current or not st['stop_enabled'] or st is g.route.stations[-1]) or kind=='temporary_hold' and st is g.route.stations[-1]:
                e['status']='skipped';return
            if kind=='skip_stop':
                if any(x['kind']=='temporary_hold' and x['status']=='active' and x['station_id']==e['station_id'] for x in self.records):
                    e['status']='skipped';return
                allowed,scene=self._station_track_choice(e,st,False)
                if not allowed:return
                self._commit_station_track(st,scene)
                incident_timing.freeze_leg(g,index)
                st['stop_enabled']=False
                incident_timing.stop_change(g,index,-1,st['dwell'])
                message=f"{self._station_name(st)}臨時不停靠，改為通過，免開門"
            elif kind=='temporary_hold':
                from engine import platform_length
                from safety_patterns import SafetyPatterns
                stop=st['center']+g.train['length']/2
                if platform_length(st,g.train,g.route,g.mode)<g.train['length']:
                    e['status']='skipped';return
                if not current:
                    patterns=g.safety.patterns or SafetyPatterns(g.route,g.train,g.route.safety_config)
                    if stop<=g.s or g.v*3.6>patterns.allowed(g.s,dict(s=stop,speed=0)):
                        e['status']='skipped';return
                allowed,scene=self._station_track_choice(e,st,True)
                if not allowed:return
                self._commit_station_track(st,scene)
                incident_timing.freeze_leg(g,index)
                wait=self.rng.choice(list(range(180,601)))
                e['hold_seconds']=wait
                was_stop=st['stop_enabled'];old_dwell=max(st['dwell'],st.get('planned_dwell') or 0) if was_stop else 0.
                st['stop_enabled']=True;st['dwell']=max(old_dwell,wait)
                st['planned_dwell']=max(st.get('planned_dwell') or 0,st['dwell'])
                if current:
                    before=g.release;g.release=max(g.release,g.t+wait)
                    g._departure_station.update(dwell=st['dwell'],stop_enabled=True)
                    incident_timing.shift(g,index+1,g.release-before)
                    st['operational_departure']=g.release
                    e['wait_started_at']=g.t
                elif was_stop:incident_timing.shift(g,index+1,st['dwell']-old_dwell)
                else:incident_timing.stop_change(g,index,1,st['dwell'])
                message=f"請於 {self._station_name(st)}臨時停靠待避 {wait//60} 分 {wait%60} 秒，停妥開門後計時；後續時刻已調整"
            else:
                incident_timing.freeze_leg(g,index)
                extra=e['extra_dwell_seconds'];st['dwell']+=extra
                if current:
                    # _departure_station is a target() copy after doors opened.
                    g.release=max(g.t,g.release)+extra;g._departure_station['dwell']=st['dwell']
                    st['operational_departure']=g.release
                if st.get('planned_dwell') is not None:st['planned_dwell']+=extra
                if st['stop_enabled']:incident_timing.shift(g,index+1,extra)
                message=f"請於 {self._station_name(st)}延長停留 {extra:g} 秒，後續時刻順延"
            self._remember_stations()
        elif kind in SPEED_KINDS:
            if not e['random'] and g.s>=e['end_s']+g.train['length']:e['status']='skipped';return
            if not self._place_speed_event(e):self._skip_unsafe(e);return
            message=f"{self._location(e['start_s'],e['end_s'])}{KINDS[kind]}（{self._chainage_range(e)}），前方 {max(0,e['start_s']-g.s):.0f} m 起限速 {e['speed_kmh']:g} km/h，車尾通過後解除"
            if kind=='dense_fog':message+=f"，室外能見度 {DENSE_FOG_VISIBILITY_M:g} m"
        elif kind in SIGNAL_KINDS:
            if g.s>=self._signal_end(e):e['status']='skipped';return
            if kind=='signal_section_fault':
                message=f"{self._location(e['start_s'],e['end_s'])}號誌全部故障（{self._chainage_range(e)}）"
            else:
                obj=self.signals[e['signal_id']]
                message=obj['name']+(' 號誌故障熄燈' if kind=='signal_fault' else ' 號誌臨時切換燈號')
            if kind in FAULT_KINDS:
                message+=f'，請於各故障號誌前 {self._fault_stop_range():g} m 內停妥 {FAULT_STOP_SECONDS:g} 秒，自動修復該架號誌'
            else:
                message+=('，須在停止號誌前停車並等待恢復' if g.route.safety_config['system']!='off' else '，通過後恢復（僅顯示）')
        else:
            if g.v<=.02 or g.reverse or g.doors:return
            plan=self.braking_plan(g.s,g.v,0,e.get('reaction_seconds',self.config['reaction_seconds']))
            if plan is None:self._skip_unsafe(e);return
            point=plan['target_s']
            e.update(obstruction_s=point,published_s=g.s,published_speed=g.v,seen_moving=True,braking_notice=plan)
            # Do not retroactively revoke an accepted approach when a surprise
            # obstacle paints a nearby previously permissive signal red. Only
            # this event's overlay is exempt; the obstacle is still protected.
            e['approach_authority']={}
            controller=g._signal_controller
            gate=next((o for o in reversed(controller.main) if o['s']<=point),None)
            if gate and gate['s']>g.s and g.safety.enabled:
                previous=next(o for o in controller.evaluate(g,all_objects=True) if o['id']==gate['id'])
                from safety_patterns import SafetyPatterns
                patterns=g.safety.patterns or SafetyPatterns(g.route,g.train,g.safety.config)
                allowed=patterns.allowed(g.s,dict(s=gate['s'],speed=0))
                response_allowed=patterns.allowed(plan['response_end_s'],dict(s=gate['s'],speed=0))
                previous_aspect=previous.get('protection_aspect',previous['aspect'])
                if previous_aspect not in ('red','off') and (g.v*3.6+5>allowed or plan['response_speed_kmh']+5>response_allowed or gate['s']<=plan['response_end_s']+g.safety.config['stop_margin_m']):
                    e['approach_authority'][gate['id']]=previous_aspect
                else:e['protection_gate_id']=gate['id']
            message=f"軌道異物阻塞！前方 {point-g.s:.0f} m（{chainage(self.original(point))}），請立即制動，必須在異物前完全停車"
        e.update(status='active',started_at=g.t,notified=True);self.revision+=1;self._notify(e,'started',message)
        if kind in SPEED_KINDS:
            incident_timing.preview_speed(g,e)
            g.prediction_planner.request()
        elif kind=='temporary_hold' and not was_stop:
            g.prediction_planner.request('stop',index,0.)
        elif kind in STATION_KINDS and g.prediction_planner.busy:
            g.prediction_planner.request()
        if kind in ('skip_stop','temporary_hold') and g.environment.preparations:g.environment.preparations.schedule()

    def obstruction_position(self,start,speed,reaction,train=None):
        plan=self.braking_plan(start,speed,0,reaction,train=train)
        return plan['target_s'] if plan else None

    def _complete(self,e,message=None):
        e.update(status='completed',completed_at=self.game.t);self.last_finished=self.game.t;self.revision+=1
        self._notify(e,'completed',message or e['name']+' 已解除')
        if e['kind'] in SPEED_KINDS:
            if self.game.s<e['start_s']:
                incident_timing.withdraw(self.game,e)
                # A cancelled cap may have masked a second, looser cap.
                pending=[r for r in self.speed_limits() if self.game.s<r['start_s']]
                for r in pending:
                    incident_timing.withdraw(self.game,r)
                    r['schedule_booked']=False
                for i,r in enumerate(pending):
                    incident_timing.preview_speed(self.game,r,pending[i+1:])
            e['schedule_booked']=True
            self.game.prediction_planner.request()

    def speed_limits(self):
        return [e for e in self.records if e['kind'] in SPEED_KINDS and e['status']=='active']

    def dense_fog_at(self,s):
        return any(e['kind']=='dense_fog' and e['status']=='active' and e['start_s']<=s<e['end_s']
                   for e in self.records)

    def limit_at(self,s,base):
        return min([base]+[e['speed_kmh'] for e in self.speed_limits() if e['start_s']<=s<e['end_s']+self.game.train['length']])

    def signal_overrides(self):
        result={};g=self.game
        for e in self.records:
            if e['status']!='active' or e['kind'] not in SIGNAL_KINDS:continue
            for key in e.get('signal_ids',[e.get('signal_id')]):
                if g.s<self.signals[key]['s'] and key not in e.get('repaired_signal_ids',[]):
                    aspect='off' if e['kind']!='signal_change' else e.get('aspect','yellow')
                    if key not in result or result[key][0]!='off':
                        result[key]=(aspect,e['name'])
        return result

    def obstruction(self):
        return next((dict(id=e['id'],s=e['obstruction_s'],distance=e['obstruction_s']-self.game.s)
                     for e in self.records if e['kind']=='track_obstruction' and e['status']=='active'),None)

    def state(self):
        # Pending choices are private: no random type, station or future script
        # enters driving cards, voice or subtitles until its publication gate.
        rows=[dict(id=e['id'],kind=e['kind'],name=e['name'],message=e.get('message',''),status=e['status'],random=e['random'],
                   hold_seconds=e.get('hold_seconds'),
                   remaining_seconds=(max(0,self.game.release-self.game.t) if self.game.doors and self.game._departure_station and self.runtime_stations.get(e.get('station_id'),{}).get('center')==self.game._departure_station['center'] else e.get('hold_seconds')) if e['kind']=='temporary_hold' and e['status']=='active' else None) for e in self.records if e['notified']]
        records={e['id']:e for e in self.records}
        for row in rows:
            e=records[row['id']]
            if e['status']=='active' and e.get('braking_notice'):
                point=e['start_s'] if e['kind'] in SPEED_KINDS else e['obstruction_s']
                row.update(distance_to_target_m=max(0,point-self.game.s),
                           target_speed_kmh=e['braking_notice']['target_speed_kmh'],
                           reaction_seconds=e['braking_notice']['reaction_seconds'],
                           recommended_brake='B7～B8' if e['kind'] in SPEED_KINDS else 'EB')
            if row['status']=='active' and e['kind'] in FAULT_KINDS and e.get('repair_started_at') is not None:
                row.update(repair_signal_id=e['repair_signal_id'],
                           remaining_seconds=max(0,FAULT_STOP_SECONDS-(self.game.t-e['repair_started_at'])),
                           message=self.signals[e['repair_signal_id']]['name']+' 前已停妥，正在確認並修復號誌')
        return dict(random_enabled=self.config['random_enabled'],probability_percent=self.config['probability_percent'],
                    multi_task=self.config['multi_task'],task_interval_seconds=self.config['task_interval_seconds'],
                    drawn=self.drawn,random_selected=bool(self.random_count),events=rows,
                    score_delta=self.score_delta,obstruction=self.obstruction(),active=[r for r in rows if r['status']=='active'])
