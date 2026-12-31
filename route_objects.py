"""Versioned editor objects; optional protection consumes live signal aspects."""
import bisect
import copy
import math
import uuid

SCHEMA_VERSION = 2
SIGNALS = ('departure', 'entry', 'block', 'shunting', 'distant')
SIGNS = ('speed_limit', 'speed_warning', 'speed_release', 'kilometer', 'hectometer',
         'gradient', 'stop_position', 'whistle', 'station_boundary', 'construction')
ASPECTS = ('red', 'yellow', 'double_yellow', 'green', 'yellow_green', 'white', 'off')

def new_id(prefix):
    return prefix + '_' + uuid.uuid4().hex[:16]

def finite(value, lo, hi):
    if isinstance(value, bool): raise ValueError('物件數值不可為布林值')
    v = float(value)
    if not math.isfinite(v) or not lo <= v <= hi: raise ValueError(f'物件數值需介於 {lo:g}～{hi:g}')
    return v

def identity(rows, prefix, used):
    for row in rows:
        if 'id' not in row: row['id'] = new_id(prefix)
        key = row['id']
        if not isinstance(key, str) or not 1 <= len(key) <= 100 or key in used:
            raise ValueError('物件／區段／車站 ID 無效或重複：' + str(key)[:100])
        used.add(key)

def anchor_at(route, s):
    total = 0
    for i, seg in enumerate(route['segments']):
        end = total + float(seg['length'])
        if s < end or i == len(route['segments']) - 1:
            return dict(segment_id=seg['id'], offset_m=s-total)
        total = end
    return dict(segment_id='', offset_m=s, orphaned=True)

def migrate(data):
    out = copy.deepcopy(data)
    version = out.get('schema_version', 1)
    if isinstance(version, bool) or version not in (1, 2):
        raise ValueError('不支援的路線 schema_version，請使用對應新版程式')
    out.update(schema_version=SCHEMA_VERSION, version='0.5.0.3')
    used = set()
    identity(out.get('segments', []), 'seg', used)
    identity(out.get('stations', []), 'station', used)
    if out.get('start_station'): identity([out['start_station']], 'station', used)
    objects = out.setdefault('objects', [])
    if not isinstance(objects, list) or len(objects) > 20000: raise ValueError('沿線物件最多 20000 筆')
    identity(objects, 'obj', used)
    for obj in objects:
        if obj.get('kind') not in ('signal', 'sign'): raise ValueError('沿線物件類別無效')
        types = SIGNALS if obj['kind'] == 'signal' else SIGNS
        if obj.get('type') not in types: raise ValueError('沿線物件類型無效')
        obj['name'] = str(obj.get('name', obj['type']))[:100]
        obj['s'] = finite(obj.get('s', 0), 0, 1e10)
        for key, default, choices in [('direction','forward',('forward','backward','both')),
                                       ('side','left',('left','right'))]:
            obj.setdefault(key, default)
            if obj[key] not in choices: raise ValueError('物件方向／側別無效')
        obj['height'] = finite(obj.get('height', 3 if obj['kind']=='signal' else 2), .3, 15)
        if obj['kind'] == 'signal':
            obj.setdefault('aspect', 'red'); obj.setdefault('control', 'fixed')
            if obj['aspect'] not in ASPECTS or obj['control'] not in ('fixed','manual','automatic'):
                raise ValueError('號誌燈號／控制方式無效')
        if 'linked_station_id' in obj and (not isinstance(obj['linked_station_id'], str) or len(obj['linked_station_id']) > 100):
            raise ValueError('號誌關聯車站 ID 格式無效')
        if 'value' in obj and obj['value'] not in (None, ''):
            obj['value'] = finite(obj['value'], -10000, 1e7)
        if obj['kind']=='sign' and obj['type'] in ('speed_limit','speed_warning'):
            finite(obj.get('value'), 5, 400)
        if 'anchor' not in obj: obj['anchor'] = anchor_at(out, obj['s'])
        a = obj['anchor']
        if not isinstance(a, dict) or not isinstance(a.get('segment_id'), str): raise ValueError('物件錨點格式無效')
        finite(a.get('offset_m'), -1e10, 1e10)
    from safety_profiles import settings as safety_settings
    safety_settings(out)
    reserved = out.setdefault('event_definitions', [])
    if not isinstance(reserved, list) or len(reserved)>20000: raise ValueError('事件預留資料需為陣列，最多 20000 筆')
    return out

def remap_objects(route, mapping=lambda s:s):
    """Geometry operations remap chainage, then rebuild anchors; object IDs survive."""
    for obj in route.get('objects', []):
        obj['s'] = mapping(obj['s'])
        obj['anchor'] = anchor_at(route, obj['s'])
    for crossover in route.get('track_crossovers', []):
        start = float(crossover.get('s', 0)); end = start + float(crossover.get('length_m', 60))
        crossover['s'] = mapping(start)
        crossover['length_m'] = mapping(end) - crossover['s']
    for row in route.get('track_boundary_overrides', {}).values():
        if not row.get('disabled') and 's' in row:
            start, end = row['s'], row['s']+row['length_m']
            row['s'] = mapping(start)
            row['length_m'] = mapping(end)-row['s']
    for station in route.get('stations', []) + ([route['start_station']] if route.get('start_station') else []):
        for row in (station.get('station_scene') or {}).get('mainline_connections', {}).get('crossover_overrides', {}).values():
            if row.get('disabled') or 's' not in row:
                continue
            start, end = row['s'], row['s']+row['length_m']
            row['s'] = mapping(start)
            row['length_m'] = mapping(end)-row['s']
    for event in route.get('event_definitions',[]):
        if event.get('kind') not in ('temporary_limit','construction','dense_fog','extended_dwell','skip_stop','temporary_hold','signal_change','signal_fault','signal_section_fault','track_obstruction'):continue
        for key in ('start_s','end_s'):
            if key in event:event[key]=mapping(event[key])
        if event.get('trigger',{}).get('type')=='distance':event['trigger']['s']=mapping(event['trigger']['s'])
        event.pop('anchors',None)

def object_issues(route):
    starts = {}; total = 0
    for seg in route['segments']:
        starts[seg['id']] = (total, float(seg['length'])); total += float(seg['length'])
    issues = []; colocated = set()
    station_ids = {st['id'] for st in route.get('stations', [])}
    if route.get('start_station'): station_ids.add(route['start_station']['id'])
    def add(obj, message): issues.append(dict(severity='error', object_id=obj['id'], s=obj['s'], message=message))
    for obj in route.get('objects', []):
        if obj.get('linked_station_id') and obj['linked_station_id'] not in station_ids:
            issues.append(dict(severity='warning',object_id=obj['id'],s=obj['s'],message='號誌關聯車站已刪除，將依位置自動配對'))
        a = obj['anchor']; seg = starts.get(a['segment_id'])
        if not seg or a.get('orphaned'): add(obj, '錨點區段已刪除，請重新指定里程')
        elif not 0 <= a['offset_m'] <= seg[1]+1e-6 or abs(seg[0]+a['offset_m']-obj['s'])>1e-5:
            add(obj, '錨點與里程不符，請重新定位')
        if not 0 <= obj['s'] <= total: add(obj, '物件超出路線範圍')
        key=(obj['kind'],obj['type'],round(obj['s'],3),obj['direction'],obj['side'])
        if key in colocated: issues.append(dict(severity='warning',object_id=obj['id'],s=obj['s'],message='相同位置有重疊的同類物件'))
        colocated.add(key)
    return issues

def service_objects(route, direction, overrides=None):
    overrides = overrides or {}
    total = sum(float(s['length']) for s in route['segments'])
    result = []
    for raw in route.get('objects', []):
        if raw.get('direction','forward') not in (direction,'both'): continue
        obj = copy.deepcopy(raw)
        if direction == 'backward':
            obj['s'] = total - obj['s']; obj['side'] = 'right' if obj['side']=='left' else 'left'
        if obj['id'] in overrides: obj['aspect'] = overrides[obj['id']]
        result.append(obj)
    return sorted(result, key=lambda o:o['s'])

def inspect_route(data, train=None):
    from engine import Route, ReverseRoute, TRAINS
    issues = []
    try:
        normalized = migrate(data); route = Route(normalized, editing=True)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return dict(ok=False, issues=[dict(severity='error',message=str(exc))])
    issues.extend(object_issues(normalized))
    issues.extend(route.height_junctions)
    if not route.stations: issues.append(dict(severity='error',message='尚無停靠站'))
    selected = TRAINS.get(train or 'metro', TRAINS['metro'])
    from environment import planning_train
    try:selected,_=planning_train(route,selected,train or 'metro',conservative=True)
    except ValueError as exc:return dict(ok=False,issues=issues+[dict(severity='error',message=str(exc))])
    from route_gradients import downhill_issues
    directions = ('forward', 'backward') if route.origin else ('forward',)
    for travel in directions:
        view=ReverseRoute(route) if travel=='backward' else route
        forecast,_=planning_train(view,TRAINS.get(train or 'metro', TRAINS['metro']),train or 'metro',conservative=True)
        issues.extend(downhill_issues(view,forecast,directions=(travel,)))
        caps=view.effective_limits(forecast)
        for i in range(1,len(caps)-1):
            seg=view.segments[i]
            drop=min(caps[i-1],caps[i+1])-caps[i]
            if drop>=25 and seg['length']<forecast['length']:
                x=seg['s'] if travel=='forward' else route.length-seg['end']
                issues.append(dict(code='short_speed_dip',severity='warning',s=x,direction=travel,
                    message=('順向' if travel=='forward' else '逆向')+
                    f'短區間限速降至 {caps[i]:g} km/h，長 {seg["length"]:.1f} m，請核對半徑與手動限速'))
    for st in ([route.origin] if route.origin else [])+route.stations:
        if st['platform'] is not None and st['platform'] < selected['length']:
            issues.append(dict(severity='warning',message=st['name']+'：月台短於目前列車',s=st['center']))
        if st['center'] < selected['length']/2 or st['center']+selected['length']/2>route.length:
            issues.append(dict(severity='warning',message=st['name']+'：邊界不足半個車長',s=st['center']))
        if st is not route.origin and st['arrival'] is None:
            issues.append(dict(severity='warning',message=st['name']+'：抵達時刻尚未填寫',s=st['center']))
    for i,(a,b) in enumerate(zip(route.segments,route.segments[1:])):
        delta=(b['h']-route._xy(a,a['length'])[2]+math.pi)%(2*math.pi)-math.pi
        if abs(delta)>math.radians(1): issues.append(dict(severity='warning',message=f'第 {i+2} 段起點非相切',s=b['s']))
    return dict(ok=not any(i['severity']=='error' for i in issues),issues=issues,
                stats=dict(length=route.length,segments=len(route.segments),objects=len(normalized['objects']),schema_version=2,
                           grade_train=selected['name'],grade_directions=list(directions)))
