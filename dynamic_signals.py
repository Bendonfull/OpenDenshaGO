"""Session-only signal indications, also consumed by optional train protection.

Physical and virtual blocks follow the shared service path. Authored signal controls/aspects are never rewritten while driving.
"""
import bisect
import copy
import math
from route_objects import service_objects, ASPECTS, finite
from safety_profiles import warning_sequence
from station_approach import StationApproaches
from operational_events import SPEED_KINDS

MAIN_TYPES = ('entry', 'departure', 'block')
# A softer event restriction must never re-light a faulted/off indication.
ASPECT_RANK = {'green':0, 'white':0, 'yellow_green':1, 'double_yellow':2, 'yellow':3, 'red':4, 'off':5}


def set_signal(game, object_id, aspect=None, seconds=30, reset=False):
    obj = next((o for o in game.route.data.get('objects', []) if o['id']==object_id), None)
    if not obj or obj['kind']!='signal' or obj['control'] not in ('manual','automatic'):
        raise ValueError('僅手動或自動號誌可臨時切換燈號')
    if obj['direction'] not in (game.route.direction, 'both'):
        raise ValueError('此號誌不適用目前方向')
    if not isinstance(reset, bool):
        raise ValueError('恢復指令格式無效')
    if not reset and aspect not in ASPECTS:
        raise ValueError('無效燈號')
    # Validate completely before changing any runtime state.
    duration = finite(seconds, 1, 600) if obj['control']=='automatic' and not reset else None
    if not hasattr(game,'signal_overrides'): game.signal_overrides = {}
    if not hasattr(game,'signal_override_until'): game.signal_override_until = {}
    if reset:
        game.signal_overrides.pop(object_id, None)
        game.signal_override_until.pop(object_id, None)
    else:
        game.signal_overrides[object_id] = aspect
        if duration is not None: game.signal_override_until[object_id] = game.t+duration


def expire_overrides(game):
    until = getattr(game, 'signal_override_until', {})
    overrides = getattr(game, 'signal_overrides', {})
    for key in list(until):
        if game.t >= until[key]:
            until.pop(key)
            overrides.pop(key, None)
    return overrides


class SignalController:
    def __init__(self, game):
        self.route = game.route
        self.objects = service_objects(self.route.data, self.route.direction)
        self.signals = [o for o in self.objects if o['kind']=='signal']
        self.main = [o for o in self.signals if o['type'] in MAIN_TYPES]
        self.main_positions = [o['s'] for o in self.main]
        self.next_boundary = {o['id']: (self.main[i+1]['s'] if i+1<len(self.main) else self.route.length)
                              for i,o in enumerate(self.main)}
        # Resolve canonical stable station IDs to this service's order/chainage.
        source = self.route.data
        ids = {round(float(st['center']),6):st.get('id','') for st in
               ([source['start_station']] if source.get('start_station') else [])+source.get('stations',[])}
        self.stations = []
        for index, st in [(-1,self.route.origin)]+list(enumerate(self.route.stations)):
            if not st: continue
            original = self.route.length-st['center'] if self.route.direction=='backward' else st['center']
            self.stations.append(dict(st, id=ids.get(round(original,6),''), index=index))
        self.stations.sort(key=lambda st:st['center'])
        self.centers = [st['center'] for st in self.stations]
        self.station_ids = {st['id']:st for st in self.stations}
        self.bound = {o['id']:self._station(o) for o in self.signals}
        self.approaches = StationApproaches(self.route, game.train)

    def _rank(self, aspect):
        if aspect=='off':return 1000.
        if aspect=='red':return 999.
        if aspect=='white':return 0.
        return 400.-self.route.safety_config['aspect_speeds'].get(aspect,400.)

    def _station(self, obj):
        linked = self.station_ids.get(obj.get('linked_station_id'))
        if linked: return linked
        key = obj.get('generated', {}).get('key', '') if isinstance(obj.get('generated'),dict) else ''
        if ':station:' in key:
            linked = self.station_ids.get(key.split(':station:',1)[1].rsplit(':',1)[0])
            if linked: return linked
        if not self.stations: return None
        if obj['type'] in ('entry','distant'):
            i = bisect.bisect_left(self.centers,obj['s'])
            return self.stations[i] if i<len(self.stations) else None
        if obj['type']=='departure':
            i = bisect.bisect_right(self.centers,obj['s'])-1
            return self.stations[i] if i>=0 else None
        i = bisect.bisect_left(self.centers,obj['s'])
        near = self.stations[max(0,i-1):min(len(self.stations),i+1)]
        return min(near,key=lambda st:abs(st['center']-obj['s'])) if near else None

    def _live_station(self, obj):
        station = self.bound.get(obj['id'])
        if not station: return None
        index = station['index']
        runtime = self.route.origin if index < 0 else self.route.stations[index]
        # Bindings keep identity/geometry; incident-modified stop flags, dwell
        # and timetable must come from this service's current station object.
        return dict(station, **runtime)

    def _incident_restrictions(self, game, protection_pass=False):
        """Apply display restrictions to existing service-direction heads only.

        Original fixed/manual/automatic control and route JSON stay intact.
        The runtime overlay disappears when the incident completes.
        """
        restrictions = {}; station_events = {}; protection = {}
        incidents = getattr(game, 'incidents', None)
        if not incidents: return restrictions, station_events, protection

        def constrain(obj, aspect, event, explanation):
            previous = restrictions.get(obj['id'])
            if previous is None or self._rank(aspect) > self._rank(previous[0]):
                restrictions[obj['id']] = (aspect, explanation, event['name'])
            if not (event['kind']=='track_obstruction' and obj['id'] in event.get('approach_authority',{})):
                previous=protection.get(obj['id'])
                if previous is None or self._rank(aspect)>self._rank(previous):protection[obj['id']]=aspect

        for event in incidents.records:
            if event['status'] != 'active': continue
            kind = event['kind']
            if kind in SPEED_KINDS:
                if protection_pass:continue
                # The last head at/before the entrance protects that block;
                # heads physically inside the restriction also show caution.
                index = bisect.bisect_right(self.main_positions, event['start_s']) - 1
                lo = max(0, index)
                hi = bisect.bisect_right(self.main_positions, event['end_s'])
                for obj in self.main[lo:hi]:
                    constrain(obj, 'yellow', event,
                              f"{event['name']}，前方／所在區間限速 {event['speed_kmh']:g} km/h；保安依實際慢行起點制動")
            elif kind == 'track_obstruction':
                if protection_pass:continue
                index = bisect.bisect_right(self.main_positions, event['obstruction_s']) - 1
                if index >= 0:
                    constrain(self.main[index], 'red', event, event['name']+'，前方軌道異物尚未解除，保持停止指示')
            elif kind in ('extended_dwell', 'skip_stop', 'temporary_hold'):
                target = incidents.runtime_stations.get(event['station_id'])
                if not target: continue
                for obj in self.signals:
                    station = self._live_station(obj)
                    if not station or abs(station['center']-target['center']) > .001: continue
                    if kind in ('extended_dwell','temporary_hold') and obj['type'] == 'departure':
                        constrain(obj, 'red', event, target['name']+' 延長停留，待停留完畢並關門後開放')
                    elif kind == 'skip_stop' and obj['type'] in ('entry', 'departure', 'distant'):
                        station_events[obj['id']] = target['name']+' 臨時不停靠'
        return restrictions, station_events, protection

    def _context(self, game):
        a = self.route.point(max(0.,game.s-.5))
        b = self.route.point(min(self.route.length,game.s+.5))
        grade = self.route.grade_between(a['s'], b['s'])
        decel = max(.1,game.train['brake']*.75+.012+9.81*grade)
        brake = game.v*game.v/(2*decel)+game.v*1.5+game.train['length']+50
        horizon = max(300.,min(10000.,brake))
        target = next((st for st in self.route.stations[game.index:] if st['stop_enabled']),None)
        return horizon,target

    def _base(self, obj, game, horizon, target, protection=False):
        st = self._live_station(obj)
        if game.failure: return 'red','行車中止，保持停止指示'
        if game.emergency and not protection: return 'red','緊急制動中，暫時停止指示'
        if obj['type']=='shunting':
            if game.reverse and not game.doors and game.v*3.6<=5.01:
                return 'white','倒車微調，低速目視調車示意'
            return 'red','未啟用倒車微調，調車號誌保持停止'
        # A passed main signal protects the occupied section until the train's
        # rear has cleared the following boundary, not merely this signal pole.
        if obj['type'] in MAIN_TYPES and obj['s']<=game.s and game.s-game.train['length']<self.next_boundary[obj['id']]:
            return 'red','列車仍佔用前方區段，待車尾通過下一界點後恢復'
        if obj['type']=='departure' and st:
            name = st['name']
            if st['stop_enabled'] and st['index']>=game.index:
                return 'red',name+' 尚未完成停靠'
            current = getattr(game,'_departure_station',None)
            same = current and abs(current['center']-st['center'])<.01
            if same and (game.done or game.doors or game.t<game.release):
                return 'red',name+(' 為本班次終點' if game.done else ' 車門開啟／停留時間未滿')
            return 'green',name+(' 為過站，允許繼續行駛' if not st['stop_enabled'] else ' 已完成停靠及關門，可發車')
        index = self._approach_index(obj, game, target)
        if index is not None:
            aspect, plan = self.approaches.aspect(index, obj['s'])
            if aspect != 'green':
                estimate="本車型可達至少" if plan.get("peak_lower_bound") else "本車型估計最高"
                return aspect,(f"{plan['station']} 進站分級減速，站間可用 {plan['available_m']:.0f} m，"
                               f"{estimate} {plan['peak_kmh']:.0f} km/h，燈號 {self.route.safety_config['aspect_speeds'][aspect]:g} km/h")
        return 'green','前方無本班次停靠或佔用限制'

    def _approach_index(self, obj, game, target):
        if obj['type'] in ('entry', 'distant'):
            st = self._live_station(obj)
            if st and st['stop_enabled'] and st['index'] >= game.index:
                return st['index']
        elif obj['type']=='block' and target:
            return next((i for i in range(game.index,len(self.route.stations))
                         if self.route.stations[i] is target), None)
        return None

    def routine_station(self, obj, game, target, aspect):
        """Routine station warnings use distance plans, not signal-count propagation.

        Authored red lamps, faults, overrides and incident warnings retain their
        existing propagation. Emergency display red is never a routine stop.
        """
        if obj['control']!='automatic' or aspect=='green' or game.failure or game.emergency:
            return None
        st = self._live_station(obj)
        if obj['type']=='departure' and st and st['stop_enabled'] and st['index']>=game.index:
            return st['index']
        return self._approach_index(obj,game,target)

    def evaluate(self, game, all_objects=False, _protection_pass=False):
        # Warning lamps for a speed event must not introduce an earlier hard
        # ATC code than its physical speed target. Calculate that independent
        # authority including all genuine red/off/override restrictions.
        protection_states=None
        active_events=[e for e in getattr(getattr(game,'incidents',None),'records',[]) if e['status']=='active']
        stop_gates={e['protection_gate_id'] for e in active_events if e.get('protection_gate_id')}
        if not _protection_pass and any(e['kind'] in SPEED_KINDS+('track_obstruction',) for e in active_events):
            protection_states={o['id']:o.get('protection_aspect',o['aspect']) for o in self.evaluate(game,all_objects=True,_protection_pass=True)}
        overrides = expire_overrides(game)
        horizon,target = self._context(game)
        states = {}
        incident_overrides=game.incidents.signal_overrides() if hasattr(game,'incidents') else {}
        restrictions, station_events, protection = self._incident_restrictions(game,_protection_pass)
        authority_aspects={}
        issued_aspects={}
        for event in getattr(game.incidents,'records',[]) if hasattr(game,'incidents') else []:
            if event['status']!='active':continue
            for key,aspect in event.get('approach_authority',{}).items():
                if key not in issued_aspects or self._rank(aspect)>self._rank(issued_aspects[key]):issued_aspects[key]=aspect
        warning=warning_sequence(self.route.safety_config)
        causes = {}
        routine = {}
        traffic=getattr(game,'world',None)
        def initial(obj):
            key = obj['id']
            if key in incident_overrides:
                aspect,name = incident_overrides[key]
                reason,source = name+('（保安防護）' if self.route.safety_config['system']!='off' else '（僅顯示）'),'incident'
                causes[key] = name
            elif key in overrides:
                aspect,reason,source = overrides[key],'本班次臨時手動覆寫','override'
            elif obj['control'] != 'automatic':
                aspect,reason,source = obj['aspect'],'固定初始燈號' if obj['control']=='fixed' else '手動控制，沿用初始燈號',obj['control']
            else:
                aspect,reason = self._base(obj,game,horizon,target)
                source = 'automatic'
            authority_aspects[key]=self._base(obj,game,horizon,target,protection=True)[0] if source=='automatic' and game.emergency else aspect
            issued=issued_aspects.get(key)
            if issued and self._rank(issued)>self._rank(authority_aspects[key]):authority_aspects[key]=issued
            if key in protection and self._rank(protection[key])>self._rank(authority_aspects[key]):authority_aspects[key]=protection[key]
            if key in restrictions:
                required, explanation, name = restrictions[key]
                if self._rank(required) > self._rank(aspect): aspect = required
                reason += '；'+explanation
                source = 'incident'
                causes[key] = name
            if key in station_events and obj['control'] == 'automatic':
                reason = station_events[key]+'；'+reason
                source = 'incident'; causes[key] = station_events[key]
            # Route locks retain the full authored warning cascade. Train
            # occupancy is overlaid after the independent signal chain below.
            lock=traffic.rows.get('進路鎖定') if traffic else None
            owner='進路鎖定' if lock and lock[0]<=obj['s']<=lock[1] and obj['type'] in MAIN_TYPES else None
            if owner:
                if aspect!='off':aspect='red'
                authority_aspects[key]=aspect
                reason,source=owner+' 占用前方閉塞，待車尾出清','traffic'
            return aspect,reason,source
        # Work backwards so warnings can reflect the live indication of the
        # following signal, including temporary overrides and authored red lamps.
        next_main = None
        for obj in reversed(self.main):
            aspect,reason,source = initial(obj)
            station = self.routine_station(obj,game,target,aspect) if source=='automatic' else None
            if next_main and obj['id'] not in incident_overrides and (source in ('automatic','incident') or states[next_main['id']][2] in ('incident','traffic')):
                next_aspect,next_reason,next_source = states[next_main['id']]
                if routine.get(next_main['id']) is None and next_aspect in warning and self._rank(warning[next_aspect])>self._rank(aspect):
                    aspect = warning[next_aspect]
                    station = None
                    reason = '前方 '+next_main['name']+' 為 '+{'red':'紅燈','yellow':'黃燈','double_yellow':'雙黃燈','yellow_green':'黃綠燈','off':'熄燈'}[next_aspect]
                    if next_source=='traffic':source='traffic'
                    if next_source == 'incident':
                        source = 'incident'; causes[obj['id']] = causes.get(next_main['id'],'臨時事件')
                        reason += '（'+causes[obj['id']]+'）'
                    elif source == 'incident':
                        reason += '（'+causes.get(obj['id'],'臨時事件')+'）'
            states[obj['id']] = (aspect,reason,source)
            routine[obj['id']] = station
            next_main = obj
        # A 7.25 km gap between two drawn heads can contain 19 virtual
        # blocks. Count real block boundaries for following indications;
        # do not throw a yellow aspect back the entire drawing interval.
        if traffic and traffic.rows:
            for obj in self.main:
                key=obj['id']
                owner=traffic.occupied(obj['s'])
                warning_info=traffic.approach_lamps.get(obj['s'])
                if not owner and not warning_info:continue
                if owner:
                    lamp='red'
                    reason=owner+' 占用前方閉塞，待車尾出清'
                else:
                    owner,blocks=warning_info
                    lamp=traffic.aspect(blocks+1,self.route.safety_config)
                    reason=f'前車 {owner} 占用閉塞，前方 {blocks} 個閉塞區間'
                if self._rank(lamp)>self._rank(authority_aspects[key]):
                    authority_aspects[key]=lamp
                if self._rank(lamp)>self._rank(states[key][0]):
                    states[key]=(lamp,reason,'traffic')
                    routine[key]=None
        for obj in self.signals:
            if obj['id'] in states: continue
            aspect,reason,source = initial(obj)
            if obj['type']=='distant' and obj['id'] not in incident_overrides:
                index = bisect.bisect_right(self.main_positions,obj['s'])
                if index<len(self.main):
                    following = self.main[index]
                    ahead,_,ahead_source = states[following['id']]
                    caution = warning.get(ahead,'green')
                    if routine.get(following['id']) is None and (source in ('automatic','incident') or ahead_source in ('incident','traffic')) and self._rank(caution) > self._rank(aspect):
                        aspect = caution
                        reason = '預告前方 '+following['name']+' 的即時燈號'
                        if ahead_source == 'incident':
                            source = 'incident';causes[obj['id']] = causes.get(following['id'],'臨時事件')
                            reason += '（'+causes[obj['id']]+'）'
            states[obj['id']] = (aspect,reason,source)
        result = []
        # Preserve the original bounded rendering window; all signal logic is
        # calculated before clipping so distant warnings see out-of-view signals.
        for obj in self.objects:
            if all_objects and obj['kind']!='signal':continue
            if not all_objects and not game.s-50<=obj['s']<=game.s+5000: continue
            item = copy.deepcopy(obj)
            if obj['type']=='speed_release' and not 0 < (obj.get('value') or 0) <= 400:
                # Old manual boards may have no numeric value. Chainage is
                # already oriented for this service, including after reversal.
                item['value'] = self.route.speed_limit(obj['s'] + 1e-8, game.train)
            if obj['kind']=='signal':
                aspect,reason,source = states[obj['id']]
                item.update(aspect=aspect,initial_aspect=obj['aspect'],aspect_reason=reason,aspect_source=source)
                if obj['id'] in restrictions or game.emergency and source=='automatic':
                    # A surprise obstacle can display red inside the already
                    # accepted approach. The obstacle itself remains a zero target;
                    # independent authored red/off/fault indications still apply.
                    item['protection_aspect']=authority_aspects[obj['id']]
                if protection_states is not None:item['protection_aspect']=protection_states[obj['id']]
                if not _protection_pass and obj['id'] in stop_gates and self._rank('red')>self._rank(item.get('protection_aspect',item['aspect'])):item['protection_aspect']='red'
                st = self.bound.get(obj['id'])
                if st: item['station_name'] = st['name']
                until = getattr(game,'signal_override_until',{}).get(obj['id'])
                if source=='override' and until is not None: item['override_remaining'] = max(0.,until-game.t)
            result.append(item)
            if not all_objects and len(result)>=300: break
        return result
