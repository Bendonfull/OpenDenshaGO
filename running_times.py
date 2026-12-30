"""Optional offline running-time envelopes for minute-resolution timetables."""
import hashlib
import math


def line_key(data):
    """Invalidate the reference after workshop edits to the physical route."""
    digest = hashlib.sha256()
    def feed(values):
        digest.update(('|'.join(str(float(x)) if type(x) in (int,float) else str(x)
                               for x in values)+'\n').encode())
    feed((data.get('curve_profile'), data.get('global_limit')))
    if 'gauge_mm' in data:feed((data['gauge_mm'],))
    for st in [data.get('start_station') or {}, *data['stations']]:
        feed((st.get('id'), st.get('center')))
    for s in data['segments']:
        feed(s.get(k) for k in ('length','radius','limit','mode','z_start','z_end'))
        if 'cant_mm' in s:feed((s['cant_mm'],))
        for pair in s.get('height_points') or ():
            feed(pair)
    for o in data.get('objects', ()):
        if o.get('kind') == 'signal':
            feed(o.get(k) for k in ('s','direction','type','control','aspect'))
    return digest.hexdigest()


def reference(data, table, train):
    ref = data.get('running_times')
    if (not isinstance(ref, dict) or ref.get('train') != train or not train
            or ref.get('ids') != table.get('ids') or not isinstance(ref.get('legs'), dict)
            or ref.get('line_key') != line_key(data)):
        return None
    return ref


def fit(ref, origin, departure, calls):
    """Return stop times, pass times and minimum seconds by physical station ID.

    Preserve the initial departure and every feasible published minute. Take
    small deficits out of long waits first. Never borrow the last 30 seconds
    of a station call. No modification of the imported clock rows.
    """
    if not ref or not calls:
        return calls, {}, {}
    ids = ref['ids']
    index = {uid:i for i,uid in enumerate(ids)}
    stops, passing, minimum = {}, {}, {}
    start = index.get(origin)
    for uid, (arrival, leave) in calls.items():
        end = index.get(uid)
        weights = ref['legs'].get(f'{start}-{end}')
        if (arrival is None or start is None or end is None or start == end
                or not isinstance(weights,list) or len(weights) != abs(end-start)
                or any(type(w) not in (int,float) or not 0 < w <= 86400 for w in weights)):
            return calls, {}, {}
        duration = sum(weights)
        # Allow for driver input and rounding, within the published minute
        # when possible. Do not carry an earlier delay across a long dwell.
        earliest = departure + math.ceil(duration-1e-7)
        goal = earliest + min(15, math.ceil(duration*.015))
        arrival = max(arrival, earliest, min(arrival+59, goal))
        if leave is not None:
            leave = max(leave, arrival+30)
        stops[uid] = arrival, leave
        step = 1 if end > start else -1
        elapsed = 0.
        for i, w in enumerate(weights,1):
            key = ids[start+i*step]
            minimum[key] = w
            elapsed += w
            if key != uid:
                passing[key] = round(departure+(arrival-departure)*elapsed/duration, 2)
        start, departure = end, leave if leave is not None else arrival
    return stops, passing, minimum
