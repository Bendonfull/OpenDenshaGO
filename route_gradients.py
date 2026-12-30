"""Read-only grade diagnostics using the timetable's full-service brake model.

Piecewise-linear profiles use every real height corner. Hermite gradients are
quadratic, so their endpoints and stationary point give exact extrema without
averaging a short steep section into a longer, apparently safe interval.
All returned locations use canonical (editor) chainage, including reverse runs.
"""
import bisect

from braking import effective_deceleration, resistance
from environment import at_position,traction_acceleration,WEATHER


def _extrema(route, seg, lo, hi):
    if seg['mode'] == 'smooth':
        length = seg['length']
        a = 2 * (seg['z0'] - seg['z1']) + length * (seg['grade_start'] + seg['grade_end'])
        b = 3 * (seg['z1'] - seg['z0']) - length * (2 * seg['grade_start'] + seg['grade_end'])
        t0, t1 = (lo - seg['s']) / length, (hi - seg['s']) / length
        candidates = [t0, t1]
        if a and t0 < -b / (3 * a) < t1:
            candidates.append(-b / (3 * a))
        values = [((3 * a * t * t + 2 * b * t) / length + seg['grade_start'],
                   seg['s'] + t * length, lo, hi) for t in candidates]
    else:
        if seg.get('height_points'):
            corners = [seg['s'] + t * seg['length'] for t, _ in seg['height_points']]
        elif seg['mode'] in ('ground', 'elevated', 'underground'):
            first = bisect.bisect_right(route.ground_s, lo)
            last = bisect.bisect_left(route.ground_s, hi)
            corners = route.ground_s[first:last]
        else:
            corners = []
        xs = [lo] + [x for x in corners if lo < x < hi] + [hi]
        values = []
        for start, end in zip(xs, xs[1:]):
            grade = (route._height(seg, end - seg['s']) - route._height(seg, start - seg['s'])) / (end - start)
            values.append((grade, (start + end) / 2, start, end))
    return min(values), max(values)


def downhill_issues(route, train, *, start=0., end=None, directions=None, check=lambda: None):
    """One worst-grade issue per segment/direction, clipped to the requested span.

    ``start``/``end`` are in the supplied route's service direction. Inspection
    passes the canonical route and explicitly requests all available directions.
    The zero-speed resistance matches automatic_schedule's conservative check.
    """
    end = route.length if end is None else min(route.length, end)
    start = max(0., start)
    direction = route.direction
    source = getattr(route, 'source', route)
    if direction == 'backward':
        start, end = source.length - end, source.length - start
    directions = directions or (direction,)
    dynamics = train.get('_dynamics_plan', {}).get('positions', [])
    reverse_dynamics = [source.length - x for x in reversed(dynamics)] if 'backward' in directions else []
    issues = []
    for index, seg in enumerate(source.segments):
        if index % 128 == 0:check()
        lo, hi = max(start, seg['s']), min(end, seg['end'])
        if hi <= lo:
            continue
        for travel in directions:
            positions = reverse_dynamics if travel == 'backward' else dynamics
            first, last = bisect.bisect_right(positions, lo), bisect.bisect_left(positions, hi)
            cuts=[lo, *positions[first:last], hi];unsafe=[];uphill=[]
            for lower,upper in zip(cuts,cuts[1:]):
                minimum,maximum=_extrema(source,seg,lower,upper)
                grade,position,lower,upper=minimum if travel=='forward' else maximum
                if travel=='backward':grade=-grade
                service_position=source.length-(lower+upper)/2 if travel=='backward' else (lower+upper)/2
                local=at_position(train,service_position);brake=local['brake']
                decel=effective_deceleration(brake,grade)
                if decel<=0:unsafe.append((decel,grade,position,lower,upper,brake,local))
                if route.environment_config['enabled']:
                    high=maximum if travel=='forward' else minimum
                    slope,where,left,right=high
                    if travel=='backward':slope=-slope
                    acceleration=traction_acceleration(local,0)-resistance()-9.81*slope
                    if slope>0 and acceleration<=0:uphill.append((acceleration,slope,where,left,right,local))
            label='順向' if travel=='forward' else '逆向'
            for acceleration,slope,where,left,right,local in sorted(uphill)[:1]:
                d=local.get('_dynamics',{});weather=WEATHER[d['weather']]['name'] if d else '原性能'
                issues.append(dict(severity='error',code='uphill_traction_capacity',
                    message=f'上坡超過起步牽引能力：第 {index+1} 段，原里程 {left:.2f}～{right:.2f} m（{label}，{slope*100:.3f}%，{weather}）；請降低坡度或調整天氣／黏著／載重',
                    segment_index=index,segment_id=source.data['segments'][index].get('id'),s=where,start_s=left,end_s=right,direction=travel,
                    grade_percent=slope*100,effective_acceleration_mps2=acceleration,weather=d.get('weather'),adhesion_mu=d.get('mu'),weather_exposure=d.get('exposure'),passengers=d.get('passengers')))
            if not unsafe:continue
            decel,grade,position,lower,upper,brake,local=min(unsafe,key=lambda x:x[0])
            limit = (brake + resistance()) / 9.81 * 100
            name = train['name']
            d=local.get('_dynamics',{});weather=WEATHER[d['weather']]['name'] if d else '原性能'
            message = (f'下坡超過常用制動能力：第 {index + 1} 段，原里程 {lower:.2f}～{upper:.2f} m'
                       f'（{label}，最陡 {grade * 100:.3f}%／{grade * 1000:.2f}‰；{name}；{weather}），'
                       f'請加長緩坡或降低高差；本車型可制動下坡需小於 {limit:.3f}%')
            issues.append(dict(severity='error', code='downhill_brake_capacity', message=message,
                               segment_index=index, segment_id=source.data['segments'][index].get('id'),
                               s=position, start_s=lower, end_s=upper, direction=travel,
                               grade_percent=grade * 100, brake_grade_limit_percent=limit,
                               effective_deceleration_mps2=decel,weather=d.get('weather'),adhesion_mu=d.get('mu'),weather_exposure=d.get('exposure'),passengers=d.get('passengers')))
    return issues


def validate_downhill(route, train, start, end, check=lambda: None):
    issues = downhill_issues(route, train, start=start, end=end, check=check)
    if issues:
        raise ValueError(issues[0]['message'])
