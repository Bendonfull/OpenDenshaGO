"""Portable operating missions stored with the authored route."""
import copy

from driving_results import GRADES
from environment import ADHESION, WEATHER
from safety_profiles import SYSTEMS, validate_train
from timetable_grid import SCHEDULE_MARGINS

PRESETS = (
    dict(name='長距離準點', difficulty='normal', min_grade='A', on_time=True, no_overspeed=True),
    dict(name='大雨低黏著', weather='heavy_rain', adhesion='low', min_grade='B', no_overspeed=True,
         no_intervention=True),
    dict(name='尖峰運輸', demand='peak', load_percent=100, min_grade='B', max_stop_error_m=1),
    dict(name='快速追越',min_passes=1,no_signal_violation=True,min_grade='B'),
    dict(name='密集班次調度',max_ai_delay_s=15,max_late_s=45,no_driver_emergency=True,min_grade='B'),
)

DEFAULTS = dict(direction='forward', train='metro', mode='simple', difficulty='normal',
                weather='route', adhesion='route', safety='route', demand='route', load_percent=None,
                min_grade='B', max_stop_error_m=None, no_overspeed=False, no_intervention=False,
                on_time=False, stops=None, start=None, end=None, max_early_s=None, max_late_s=None,
                max_overspeed_s=None, max_ai_delay_s=None, min_passes=None, no_signal_violation=False, no_driver_emergency=False)

GRADE_LIMITS = {name: value for name, value in GRADES.items() if name != 'D'}
NUMERIC_RULES = (
    ('max_stop_error_m', 100, '最大停準誤差'),
    ('max_early_s', 86_400, '最大早到秒數'),
    ('max_late_s', 86_400, '最大晚到秒數'),
    ('max_ai_delay_s', 86_400, '最多影響 AI 秒數'),
    ('max_overspeed_s', 86_400, '最多超速秒數'),
    ('load_percent', 200, '初始載客率'),
)
BOOLEAN_RULES = ('no_overspeed', 'no_intervention', 'on_time', 'no_signal_violation', 'no_driver_emergency')


def number_in_range(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def grade_thresholds(raw):
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != set(GRADE_LIMITS):
        raise ValueError('請完整設定 S、A、B、C 四級的任務分數門檻')
    values = [raw[name] for name in GRADE_LIMITS]
    if not all(number_in_range(value, 0, 100) and value > 0 for value in values):
        raise ValueError('任務分數門檻必須大於 0 且不超過 100')
    if not all(higher > lower for higher, lower in zip(values, values[1:])):
        raise ValueError('任務分數門檻須依 S、A、B、C 由高到低排列')
    return dict(zip(GRADE_LIMITS, values))


def normalize(raw, train_catalog):
    if not isinstance(raw, dict):
        raise ValueError('任務設定必須為物件')
    mission = {key: raw.get(key, value) for key, value in DEFAULTS.items()}
    for key, choices in dict(direction=('forward', 'backward'), train=train_catalog, mode=('simple', 'classic'),
                             difficulty=SCHEDULE_MARGINS, weather=('route', *WEATHER),
                             adhesion=('route', *ADHESION), safety=('route', *SYSTEMS),
                             demand=('route', 'normal', 'peak', 'offpeak', 'clock'), min_grade=GRADES).items():
        if not isinstance(mission[key], str) or mission[key] not in choices:
            raise ValueError('任務設定無效：' + key)
    for key, high, label in NUMERIC_RULES:
        value = mission[key]
        if value is not None and not number_in_range(value, 0, high):
            raise ValueError(f'{label}必須介於 0～{high:g}')
    for key in BOOLEAN_RULES:
        if not isinstance(mission[key], bool):
            raise ValueError('任務條件必須為布林值：' + key)
    passes=mission['min_passes']
    if passes is not None and (type(passes)!=int or not 0<=passes<=1000):
        raise ValueError('追越次數須為 0 至 1000 的整數')
    if mission['no_overspeed'] and mission['max_overspeed_s'] not in (None, 0):
        raise ValueError('已勾選不得超速，最多超速秒數請留白或設為 0')
    mission['grade_thresholds'] = grade_thresholds(raw.get('grade_thresholds'))
    for key in ('id', 'name'):
        value = raw.get(key)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
            raise ValueError('任務名稱／ID 必須介於 1～100 字')
        mission[key] = value.strip()
    valid_id = lambda value: isinstance(value, str) and 1 <= len(value) <= 100
    if any(mission[key] is not None and not valid_id(mission[key]) for key in ('start', 'end')):
        raise ValueError('任務起訖站 ID 無效')
    stops = mission['stops']
    if stops is not None and (not isinstance(stops, list) or len(stops) > 10_000 or
                              not all(valid_id(value) for value in stops) or len(set(stops)) != len(stops)):
        raise ValueError('任務停站 ID 無效或重複')
    if mission['safety'] != 'route':
        validate_train(dict(system=mission['safety']), train_catalog[mission['train']])
    return mission


def configure(data, mission_id, train_catalog):
    """Apply overrides to a private route, retaining every canonical station ID."""
    rows = data.get('missions', [])
    if not isinstance(rows, list) or len(rows) > 200:
        raise ValueError('路線最多可保存 200 個營運任務')
    matches = [row for row in rows if isinstance(row, dict) and row.get('id') == mission_id]
    if len(matches) != 1:
        raise ValueError('找不到唯一的指定任務')
    mission = normalize(matches[0], train_catalog)
    view = copy.deepcopy(data)
    origin = view.get('start_station')
    stations = ([(-1, origin)] if origin else []) + list(enumerate(view['stations']))
    stations.sort(key=lambda pair: float(pair[1]['center']), reverse=mission['direction']=='backward')
    if mission['direction'] == 'backward' and not origin:
        raise ValueError('逆向任務需要設定原路線起始站')
    ids = [st['id'] for _, st in stations]
    start = mission['start'] or (ids[0] if ids and (origin or mission['direction']=='backward') else None)
    end = mission['end'] or (ids[-1] if ids else None)
    if end not in ids or start is not None and start not in ids:
        raise ValueError('任務起訖站已不存在，請重新設定')
    lo, hi = ids.index(start) if start is not None else -1, ids.index(end)
    if lo >= hi:
        raise ValueError('任務終點必須在所選方向的起站之後')
    intermediate = ids[lo+1:hi]
    stops = mission['stops']
    if stops is not None and any(st not in intermediate for st in stops):
        raise ValueError('任務停站已不存在或不在起訖站之間，請重新設定')
    stop_set = set(stops or [])
    for _, st in stations[lo+1:hi+1]:
        if st['id'] == end:
            st['stop_enabled'] = True
        elif stops is not None:
            st['stop_enabled'] = st['id'] in stop_set
    view['schedule_difficulty'] = mission['difficulty']
    if mission['safety'] != 'route':
        view.setdefault('safety', {}).update(system=mission['safety'], profile_mode='manual')
    env = view.setdefault('environment', {})
    if mission['weather'] != 'route':
        env.update(enabled=True, weather=mission['weather'], weather_changes=[], weather_random={'enabled': False})
    if mission['adhesion'] != 'route':
        env.update(enabled=True, adhesion=mission['adhesion'])
    if mission['demand'] != 'route' or mission['load_percent'] is not None:
        env['enabled'] = True
        passengers = env.setdefault('passengers', {})
        passengers.update(enabled=True, mode='auto')
        if mission['demand'] != 'route':
            passengers['demand'] = mission['demand']
        if mission['load_percent'] is not None:
            passengers['initial'] = dict(mode='fixed', unit='percent', value=mission['load_percent'])
    start_index = stations[lo][0] if mission['start'] is not None else None
    return mission, view, start_index, stations[hi][0]


def outcome(game, report):
    mission = game.mission
    if not mission:
        return None
    if game.done and getattr(game,'auto_used',False):
        return dict(id=mission['id'],name=mission['name'],status='unscored',checks=[],grade=None,
                    special=mission.get('special'))
    if mission.get("special"):
        from special_services import outcome as special_outcome
        return special_outcome(game, report)
    if not game.done:
        return dict(id=mission['id'], name=mission['name'], status='running', rules=mission)
    rows = game.results[getattr(game, 'service_result_offset', 0):]
    metrics = report['metrics']
    expected = len(game.route.stations)
    completed = not game.failure and not metrics['collisions'] and len(rows) == expected and not metrics['missed']
    checks = [
        dict(name='完成班次且無漏停', passed=bool(completed),
             actual=f"{sum(not row.get('missed') for row in rows)}／{expected} 站"),
        dict(name=f"進階成績至少 {mission['min_grade']} 級", passed=report['score'] >= GRADES[mission['min_grade']],
             actual=f"{report['grade']} 級／{report['score']:g} 分"),
    ]

    def limit_check(name, actual, limit, unit):
        measured = '無資料'
        if actual is not None:
            number = f'{actual:.2f}'.rstrip('0').rstrip('.')
            measured = f'{number} {unit}'
        checks.append(dict(name=name, passed=actual is not None and actual <= limit + 1e-9,
                           actual=measured))

    if mission.get('min_passes') is not None:
        n=mission['min_passes']
        checks.append(dict(name=f'本車追越至少 {n} 次',passed=game.world.passes>=n,actual=f'{game.world.passes} 次'))
    if mission.get('max_ai_delay_s') is not None:
        limit_check('影響 AI 行車',metrics['traffic']['seconds'],mission['max_ai_delay_s'],'秒')
    overspeed_limit = 0 if mission['no_overspeed'] else mission['max_overspeed_s']
    if overspeed_limit is not None:
        name = '無超速（容差 1 km/h）' if not overspeed_limit else f'超速累計 ≤ {overspeed_limit:g} 秒'
        limit_check(name, game.driving_results.overspeed_seconds, overspeed_limit, '秒')
    if mission['no_intervention']:
        limit_check('無保安介入', metrics['safety_service'] + metrics['safety_emergency'], 0, '次')
    if mission['no_signal_violation']:
        limit_check('無越過停止號誌', metrics['signal_violations'], 0, '次')
    if mission['no_driver_emergency']:
        limit_check('無手動緊急制動', metrics['driver_emergencies'], 0, '次')

    early, late = mission['max_early_s'], mission['max_late_s']
    if early is None and late is None and mission['on_time']:
        checks.append(dict(name='各站準點（含過站）', passed=metrics['on_time'] == metrics['scheduled_stations'],
                           actual=f"{metrics['on_time']}／{metrics['scheduled_stations']} 站"))
    elif early is not None or late is not None:
        deltas = [row['time_delta'] for row in rows if row.get('time_delta') is not None]
        for name, custom, route_limit, sign in (('早到', early, game.route.early, -1),
                                                ('晚到', late, game.route.late, 1)):
            limit = route_limit if custom is None and mission['on_time'] else custom
            if limit is not None:
                actual = max(0, max(sign * delta for delta in deltas)) if deltas else None
                limit_check(f'各站{name} ≤ {limit:g} 秒（含過站）', actual, limit, '秒')
    error = mission['max_stop_error_m']
    if error is not None:
        worst = metrics['max_stop_error_cm']
        limit_check(f'各站停準 ±{error:g} m', worst / 100 if worst is not None else None, error, 'm')
    passed = all(check['passed'] for check in checks)
    thresholds = mission['grade_thresholds'] or GRADE_LIMITS
    rank = next((name for name, minimum in thresholds.items() if report['score'] >= minimum), 'D') if passed else None
    return dict(id=mission['id'], name=mission['name'], status='passed' if passed else 'failed',
                grade=rank, checks=checks, rules=mission)
