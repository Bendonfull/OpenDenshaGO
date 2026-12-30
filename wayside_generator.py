"""Editable wayside placement using shared train/track station approach plans."""
import bisect
import copy
import math
from engine import Route, ReverseRoute, TRAINS, platform_length
from route_objects import migrate, new_id
from safety_profiles import resolved_settings
from station_approach import StationApproaches
from environment import planning_train

GENERATOR = 'wayside-v1'
MAX_OBJECTS = 20000


def _view(source, direction):
    if direction == 'forward':
        return source
    # Geometry-only reversed view: unfinished workshops need no service terminals.
    view = ReverseRoute.__new__(ReverseRoute)
    view.__dict__.update(source.__dict__)
    view.source = source
    view.direction = 'backward'
    view._speed_cache = {}
    view.segments = [dict(seg, s=source.length-seg['end'], end=source.length-seg['s'],
                          radius=-seg['radius']) for seg in reversed(source.segments)]
    view.ends = [seg['end'] for seg in view.segments]
    return view


class BrakeGrid:
    """Integrate 75% service braking backwards, including exact height corners."""
    def __init__(self, route, train):
        step = max(25., route.length / 100000)
        xs = {0., route.length}
        xs.update(min(route.length, i*step) for i in range(1, math.ceil(route.length/step)))
        xs.update(s for s, _ in route.ground)
        for seg in route.segments:
            xs.update((seg['s'], seg['end']))
            xs.update(seg['s']+t*seg['length'] for t, _ in seg.get('height_points', []))
        self.xs = sorted(x for x in xs if 0 <= x <= route.length)
        self.zs = [route.height_change(0, x) for x in self.xs]
        self.brake = train['brake'] * .75 + .012
        self.length = route.length
        self.short = 0

    def start(self, target, incoming, outgoing=0., backward=False):
        """Return service-oriented warning position; allow adverse grade energy."""
        v, endv = incoming/3.6, outgoing/3.6
        energy = max(0., (v*v-endv*endv)/2) * 1.15
        # Work on forward chainage; reverse braking walks towards increasing s.
        x = self.length-target if backward else target
        last_z = self._z(x)
        while energy > 1e-8:
            index = (bisect.bisect_right(self.xs, x+1e-8) if backward else
                     bisect.bisect_left(self.xs, x-1e-8)-1)
            if not 0 <= index < len(self.xs):
                self.short += 1
                return 0.
            nxt, z = self.xs[index], self.zs[index]
            dx = abs(x-nxt)
            # Walking backwards: last_z-z is the height gain when moving forward.
            work = self.brake*math.hypot(dx, last_z-z) + 9.81*(last_z-z)
            if work > 0 and work >= energy:
                x += (nxt-x)*energy/work
                break
            energy -= work
            x, last_z = nxt, z
        position = self.length-x if backward else x
        reserve = v*1.5+10.
        if position < reserve:
            self.short += 1
        return max(0., position-reserve)

    def _z(self, x):
        i = max(0, min(len(self.xs)-2, bisect.bisect_right(self.xs, x)-1))
        t = (x-self.xs[i])/(self.xs[i+1]-self.xs[i])
        return self.zs[i]+t*(self.zs[i+1]-self.zs[i])


def generate_objects(data, train_id='metro', options=None):
    if not isinstance(train_id, str) or train_id not in TRAINS:
        raise ValueError('請選擇有效的配置車型')
    if options is None:
        options = {}
    if not isinstance(options, dict):
        raise ValueError('自動配置設定格式無效')
    direction = options.get('direction', 'both')
    mode = options.get('mode', 'refresh')
    side = options.get('side', 'left')  # relative to the direction of travel
    if direction not in ('forward', 'backward', 'both') or mode not in ('refresh', 'append') or side not in ('left', 'right'):
        raise ValueError('配置方向、側別或更新方式無效')
    flags = {key:options.get(key, True) for key in ('signals', 'speed_signs', 'station_signs', 'kilometers')}
    if any(type(v) is not bool for v in flags.values()) or not any(flags.values()):
        raise ValueError('請至少選擇一種配置項目')
    raw_spacing = options.get('block_spacing_m')
    if raw_spacing in (None, ''):
        spacing = None
    else:
        if isinstance(raw_spacing, bool):
            raise ValueError('閉塞間距需為 100～100000 m')
        spacing = float(raw_spacing)
        if not math.isfinite(spacing) or not 100 <= spacing <= 100000:
            raise ValueError('閉塞間距需為 100～100000 m')
    out = migrate(data)
    route = Route(out, editing=True)
    train,_ = planning_train(route,TRAINS[train_id],train_id)
    train=dict(train)
    if '_dynamics_plan' in train:train['brake']=min(t['brake'] for t in train['_dynamics_plan']['trains'])
    grid = BrakeGrid(route, train)
    design_speed = min(train['vmax'], route.global_limit)
    v = design_speed/3.6
    recommended = math.ceil((v*v/(2*(train['brake']*.75+.012))*1.15+v*1.5+train['length']+30)/50)*50
    spacing = spacing or max(100., recommended)
    settings = dict(train_id=train_id, direction=direction, mode=mode, side=side,
                    block_spacing_m=None if raw_spacing in (None, '') else spacing, **flags)
    old = out['objects']
    def automatic(obj):
        source = obj.get('generated')
        return isinstance(source, dict) and source.get('generator') == GENERATOR
    # Only replace untouched objects for the directions/categories in this run.
    directions = ('forward', 'backward') if direction == 'both' else (direction,)
    def category(obj):
        return ('signals' if obj['kind']=='signal' else 'kilometers' if obj['type']=='kilometer'
                else 'speed_signs' if obj['type'] in ('speed_limit','speed_warning','speed_release') else 'station_signs')
    def replaceable(obj):
        selected_direction = obj['direction'] in directions or obj['direction']=='both' and flags['kilometers']
        return (mode=='refresh' and automatic(obj) and not obj['generated'].get('edited')
                and selected_direction and flags[category(obj)])
    retained = [o for o in old if not replaceable(o)]
    previous = {o['generated'].get('key'):o for o in old if automatic(o)}
    keys = {o['generated'].get('key') for o in retained if automatic(o)}
    occupied = set()
    for obj in retained:
        for d in directions:
            if obj['direction'] in (d, 'both'):
                occupied.add((obj['kind'], obj['type'], d, round(obj['s'], 1)))
    generated = []
    starts = [seg['s'] for seg in route.segments]
    omitted = 0
    approach_summaries=[];merged_stages=0;progressive_signals=0
    def add(kind, typ, s, d, name, key, value=None):
        nonlocal omitted
        if not 0 <= s <= route.length:
            omitted += 1
            return
        if typ not in ('speed_limit', 'speed_release'):
            s = max(0., min(route.length, round(s, 6)))
        key = f'{d}:{key}'
        ds = directions if d=='both' else (d,)
        collision = any((kind,typ,dd,round(s,1)) in occupied for dd in ds)
        if key in keys or collision:
            return
        if len(retained)+len(generated) >= MAX_OBJECTS:
            raise ValueError('配置結果超過 20000 個沿線物件；請增加閉塞間距或關閉公里標後重試')
        index = max(0, bisect.bisect_right(starts, s)-1)
        obj = dict(id=previous[key]['id'] if key in previous else new_id('obj'),
                   kind=kind, type=typ, name=name[:100], s=s, direction=d,
                   side=('right' if side=='left' else 'left') if d=='backward' else side,
                   height=3 if kind=='signal' else 2,
                   anchor=dict(segment_id=out['segments'][index]['id'], offset_m=s-starts[index]),
                   generated=dict(generator=GENERATOR, key=key, train_id=train_id, edited=False))
        if kind=='signal':
            obj.update(aspect='green', control='automatic')
        if value is not None:
            obj['value'] = value
        if kind=='signal' and ':station:' in key:
            obj['linked_station_id'] = key.split(':station:',1)[1].rsplit(':',1)[0]
        generated.append(obj)
        keys.add(key)
        for dd in ds:
            occupied.add((kind,typ,dd,round(s,1)))

    stations = sorted(([out['start_station']] if out.get('start_station') else [])+out.get('stations', []), key=lambda s:float(s['center']))
    for d in directions:
        backward = d=='backward'
        label = '逆向' if backward else '順向'
        view = copy.copy(_view(route, d))
        def canonical(x):
            return route.length-x if backward else x
        platforms, station_signal_positions = [], []
        ordered = list(reversed(stations)) if backward else stations
        oriented=[dict(st,center=canonical(float(st['center'])),stop_enabled=st.get('stop_enabled') is not False) for st in ordered]
        view.origin=oriented[0] if oriented else None
        view.stations=oriented[1:]
        view.safety_config=resolved_settings(out,train)
        oriented_train,_=planning_train(view,TRAINS[train_id],train_id)
        plans = {}
        if flags['signals']:
            approaches=StationApproaches(view,oriented_train)
            plans={st['id']:approaches.for_station(i) for i,st in enumerate(view.stations) if st['stop_enabled']}
        for st in ordered:
            center = route.length-float(st['center']) if backward else float(st['center'])
            length = platform_length(st, train, route)
            lo, hi = center-length/2, center+length/2
            platforms.append((lo-30, hi+30))
            name, key = st.get('name','車站'), st['id']
            if flags['station_signs']:
                add('sign','station_boundary',canonical(lo),d,f'{label} {name} 站界',f'station:{key}:boundary')
                if st.get('stop_enabled') is not False:
                    add('sign','stop_position',canonical(center+train['length']/2),d,
                        f'{label} {name} 停車位置・{train["cars"]}節',f'station:{key}:stop',train['cars'])
            if flags['signals']:
                entry = lo-max(30., train['length']*.25)
                departure = hi+15.
                for typ, pos, text in [('entry',entry,'進站'),('departure',departure,'出發')]:
                    add('signal',typ,canonical(pos),d,f'{label} {name} {text}',f'station:{key}:{typ}')
                    if 0 <= pos <= route.length:
                        station_signal_positions.append(pos)
                plan=plans.get(key)
                if entry > 30 and plan:
                    warning=max(plan['previous_stop_s']+30,plan['stages'][0]['s']-max(50,plan['peak_kmh']/3.6*1.5))
                    if entry-warning >= 30:
                        add('signal','distant',canonical(warning),d,f'{label} {name} 預告',f'station:{key}:distant')
                        station_signal_positions.append(warning)
        if flags['signals']:
            # Add dedicated stage heads before the entry pole, constrained to
            # the actual station leg and clear of platforms/other station heads.
            for st in ordered:
                plan=plans.get(st['id'])
                if not plan:continue
                summary=dict(plan,direction=d,station_id=st['id'],placed=0)
                for stage in plan['stages']:
                    pos=stage['s']
                    near=any(abs(pos-p)<40 for p in station_signal_positions)
                    in_platform=any(lo<=pos<=hi for lo,hi in platforms)
                    if pos<plan['previous_stop_s']+30 or near or in_platform:
                        merged_stages+=1;continue
                    old_count=len(generated)
                    add('signal','block',canonical(pos),d,f'{label} {st.get("name","車站")} 減速 {stage["speed_kmh"]:g}',
                        f'station:{st["id"]}:approach_{stage["aspect"]}')
                    if len(generated)>old_count:
                        progressive_signals+=1;summary['placed']+=1
                    station_signal_positions.append(pos)
                if len(approach_summaries)<200:approach_summaries.append(summary)
        if flags['signals']:
            # Station signals take priority; keep block signals outside platforms.
            platforms.sort()
            platform_starts = [lo for lo,hi in platforms]
            platform_ends = []
            for lo,hi in platforms:
                platform_ends.append(max(hi, platform_ends[-1] if platform_ends else hi))
            station_signal_positions.sort()
            x = spacing
            while x < route.length-20:
                pi = bisect.bisect_right(platform_starts,x)-1
                in_platform = pi >= 0 and x <= platform_ends[pi]
                si = bisect.bisect_left(station_signal_positions,x)
                nearby = station_signal_positions[max(0,si-1):si+1]
                if not in_platform and not any(abs(x-p)<40 for p in nearby):
                    add('signal','block',canonical(x),d,f'{label} 閉塞 {x/1000:.2f} km',f'block:{x:.3f}')
                x += spacing
                if x/spacing > MAX_OBJECTS:
                    raise ValueError('閉塞數量過多；請增加閉塞間距後重試')
        if flags['speed_signs']:
            incoming = view.permanent_train_speed_limit(0,train)
            add('sign','speed_limit',canonical(0),d,f'{label} 初始限速 {incoming:g}', 'speed:initial', incoming)
            for event in view.permanent_speed_events(train):
                pos, limit = event['s'], event['limit']
                key = f'speed:{pos:.6f}'
                position = canonical(pos)
                if event['release']:
                    add('sign','speed_release',position,d,f'{label} 提速至 {limit:g}',key+':release',limit)
                else:
                    # Reversing chainage can round a boundary to the preceding segment.
                    boundary = bisect.bisect_left(starts, position-1e-8)
                    if boundary < len(starts) and abs(starts[boundary]-position) < 1e-8:
                        position = starts[boundary]
                    add('sign','speed_limit',position,d,f'{label} 限速 {limit:g}',key+':limit',limit)
                    warning = grid.start(pos, incoming, limit, backward)
                    if pos-warning >= 1:
                        add('sign','speed_warning',canonical(warning),d,f'{label} 前方限速 {limit:g}',key+':warning',limit)
                incoming = limit
    if flags['kilometers']:
        for km in range(1, math.floor(route.length/1000)+1):
            add('sign','kilometer',km*1000,'both',f'{km} km 公里標',f'km:{km}',km)
    out['objects'] = retained+generated
    out['auto_object_settings'] = settings
    warnings = list(dict.fromkeys(route.warnings))
    if grid.short:
        warnings.append(f'{grid.short} 個預告點所需距離超出路線起點，已置於起點；請檢查可視距離或延長路線。')
    if omitted:
        warnings.append(f'{omitted} 個站界、停車線或號誌超出路線邊界，已略過；請檢查月台位置與車長。')
    if spacing < recommended and flags['signals']:
        warnings.append('自訂閉塞間距小於依本車型估算的建議值；請檢查配置。')
    if merged_stages:
        warnings.append(f'{merged_stages} 個進站減速級別因站距、月台或鄰近號誌而合併；保留進站號誌與停車防護，未將減速點移入前一站。')
    return dict(route=out, stats=dict(generated=len(generated), preserved=len(retained),
                removed=len(old)-len(retained), signals=sum(o['kind']=='signal' for o in generated),
                signs=sum(o['kind']=='sign' for o in generated), block_spacing_m=spacing,
                recommended_spacing_m=recommended, train_name=train['name'], train_length_m=train['length'],
                progressive_signals=progressive_signals,merged_approach_stages=merged_stages,station_approaches=approach_summaries),
                warnings=warnings)
