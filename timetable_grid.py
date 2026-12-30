"""Timetable margins and adaptive grid in the route's service direction."""
from bisect import bisect_left, bisect_right
from math import ceil

MAX_NODES = 750_000
MAX_ARRIVAL_SECONDS = 30 * 86400
SCHEDULE_MARGINS = {
    'normal': (.25, 20),
    'hard': (.12, 8),
    # Divide both margins between hard and precise into thirds.
    'expert': (.09, 6),
    'master': (.06, 4),
    'precise': (.03, 2),
}


def schedule_grid(route, train, start, targets, plan, check):
    end = targets[-1]
    source = getattr(route, 'source', route)
    backward = route.direction == 'backward'
    critical = {start, end, *targets}
    corners = set(critical)

    def inside(x):
        return start < x < end

    def service_position(x):
        return route.length - x if backward else x

    terrain = source.ground_s
    for i, seg in enumerate(source.segments):
        if i % 512 == 0:
            check()
        a, b = seg['s'], seg['end']
        lo, hi = (service_position(b), service_position(a)) if backward else (a, b)
        if hi <= start or lo >= end:
            continue
        corners.update(x for x in (lo, hi, lo + train['length']) if inside(x))
        if seg.get('height_points'):
            heights = (a + t * seg['length'] for t in seg['height_t'])
        elif seg['mode'] in ('ground', 'underground', 'elevated'):
            heights = terrain[bisect_right(terrain, a):bisect_left(terrain, b)]
        else:
            heights = ()
        corners.update(x for h in heights if inside(x := service_position(h)))
        if len(corners) > MAX_NODES:
            raise ValueError('高程與路線節點已超過排時資源上限（75 萬點）')

    changes = [event['s'] for event in route.speed_events(train)]
    changes.extend(s for s, _ in plan.codes)
    changes.extend(target['s'] for target in plan.targets)
    changes.extend(target['s'] for _, _, target in plan.holds)
    corners.update(x for x in changes if inside(x))
    corners.update(x for x in route.station_grades.corners if inside(x))
    corners.update(x for x in train.get('_dynamics_plan', {}).get('positions', ()) if inside(x))
    # Keep the exact restrictive node; avoid a duplicate reverse/forward
    # geometry corner a few floating point units from the same position.
    dense_intervals = [(x - 25, x + 25, 5.) for x in changes if start <= x <= end]
    dense_intervals.extend((x - 10, x + 10, 1.) for st, x in zip(route.stations, targets) if st['stop_enabled'])
    dense_intervals.append((start, start + 10, 1.))
    for a, b, _ in dense_intervals:
        corners.update(x for x in (a, b) if inside(x))

    intervals = sorted(dense_intervals)
    boundaries = []
    for x in sorted(corners):
        if boundaries and x - boundaries[-1] < 1e-8 and x not in critical:
            continue
        if boundaries and x - boundaries[-1] < 1e-8 and boundaries[-1] not in critical:
            boundaries[-1] = x
        else:
            boundaries.append(x)
    if len(boundaries) > MAX_NODES:
        raise ValueError('路線已超過排時資源上限（75 萬點）')

    nodes = [start]
    next_interval = 0
    dense_until = {1.: -1., 5.: -1.}
    for i, (a, b) in enumerate(zip(boundaries, boundaries[1:])):
        if i % 512 == 0:
            check()
        mid = (a + b) / 2
        seg = route.segments[min(len(route.segments) - 1, bisect_right(route.ends, mid))]
        grade = abs(route.grade_between(a, b))
        step = 5. if end - start <= 20_000 else 10. if seg['radius'] or grade > .0005 or seg['mode'] == 'smooth' else 25.
        while next_interval < len(intervals) and intervals[next_interval][0] <= mid:
            _, until, finer = intervals[next_interval]
            dense_until[finer] = max(dense_until[finer], until)
            next_interval += 1
        for finer, until in dense_until.items():
            if mid < until:
                step = min(step, finer)
        pieces = max(2 if a in critical and b in critical else 1, ceil((b - a) / step))
        if len(nodes) + pieces > MAX_NODES:
            raise ValueError('路線已超過排時資源上限（75 萬點），請簡化過密節點')
        nodes.extend(a + (b - a) * j / pieces for j in range(1, pieces))
        nodes.append(b)
    return nodes
