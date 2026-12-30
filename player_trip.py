"""Resolve a published train to one disposable driving view, never edit the line."""
from traffic_calendar import clock, trip_key, trip_label
from dense_dispatch import pass_time, shinkansen


def prepare(data, choice):
    if not isinstance(choice, dict):
        raise ValueError('請重新選擇車次')
    table = data.get('traffic', {}).get('weekday') or {}
    direction = choice.get('direction')
    if direction not in ('forward', 'backward') or choice.get('day') != table.get('day', '平日'):
        raise ValueError('班表或方向已變更，請重新選擇車次')
    rows = table.get(direction, [])
    i = next((i for i, row in enumerate(rows)
              if trip_key(table, direction, i, row) == choice.get('key')), None)
    if i is None or not data.get('start_station'):
        raise ValueError('此班表沒有該車次或缺少起站')
    row = rows[i]
    stamp = row[0] if isinstance(row, list) else row
    name = trip_label(table, direction, i, row)
    key = choice['key']
    original = table.get('defaults', {}).get(direction, {}).get(key, {})
    spec = table.get('edits', {}).get(direction, {}).get(key, original)
    points = sorted(enumerate([data['start_station'], *data['stations']], -1),
                    key=lambda item: float(item[1]['center']))
    by_id = {s.get('id'): j for j, (_, s) in enumerate(points)}
    if len(by_id) != len(points):
        raise ValueError('車站代碼重複，請先檢查路線')
    def bounds(item):
        pair = item.get('section') or ['', '']
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('班次區間格式錯誤')
        lo = by_id.get(pair[0], -1) if pair[0] else 0
        hi = by_id.get(pair[1], -1) if pair[1] else len(points)-1
        if not 0 <= lo < hi:
            raise ValueError('找不到此班次起訖站，請檢查班表')
        return (lo, hi) if direction == 'forward' else (hi, lo)
    start, end = bounds(spec)
    old_start, _ = bounds(original)
    step = 1 if end > start else -1
    dep = clock(stamp)
    calls = {}
    if isinstance(row, list):
        ids = table.get('ids', [])
        prev = dep
        for item in row[2]:
            if len(item) != 3 or type(item[0]) != int or not 0 <= item[0] < len(ids):
                raise ValueError('停站時刻索引錯誤')
            uid = ids[item[0]]
            arr, leave = [v*60 if isinstance(v, (int, float)) else None for v in item[1:]]
            if not prev < (arr or leave or 0) <= (leave or arr) <= 108000:
                raise ValueError('車次時刻順序錯誤')
            if arr is not None and arr == leave:
                if shinkansen(data): leave += 30
            calls[uid] = arr, leave
            prev = leave or arr
    if start != old_start:
        # An edited origin must have an actual departure anchor.
        uid = points[start][1]['id']
        if uid not in calls or calls[uid][1] is None:
            raise ValueError('修改後的起站沒有發車時刻，請還原此班或選擇自訂時間')
        dep = calls[uid][1]
    pattern = spec.get('pattern')
    if pattern:
        calls = {}
    if pattern not in (None, 'all', 'route', 'custom', 'express'):
        raise ValueError('未知停站方式')
    stops = set(spec.get('stops', []))
    timed = {}
    for j in range(start, end+step, step):
        idx, st = points[j]
        uid = st.get('id')
        stop = (uid in calls if calls else uid in stops if pattern == 'custom'
                else st.get('stop_enabled', True) if pattern == 'route'
                else pattern != 'express')
        st.update(stop_enabled=j in (start, end) or stop, arrival=None)
        if j != start and uid in calls:
            timed[idx] = calls[uid]
    info = dict(direction=direction, key=key, name=name, day=choice['day'], stamp=stamp,
                timed=bool(timed))
    data['start_time'] = dep % 86400
    data['_active_trip'] = info
    return direction, points[start][0], points[end][0], timed, dep


def pin(route, calls, departure, train=None):
    """Maintain published minutes. Interpolate pass times using computed leg weights."""
    from running_times import reference, fit
    ref = reference(route.data, route.data['traffic']['weekday'], train)
    if ref and route.origin:
        def station_id(idx):
            return (route.data['start_station'] if idx == -1 else route.data['stations'][idx])['id']
        by_id = {station_id(i):v for i,v in calls.items()}
        stops, passing, minimum = fit(ref,station_id(route.start_station_id),departure,by_id)
        if minimum and all(station_id(st['station_id']) in minimum for st in route.stations):
            for st in route.stations:
                key = station_id(st['station_id'])
                if key in stops:
                    arr, leave = stops[key]
                    st['dwell'] = st['planned_dwell'] = (leave or arr)-arr
                else:
                    arr = passing[key]
                st.update(arrival=round(arr-departure,2), prediction_leg_seconds=minimum[key],
                          calibrated_leg=True)
            return
    prev, begin = -1, 0
    weights = {}
    last = 0
    for i, st in enumerate(route.stations):
        weights[i] = max(1, st['arrival']-last)
        last = st['arrival'] + (st['dwell'] if st['stop_enabled'] and 'prediction_leg_seconds' in st else 0)
    for i, st in enumerate(route.stations):
        uid = st['station_id']
        if uid not in calls:
            continue
        a, b = calls[uid]
        arr = a-departure if a is not None else max(begin+1, b-departure-min(st['dwell'], 60))
        if arr <= begin:
            raise ValueError('班次與路線站序不符')
        total = sum(weights[j] for j in range(prev+1, i+1))
        elapsed = 0
        for j in range(prev+1, i):
            elapsed += weights[j]
            t = (pass_time(begin,arr,elapsed/total) if shinkansen(route.data)
                 else begin+(arr-begin)*elapsed/total)
            route.stations[j]['arrival'] = round(t, 2)
        st['arrival'] = arr
        if b is not None:
            st['dwell'] = st['planned_dwell'] = max(0, b-departure-arr)
        elif i+1 == len(route.stations):
            st['dwell'] = st['planned_dwell'] = 0
        else:
            later = [(x or y)-departure-arr for x,y in calls.values() if (x or y)>a]
            if later: st['dwell'] = st['planned_dwell'] = min(st['dwell'], min(later)-1)
        prev, begin = i, arr+st['dwell']
    for j in range(prev+1, len(route.stations)):
        st = route.stations[j]
        st['arrival'] = begin+weights[j]
        begin = st['arrival']+(st['dwell'] if st['stop_enabled'] else 0)
