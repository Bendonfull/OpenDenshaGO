"""Optional game weather and passenger physics. No real vehicle certification data.

Legacy acceleration values describe reference load. Force (kN) / mass (tonnes)
gives m/s²; available wheel force is bounded by mu * normal load. All consumers
receive the same resolved train view. Canonical route/train dictionaries stay intact.
"""
import bisect
import copy
import math
import random
from track_environment import exposure_profile
from visibility import (settings as visibility_settings, variation, PRESETS as VISIBILITY_PRESETS,
                        DENSE_FOG_VISIBILITY_M)

WEATHER = {
    'clear': dict(name='晴天', mu=.25, visibility_m=5000, rain=0),
    'cloudy': dict(name='陰天', mu=.23, visibility_m=3500, rain=0),
    'light_rain': dict(name='小雨', mu=.14, visibility_m=1600, rain=.35),
    'heavy_rain': dict(name='大雨', mu=.08, visibility_m=650, rain=1),
    'fog': dict(name='濃霧', mu=.12, visibility_m=180, rain=0),
}
ADHESION = {'normal': 1., 'reduced': .7, 'low': .4}
PERIODS = ('normal', 'peak', 'offpeak')
VEHICLE_RANGES = {
    'empty_mass_t': (1, 3000), 'reference_mass_t': (1, 4000),
    'passenger_capacity': (1, 20000), 'max_passengers': (1, 40000),
    'passenger_mass_kg': (30, 150), 'traction_force_kn': (1, 20000),
    'braking_force_kn': (1, 20000), 'emergency_force_kn': (1, 30000),
    'doors_per_side': (1, 100), 'flow_per_door': (.1, 5),
}


def finite(value, lo, hi, label):
    if isinstance(value, bool):
        raise ValueError(label+'不可為布林值')
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(label+'必須為數字') from None
    if not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f'{label}需介於 {lo:g}～{hi:g}')
    return value


def integer(value, lo, hi, label):
    value = finite(value, lo, hi, label)
    if value != int(value):
        raise ValueError(label+'必須為整數')
    return int(value)


def passenger_ranges(raw):
    if not isinstance(raw,dict):raise ValueError('上下客範圍必須為物件')
    out={}
    for period,row in raw.items():
        if period not in PERIODS or not isinstance(row,dict):raise ValueError('上下客時段設定無效')
        out[period]={}
        for action,value in row.items():
            if action not in ('boarding','alighting') or not isinstance(value,dict):raise ValueError('上下客範圍格式無效')
            unit=value.get('unit','count')
            if unit not in ('count','percent'):raise ValueError('上下客單位必須為人數或比例')
            upper=40000 if unit=='count' else 200 if action=='boarding' else 100
            parse=integer if unit=='count' else finite
            lo=parse(value.get('min'),0,upper,'上下客 MIN')
            hi=parse(value.get('max'),0,upper,'上下客 MAX')
            if lo>hi:raise ValueError('上下客 MIN 不得大於 MAX')
            if unit=='percent' and any(abs(v*100-round(v*100))>1e-6 for v in (lo,hi)):
                raise ValueError('上下客比例最多兩位小數（0.01%）')
            out[period][action]=dict(unit=unit,min=lo,max=hi)
    return out


def initial_settings(raw):
    if not isinstance(raw,dict):raise ValueError('初始載客量設定必須為物件')
    mode,unit=raw.get('mode','fixed'),raw.get('unit','percent')
    if mode not in ('fixed','range') or unit not in ('count','percent'):raise ValueError('初始載客量模式／單位無效')
    parse=integer if unit=='count' else finite
    upper=40000 if unit=='count' else 200
    keys=('value',) if mode=='fixed' else ('min','max')
    values={k:parse(raw.get(k),0,upper,'初始載客量 '+k.upper()) for k in keys}
    if mode=='range' and values['min']>values['max']:raise ValueError('初始載客量 MIN 不得大於 MAX')
    if unit=='percent' and any(abs(v*100-round(v*100))>1e-6 for v in values.values()):raise ValueError('初始載客比例最多兩位小數（0.01%）')
    return dict(mode=mode,unit=unit,**values)


def passengers_enabled(config):
    return config['enabled'] and config['passengers'].get('enabled',True)


def planning_weather(config,weather=None,elapsed=0.):
    choices=[weather or config['weather']]+[r['weather'] for r in config['weather_changes'] if r['at']>=elapsed]
    if config['weather_random']['enabled']:choices.extend(k for k,v in config['weather_random']['weights'].items() if v>0)
    return min(choices,key=lambda w:WEATHER[w]['mu'])


def random_weather_settings(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get('enabled',False),bool):raise ValueError('隨機天氣設定無效')
    lo=finite(raw.get('min_seconds',180),1,86400,'天氣間隔 MIN')
    hi=finite(raw.get('max_seconds',600),1,86400,'天氣間隔 MAX')
    if lo>hi:raise ValueError('天氣間隔 MIN 不得大於 MAX')
    weights=raw.get('weights',{})
    if not isinstance(weights,dict) or any(k not in WEATHER for k in weights):raise ValueError('隨機天氣權重無效')
    weights={k:finite(weights.get(k,1),0,10000,'天氣權重') for k in WEATHER}
    if raw.get('enabled',False) and not any(weights.values()):raise ValueError('隨機天氣至少需一種正權重天氣')
    return dict(enabled=raw.get('enabled',False),min_seconds=lo,max_seconds=hi,weights=weights)


def station_settings(raw):
    raw = raw.get('passengers', {})
    if not isinstance(raw, dict):
        raise ValueError('車站乘客設定格式無效')
    out = {}
    for key in ('boarding', 'alighting'):
        if raw.get(key) not in (None, ''):
            out[key] = integer(raw[key], 0, 40000, '車站上下客人數')
    if raw.get('alight_ratio') not in (None, ''):
        out['alight_ratio'] = finite(raw['alight_ratio'], 0, 1, '下車比例')
    if raw.get('demand_multiplier') not in (None, ''):
        out['demand_multiplier'] = finite(raw['demand_multiplier'], 0, 5, '車站需求倍率')
    if 'ranges' in raw:out['ranges']=passenger_ranges(raw['ranges'])
    return out


def settings(data):
    raw = data.get('environment', {})
    if not isinstance(raw, dict):
        raise ValueError('天氣與乘客設定格式無效')
    enabled = raw.get('enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('新物理啟用設定需為布林值')
    weather, adhesion = raw.get('weather', 'clear'), raw.get('adhesion', 'normal')
    if weather not in WEATHER or adhesion not in ADHESION:
        raise ValueError('天氣／黏著設定無效')
    passengers = raw.get('passengers', {})
    if not isinstance(passengers, dict):
        raise ValueError('載客設定格式無效')
    mode, demand = passengers.get('mode', 'auto'), passengers.get('demand', 'normal')
    if mode not in ('auto', 'fixed', 'manual') or demand not in ('normal', 'peak', 'offpeak', 'clock'):
        raise ValueError('載客模式／尖離峰設定無效')
    passenger_enabled=passengers.get('enabled',True)
    if not isinstance(passenger_enabled,bool):raise ValueError('載客計算啟用設定需為布林值')
    p = dict(enabled=passenger_enabled,mode=mode, demand=demand,
             initial_load_percent=finite(passengers.get('initial_load_percent', 100), 0, 200, '初始載客率'),
             boarding_ratio=finite(passengers.get('boarding_ratio', .15), 0, 2, '每站上車需求比例'),
             alight_ratio=finite(passengers.get('alight_ratio', .25), 0, 1, '每站下車比例'),
             door_seconds=finite(passengers.get('door_seconds', 8), 0, 60, '開關門預留秒數'))
    if 'ranges' in passengers:p['ranges']=passenger_ranges(passengers['ranges'])
    if 'initial' in passengers:p['initial']=initial_settings(passengers['initial'])
    changes = raw.get('weather_changes', [])
    if not isinstance(changes, list) or len(changes) > 200:
        raise ValueError('天氣變化最多 200 筆')
    timeline, previous = [], -1
    for row in changes:
        if not isinstance(row, dict) or row.get('weather') not in WEATHER:
            raise ValueError('天氣變化格式無效')
        at = finite(row.get('at'), 0, 172800, '天氣變化秒數')
        if at <= previous:
            raise ValueError('天氣變化秒數必須嚴格遞增，不可重複')
        timeline.append(dict(at=at, weather=row['weather']));previous = at
    overrides = raw.get('vehicle_overrides', {})
    if not isinstance(overrides, dict) or len(overrides) > 200:
        raise ValueError('車型載重設定格式無效')
    parsed = {}
    for key, row in overrides.items():
        if not isinstance(key, str) or not isinstance(row, dict):
            raise ValueError('車型載重設定格式無效')
        parsed[key] = {k: (integer(v, *VEHICLE_RANGES[k], k) if k in ('passenger_capacity', 'max_passengers', 'doors_per_side')
                          else finite(v, *VEHICLE_RANGES[k], k)) for k, v in row.items() if k in VEHICLE_RANGES}
    for st in ([data['start_station']] if data.get('start_station') else []) + data.get('stations', []):
        station_settings(st)
    return dict(enabled=enabled, weather=weather, adhesion=adhesion, passengers=p,
                weather_changes=timeline,weather_random=random_weather_settings(raw.get('weather_random',{})),
                visibility=visibility_settings(raw.get('visibility',{}), migrate=True),vehicle_overrides=parsed)


def vehicle_model(train, config, train_id=None):
    model = {k: train[k] for k in VEHICLE_RANGES if k in train}
    model.update(config['vehicle_overrides'].get(train_id, {}))
    required = ('empty_mass_t', 'reference_mass_t', 'passenger_capacity', 'max_passengers', 'passenger_mass_kg')
    if any(k not in model for k in required):
        return None  # Unconfigured third-party vehicle keeps its original performance.
    for key, value in model.items():
        finite(value, *VEHICLE_RANGES[key], key)
    if model['reference_mass_t'] < model['empty_mass_t']:
        raise ValueError('參考總重不得小於空車重')
    if not model['passenger_capacity'] <= model['max_passengers'] <= 2*model['passenger_capacity']:
        raise ValueError('乘客上限需介於額定容量與額定容量兩倍')
    ref = model['reference_mass_t']
    for key, performance in [('traction_force_kn', 'accel'), ('braking_force_kn', 'brake'), ('emergency_force_kn', 'emergency')]:
        model.setdefault(key, train[performance]*ref)
    if model['emergency_force_kn'] < model['braking_force_kn']:
        raise ValueError('緊急制動力不得小於常用制動力')
    model.setdefault('doors_per_side', max(1, train.get('cars', 1)*2))
    model.setdefault('flow_per_door', 1.)
    return model


def initial_passengers(model, config, rng=None, conservative=False):
    if not model or not passengers_enabled(config):return 0
    p=config['passengers'];spec=p.get('initial',dict(mode='fixed',unit='percent',value=p['initial_load_percent']))
    if spec['mode']=='fixed':value=spec['value']
    elif rng is not None:
        value=rng.randint(int(spec['min']),int(spec['max'])) if spec['unit']=='count' else rng.randint(round(spec['min']*100),round(spec['max']*100))/100
    else:value=spec['max'] if conservative else (spec['min']+spec['max'])/2
    return min(int(model['max_passengers']),round(value if spec['unit']=='count' else model['passenger_capacity']*value/100))


def effective_dynamics(train, config, passengers=0, weather=None, train_id=None, exposure=1., _model=None):
    """A fresh train view; base data never changes, disabled route is bit compatible."""
    out = dict(train)
    if not config['enabled']:
        return out
    model = _model if _model is not None else vehicle_model(train, config, train_id)
    if not model:
        return out
    weather = weather or config['weather']
    passengers = max(0, min(int(model['max_passengers']), int(passengers)))
    mass = model['empty_mass_t']+passengers*model['passenger_mass_kg']/1000
    mu = (WEATHER['clear']['mu']+(WEATHER[weather]['mu']-WEATHER['clear']['mu'])*exposure)*ADHESION[config['adhesion']]
    powered = finite(train.get('adhesion_profile', {}).get('powered_fraction', .5), .05, 1, '動力軸載重比例')
    traction_cap, brake_cap = mu*9.81*powered, mu*9.81
    out.update(accel=min(model['traction_force_kn']/mass, traction_cap),
               brake=min(model['braking_force_kn']/mass, brake_cap),
               emergency=min(model['emergency_force_kn']/mass, brake_cap))
    out['_dynamics'] = dict(model=model, passengers=passengers, mass_t=mass, mu=mu,
                            traction_raw=model['traction_force_kn']/mass, traction_cap=traction_cap,
                            brake_raw=model['braking_force_kn']/mass,
                            emergency_raw=model['emergency_force_kn']/mass, brake_cap=brake_cap,
                            weather=weather,exposure=exposure)
    return out


def traction_demand(train, speed, fraction=1.):
    d = train.get('_dynamics')
    # Leave enough high-speed tractive effort for even the E5 to reach
    # operating speed against the simulated drag on level track.
    # Lifting a service restriction must not raise motor output at the same speed.
    reference = train.get('operating_max_kmh',train['vmax'])
    curve = max(.28, 1-(speed*3.6/reference)**2)
    return (d['traction_raw'] if d else train['accel']) * curve * fraction


def traction_acceleration(train, speed, fraction=1.):
    demand = traction_demand(train, speed, fraction)
    d = train.get('_dynamics')
    return min(demand, d['traction_cap']) if d else demand


def brake_acceleration(train, fraction=1., emergency=False):
    d = train.get('_dynamics')
    if d:
        return min(d['emergency_raw'] if emergency else d['brake_raw']*fraction, d['brake_cap'])
    return train['emergency'] if emergency else train['brake']*fraction


def at_position(train, s):
    plan = train.get('_dynamics_plan')
    return plan['trains'][max(0, bisect.bisect_right(plan['positions'], s)-1)] if plan else train


def demand_period(config, clock):
    demand = config['passengers']['demand']
    if demand == 'clock':
        hour = (clock % 86400)/3600
        demand = 'peak' if 7 <= hour < 9 or 17 <= hour < 19 else 'offpeak' if hour < 6 or hour >= 22 else 'normal'
    return demand


def demand_multiplier(config, clock):
    return {'normal': 1., 'peak': 1.6, 'offpeak': .6}[demand_period(config,clock)]


def range_value(spec,basis,rng=None,forecast='mean',action='boarding'):
    lo,hi=spec['min'],spec['max']
    if rng is not None:
        value=rng.randint(int(lo),int(hi)) if spec['unit']=='count' else rng.randint(round(lo*100),round(hi*100))/100
    else:value=(hi if action=='boarding' else lo) if forecast=='maximum' else (lo+hi)/2
    return int(round(value if spec['unit']=='count' else basis*value/100))


def exchange(model, config, count, station, clock, terminal=False, rng=None, forecast='mean'):
    if not passengers_enabled(config):
        return dict(before=0,passengers=0,boarded=0,alighted=0,left_behind=0,required_seconds=0)
    if not model:
        return dict(before=count, passengers=count, boarded=0, alighted=0, left_behind=0, required_seconds=0)
    p, local = config['passengers'], station_settings(station)
    before = count;boarding = alighting = demand = 0
    if p['mode'] == 'auto':
        period=demand_period(config,clock)
        ranges=dict(p.get('ranges',{}).get(period,{}))
        # Old per-station scalar values still override a global range.
        if 'boarding' in local:ranges.pop('boarding',None)
        if 'alighting' in local or 'alight_ratio' in local:ranges.pop('alighting',None)
        ranges.update(local.get('ranges',{}).get(period,{}))
        alighting=count if terminal else min(count,range_value(ranges['alighting'],count,rng,forecast,'alighting') if 'alighting' in ranges else local.get('alighting',round(count*local.get('alight_ratio',p['alight_ratio']))))
        demand=0 if terminal else range_value(ranges['boarding'],model['passenger_capacity'],rng,forecast) if 'boarding' in ranges else local.get('boarding',round(model['passenger_capacity']*p['boarding_ratio']*demand_multiplier(config,clock)*local.get('demand_multiplier',1)))
        boarding = min(demand, int(model['max_passengers'])-(count-alighting))
        count = count-alighting+boarding
    crowd = 1+max(0, max(before,count)/model['passenger_capacity']-1)*.5
    seconds = math.ceil(p['door_seconds']+(boarding+alighting)*crowd/(model['doors_per_side']*model['flow_per_door'])) if boarding+alighting else 0
    return dict(before=before, passengers=count, boarded=boarding, alighted=alighting,
                left_behind=demand-boarding, required_seconds=seconds)


def dwell_seconds(route, station, passenger_seconds=0):
    incidents = getattr(route, '_operational_events', None)
    extra = sum(e.get('extra_dwell_seconds', 0) for e in incidents.records
                if e['kind'] == 'extended_dwell' and e['status'] == 'active'
                and incidents.runtime_stations.get(e.get('station_id'), {}).get('center') == station['center']) if incidents else 0
    return max(station['dwell']-extra, passenger_seconds)+extra


def planning_train(route, base, train_id, start=None, count=None, weather=None, elapsed=0., forecast_times=None, conservative=False):
    """Forecast station loading. Scheduled weather uses the lowest planned adhesion.

    This deliberate conservative estimate avoids granting dry-rail braking before
    a scripted rain transition whose exact crossing time depends on the driver.
    """
    config = route.environment_config
    if not config['enabled']:
        return base, {}
    model = vehicle_model(base, config, train_id)
    count = initial_passengers(model, config,conservative=conservative) if count is None else count
    if not passengers_enabled(config):count=0
    weather=planning_weather(config,weather,elapsed)
    positions,counts,stops=[0.],[count],{}
    clock = route.start_time+elapsed
    for i, st in enumerate(route.stations):
        if not st['stop_enabled']:
            continue
        x=exchange(model,config,count,st,clock+(forecast_times[i] if forecast_times is not None else max(0,(st.get('predicted_arrival',st.get('arrival')) or 0)-elapsed)),i==len(route.stations)-1,forecast='maximum' if conservative else 'mean')
        stops[i] = x;count = x['passengers']
        positions.append(st['center']+base['length']/2)
        counts.append(count)
    return spatial_train(route,base,config,train_id,weather,positions,counts),stops


def spatial_train(route,base,config,train_id,weather,loads,counts):
    profile=exposure_profile(route)
    positions=sorted(set(loads+profile.positions(base['length']))) if profile.intervals else loads
    samples=profile.samples(base['length']) if profile.intervals else {}
    model=vehicle_model(base,config,train_id)
    trains=[];views={}
    for s in positions:
        count=counts[max(0,bisect.bisect_right(loads,s)-1)]
        exposure=samples[s] if s in samples else profile.average(s,base['length'])
        key=count,exposure
        if key not in views:views[key]=effective_dynamics(base,config,count,weather,train_id,exposure,_model=model)
        trains.append(views[key])
    out=dict(trains[0]);out['_dynamics_plan']=dict(positions=positions,trains=trains)
    return out


class Environment:
    def __init__(self, game):
        self.game = game
        self.config = game.route.environment_config
        self.model = vehicle_model(game.base_train, self.config, game.train_id) if self.config['enabled'] else None
        self.passenger_rng=random.Random();self.weather_rng=random.Random()
        self.passengers = initial_passengers(self.model, self.config,rng=self.passenger_rng)
        self.weather = self.config['weather'];self.cursor = 0;self.revision = 0
        self.visibility_config=copy.deepcopy(self.config['visibility'])
        self.visibility_seed=random.SystemRandom().getrandbits(52)
        self.visibility_since=0.
        self.profile=exposure_profile(game.route) if self.config['enabled'] else None
        self.next_random_at=None;self.weather_history=[]
        if self.config['enabled'] and self.config['weather_random']['enabled']:self.next_random_at=self._interval()
        self.last_exchange = None;self.exchanges = []
        self.preparations=None
        # Count actual portal samples too. A short, densely edited line may
        # cost more to re-plan than a long line in open country.
        from runtime_planning import use_lightweight
        self.lightweight=use_lightweight(game.route,self.profile,game.base_train)
        self.live_positions=None
        if self.lightweight and self.profile and self.model:
            length=game.base_train['length']
            self.live_positions=tuple(self.profile.positions(length)) if self.profile.intervals else (0.,)
            self.live_samples=self.profile.samples(length) if self.profile.intervals else {0.:1.}
        self.apply()

    def apply(self, replan=True,defer_prediction=False):
        g = self.game
        if not passengers_enabled(self.config):self.passengers=0
        bundle=self.preparations.take(self.weather) if self.preparations else None
        if self.live_positions:
            from live_dynamics import LiveViews
            view=LiveViews(self).train()
        elif bundle:
            view=bundle[0]
        elif self.config['enabled'] and self.profile.intervals:
            view=spatial_train(g.route,g.base_train,self.config,g.train_id,self.weather,[0.],[self.passengers])
        else:
            view=effective_dynamics(g.base_train,self.config,self.passengers,self.weather,g.train_id)
        g.train.clear();g.train.update(view)
        self.apply_position()
        self.revision += 1
        if hasattr(g, 'safety'):
            from safety_patterns import SafetyPatterns
            from station_approach import StationApproaches
            if g.safety.enabled:
                g.safety.patterns=bundle[1] if bundle else SafetyPatterns(g.route,g.train,g.safety.config)
                g.safety.patterns.train=g.train
            g.safety.signature = None
            g._signal_controller.approaches=bundle[2] if bundle else StationApproaches(g.route,g.train)
            g._signal_controller.approaches.route=g.route;g._signal_controller.approaches.train=g.train
            if g.safety.enabled:g._signal_controller.approaches.patterns=g.safety.patterns
            if hasattr(g, '_brake_advisor'):
                # Train length, grade and portal positions do not change here.
                if self.live_positions:
                    g._brake_advisor.cache_key=None
                else:
                    del g._brake_advisor
            if self.preparations:self.preparations.schedule()
            if replan:g.replan_environment(defer=defer_prediction)

    def step(self):
        if not self.config['enabled']:
            return
        rows=self.config['weather_changes'];changed=False
        before=planning_weather(self.config,self.weather,self.game.t)
        while True:
            fixed=rows[self.cursor]['at'] if self.cursor<len(rows) else math.inf
            drawn=self.next_random_at if self.next_random_at is not None else math.inf
            at=min(fixed,drawn)
            if at>self.game.t:break
            previous=self.weather
            if fixed<drawn:
                self.weather=rows[self.cursor]['weather'];self.cursor+=1;source='scheduled'
            else:
                weights=self.config['weather_random']['weights'];choices=[k for k,v in weights.items() if v>0 and k!=self.weather]
                if not choices:choices=[k for k,v in weights.items() if v>0]
                self.weather=self.weather_rng.choices(choices,weights=[weights[k] for k in choices],k=1)[0]
                self.next_random_at=at+self._interval();source='random'
            if self.weather!=previous:self.restart_visibility(at)
            self.weather_history.append(dict(at=at,weather=self.weather,source=source));changed=True
            self.game.emit('weather.changed',weather=self.weather,message='天氣轉為'+WEATHER[self.weather]['name'])
        if changed:
            self.apply(replan=before!=planning_weather(self.config,self.weather,self.game.t),defer_prediction=True)
        else:self.apply_position()

    def _interval(self):
        c=self.config['weather_random'];return self.weather_rng.uniform(c['min_seconds'],c['max_seconds'])

    def apply_position(self):
        g=self.game;plan=g.train.get('_dynamics_plan')
        if plan:
            view=at_position(g.train,g.s)
            g.train.clear();g.train.update(view);g.train['_dynamics_plan']=plan

    def set_weather(self, weather):
        if not self.config['enabled'] or weather not in WEATHER:
            raise ValueError('請先在工坊啟用新物理，並選擇有效天氣')
        before=planning_weather(self.config,self.weather,self.game.t)
        if self.weather!=weather:self.restart_visibility(self.game.t)
        self.weather = weather;self.apply(replan=before!=planning_weather(self.config,self.weather,self.game.t),defer_prediction=True)
        self.game.emit('weather.changed', weather=weather, message='天氣改為'+WEATHER[weather]['name'])

    def set_passengers(self, count):
        g = self.game
        if not passengers_enabled(self.config) or not self.model or self.config['passengers']['mode'] != 'manual':
            raise ValueError('請先啟用手動載客模式')
        if g.v > .001 or not (g.doors or g.t == 0):
            raise ValueError('手動載客只可在發車前或停妥開門時設定')
        self.passengers = integer(count, 0, int(self.model['max_passengers']), '乘客人數')
        self.apply()

    def restart_visibility(self,at):
        self.visibility_seed+=1
        self.visibility_since=at

    def set_visibility(self,raw):
        if not self.config['enabled']:raise ValueError('請先在工坊啟用天氣與載重')
        config=visibility_settings(raw)  # Validate completely before changing this service.
        self.visibility_config=config;self.restart_visibility(self.game.t);self.revision+=1

    def open_doors(self, station, terminal=False):
        if not passengers_enabled(self.config):
            return 0
        x=exchange(self.model,self.config,self.passengers,station,self.game.route.start_time+self.game.t,terminal,rng=self.passenger_rng)
        self.passengers = x['passengers']
        self.last_exchange = dict(x, station=station['name'], center=station['center'])
        self.exchanges.append(self.last_exchange)
        self.apply(replan=False)
        self.game.emit('passengers.exchanged', station, boarded=x['boarded'], alighted=x['alighted'], passengers=self.passengers)
        return x['required_seconds']

    def state(self, wheel_slip=None):
        if self.preparations:self.preparations.poll()
        g = self.game;d = g.train.get('_dynamics');w = WEATHER[self.weather]
        power, brake, emergency = g.effective_controls()
        if wheel_slip is None:
            wheel_slip = g.traction.output(g.train, power, g.v)[2] > 1e-9
        slide = bool(d and not g.doors and g.v > .001 and (d['emergency_raw'] if emergency else d['brake_raw']*brake/8) > d['brake_cap']+1e-9)
        dense_fog=g.incidents.dense_fog_at(g.s) if hasattr(g,'incidents') else False
        profile=self.profile or (exposure_profile(g.route) if dense_fog else None)
        sheltered=bool(profile and profile.inside(g.s));visual=profile.factor(g.s) if profile else 1
        outdoor,pattern,low,high=variation(self.weather,w['visibility_m'],g.t,self.visibility_config,
                                             self.visibility_seed,self.visibility_since)
        if dense_fog:outdoor=low=high=DENSE_FOG_VISIBILITY_M;pattern='incident'
        visible_weather=self.config['enabled'] or dense_fog
        visibility=1/(1/5000+(1/outdoor-1/5000)*visual)
        return dict(enabled=self.config['enabled'], passengers_enabled=passengers_enabled(self.config), compatible=not bool(d), weather=self.weather,
                    weather_name='特濃霧' if dense_fog else w['name'],visibility_m=round(visibility,2) if visible_weather else 5000,
                    dense_fog=dense_fog,dense_fog_visibility_m=DENSE_FOG_VISIBILITY_M,
                    outdoor_visibility_m=round(outdoor,2),visibility_config=copy.deepcopy(self.visibility_config),
                    visibility_presets=VISIBILITY_PRESETS,visibility_pattern=pattern,
                    visibility_band=[round(low,2),round(high,2)],
                    visibility_variation_active=self.config['enabled'] and self.visibility_config['enabled'] and self.weather in VISIBILITY_PRESETS,
                    rain=w['rain'] if self.config['enabled'] and not sheltered else 0,adhesion_mu=d['mu'] if d else None,
                    sheltered=sheltered,weather_exposure=d.get('exposure',1) if d else 1,visual_exposure=visual,
                    random_weather=self.config['weather_random']['enabled'],weather_history=self.weather_history[-100:],
                    next_random_seconds=max(0,self.next_random_at-g.t) if self.next_random_at is not None else None,
                    passengers=self.passengers, capacity=self.model['passenger_capacity'] if self.model else None,
                    max_passengers=self.model['max_passengers'] if self.model else None,
                    load_percent=100*self.passengers/self.model['passenger_capacity'] if self.model else 0,
                    mass_t=d['mass_t'] if d else None, mode=self.config['passengers']['mode'],
                    acceleration_mps2=g.train['accel'], service_brake_mps2=g.train['brake'],
                    emergency_brake_mps2=g.train['emergency'], wheel_slip=wheel_slip, wheel_slide=slide,
                    last_exchange=self.last_exchange, exchanges=self.exchanges[-100:], revision=self.revision,
                    next_weather=self.config['weather_changes'][self.cursor] if self.cursor < len(self.config['weather_changes']) else None)
