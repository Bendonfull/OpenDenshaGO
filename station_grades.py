"""Vertical work on the selected station track. Positions follow service chainage."""
from bisect import bisect_right
from math import hypot
from track_layout import lateral_offset


def targets_at(rails, links, end, section):
    """Resolve auto links in canonical left-to-right order, as in station_layout.js."""
    ids = ['L'+str(i+1) for i in range(section['count'])]
    assigned = {t: row[end] for t, row in links.items() if row.get(end, 'auto') != 'auto'}
    ordered = sorted(rails, key=lambda t: (rails[t]['offset_m'], rails[t]['level_m'], t))
    for tid in ordered:
        if tid in assigned:
            continue
        r = rails[tid]
        used = {assigned.get(k) for k, v in rails.items() if abs(r['offset_m']-v['offset_m']) < 4.2
                and abs(r['level_m']-v['level_m']) >= 3}
        choices = [k for k in ids if k not in used] or ids
        assigned[tid] = min(choices, key=lambda k: abs(lateral_offset(section, k)-r['offset_m']))
    return assigned


def ramp_knots(rails, tid, end, links, network, outer):
    """Knots (fraction outward, metres above alignment). Each pair is a quintic ease."""
    z = rails[tid]['level_m']
    rows = links.get('track_links', {})
    if rows.get(tid, {}).get(end) == 'none':
        return [(0, z), (1, z)]
    order = links.get(end+'_order', 'legacy')
    configured = any(links.get(k, 'legacy') != 'legacy' for k in ('start_order', 'end_order')) or any(
        row.get(k, 'auto') in ('left', 'right') for row in rows.values() for k in ('start_side', 'end_side'))
    stacked = {k for k, r in rails.items() if any(abs(r['offset_m']-v['offset_m']) < 4.2
               and abs(r['level_m']-v['level_m']) >= 3 for v in rails.values())}
    linked = network.enabled and ('track_links' in links or configured or bool(stacked))
    targets = targets_at(rails, rows, end, network.at(outer)) if linked else {}
    group_order = any(row.get(end+'_side') in ('left', 'right') and row.get(end) != 'none'
                      and targets.get(k) == targets.get(tid) for k, row in rows.items())
    if order != 'legacy' or group_order:
        a, b = (0, .35) if order == 'lateral_first' else (.45, .8)
    elif tid in stacked:
        a, b = .3, .65
    elif linked:
        a, b = 0, .65
    else:
        root = rails[links.get(end+'_track', 'T0')]['level_m']
        return [(0, z), (.5, root), (1, 0)]
    return [(0, z)] + ([(a, z)] if a else []) + [(b, 0), (1, 0)]


def ease(t):
    return t**3*(10+t*(-15+6*t))


def knot_level(knots,t):
    for (a,low),(b,high) in zip(knots,knots[1:]):
        if t <= b:
            return low+(high-low)*ease(max(0,(t-a)/(b-a)))
    return knots[-1][1]


# Six-point Gauss-Legendre integrates the product of two quintic eases exactly.
GAUSS = ((.033765242898424,.085662246189585),(.169395306766868,.180380786524069),
         (.380690406958402,.233956967286346),(.619309593041598,.233956967286346),
         (.830604693233132,.180380786524069),(.966234757101576,.085662246189585))


def crossover_curve(rails,tid,links,network,end,edge,distance,center,direction,opposite_outer,scene):
    """Active T-to-L crossover crossing a non-flat part of an edited station throat."""
    if not distance or not network.enabled or not network.at(center)['auto_station_crossovers']:
        return None
    sign = -1 if end == 'start' else 1
    outer = edge+sign*distance
    section = network.at(outer)
    rows = links.get('track_links',{})
    # Stacked stations also derive individual L targets without authored track_links.
    staged = any(links.get(k,'legacy')!='legacy' for k in ('start_order','end_order')) or any(
        row.get(k,'auto') in ('left','right') for row in rows.values() for k in ('start_side','end_side'))
    stacked = any(abs(a['offset_m']-b['offset_m'])<4.2 and abs(a['level_m']-b['level_m'])>=3
                  for a in rails.values() for b in rails.values())
    if 'track_links' not in links and not staged and not stacked:
        return None
    targets = targets_at(rails,rows,end,section)
    target,primary = targets[tid],section[direction+'_track']
    if target in ('none',primary):
        return None
    pair = sorted((target,primary),key=lambda k:int(k[1:]))
    override = links.get('crossover_overrides',{}).get(':'.join([end,*pair]))
    stops = scene.get('stopping_tracks',{}).get(direction,['T0'])
    if override and (override['disabled'] or not override.get('double') and
            [override['from_track'],override['to_track']] != ([primary,target] if end=='start' else [target,primary])):
        return None
    if not any(targets[k]==target for k in stops):
        return None
    # Fractions run from the platform out to the mainline in either direction.
    if override:
        a,b = sorted((sign*(x-edge)/distance for x in (override['s'],override['s']+override['length_m'])))
    else:
        ordered = links.get(end+'_order','legacy')!='legacy' or any(
            row.get(end+'_side') in ('left','right') for row in rows.values())
        a,b = (.8 if ordered else .65),1.
    current = ramp_knots(rails,tid,end,links,network,outer)
    if a >= max((right for (_,lo),(right,hi) in zip(current,current[1:]) if lo or hi),default=0) and not override:
        return None
    other = 'end' if end=='start' else 'start'
    other_targets = set(targets_at(rails,rows,other,network.at(opposite_outer)).values())
    def physical(lid):
        if lid not in other_targets and int(lid[1:])<=network.at(center)['count']:
            return [(0,0),(1,0)]
        options = [k for k in rails if targets[k]==lid]
        if not options:
            return [(0,0),(1,0)]
        offset = lateral_offset(section,lid)
        chosen = min(options,key=lambda k:hypot(rails[k]['offset_m']-offset, rails[k]['level_m']))
        return ramp_knots(rails,chosen,end,links,network,outer)
    src,dst = physical(target),physical(primary)
    def height(t):
        if t<a:return knot_level(current,t)
        if t>b:return 0.
        w=ease((t-a)/(b-a))
        return (1-w)*knot_level(src,t)+w*knot_level(dst,t)
    cuts = {0,1,*[x for x in (a,b) if 0<x<1]}
    cuts.update(x for knots in (current,src,dst) for x,_ in knots)
    return sorted(cuts),height


def end_spans(rails,tid,end,links,network,edge,distance,center,direction,other_outer,scene):
    sign = -1 if end=='start' else 1
    if not distance:
        return []
    curve = crossover_curve(rails,tid,links,network,end,edge,distance,center,direction,other_outer,scene)
    if curve:
        cuts,fn=curve
        def level(x):
            return fn(min(1,max(0,sign*(x-edge)/distance)))
        return [(min(edge+sign*a*distance,edge+sign*b*distance),
                 max(edge+sign*a*distance,edge+sign*b*distance),0,0,level)
                for a,b in zip(cuts,cuts[1:])]
    knots = sorted((edge+sign*t*distance,z) for t,z in ramp_knots(
        rails,tid,end,links,network,edge+sign*distance))
    return [(x,y,a,b,None) for (x,a),(y,b) in zip(knots,knots[1:])]


class StationGrades:
    """Analytic integral over a moving consist, including neighbouring station ramps."""
    def __init__(self, route, train_length, default_platform):
        self.train_length = train_length
        self.spans, self.starts, self.boundaries = [], [], {}
        self.area = 0.
        stations = ([route.origin] if route.origin else []) + route.stations
        reverse = route.direction == 'backward'
        network = route.track_network
        frames = []
        for st in stations:
            center = route.length-st['center'] if reverse else st['center']
            base = st.get('platform') or default_platform
            left, right = center-base/2, center+base/2
            cfg = st.get('station_scene') or {}
            for deck in cfg.get('platforms', []):
                mid = center+deck['center_shift_m']
                half = (deck['length_m'] or base)/2
                left, right = min(left, mid-half), max(right, mid+half)
            frames.append((left, right, center, st, cfg))
        frames.sort(key=lambda row: row[0])
        profiles = []
        for i, (left, right, center, st, cfg) in enumerate(frames):
            links = cfg.get('mainline_connections', {})
            automatic = network.enabled and network.at(center)['auto_station_crossovers']
            if not links.get('enabled', automatic):
                self.boundaries[st['center']] = route.length-right if reverse else left
                continue
            before, after = network.station_distances(links, left, right,
                frames[i-1][1] if i else None, frames[i+1][0] if i+1 < len(frames) else None)
            self.boundaries[st['center']] = route.length-right-after if reverse else left-before
            rails = {'T0': {'offset_m': 0, 'level_m': 0, **cfg.get('main_track', {})}}
            rails.update({t['id']: t for t in cfg.get('tracks', [])})
            if not any(t['level_m'] for t in rails.values()):
                continue
            tid = cfg.get('resolved_tracks', {}).get(route.direction, 'T0')
            z = rails[tid]['level_m']
            spans = end_spans(rails,tid,'start',links,network,left,before,center,route.direction,right+after,cfg)
            spans.append((left,right,z,z,None))
            spans.extend(end_spans(rails,tid,'end',links,network,right,after,center,route.direction,left-before,cfg))
            if reverse:
                spans = [(route.length-y,route.length-x,b,a,
                          (lambda s, fn=fn, length=route.length: fn(length-s)) if fn else None)
                         for x,y,a,b,fn in spans]
            profiles.append(sorted(spans,key=lambda row:row[0]))
        profiles.sort(key=lambda rows: rows[0][0])
        for i, spans in enumerate(profiles):
            cutoff = profiles[i+1][0][0] if i+1 < len(profiles) else float('inf')
            for x,y,a,b,fn in spans:
                end = min(y,cutoff)
                if end <= x or (not fn and a == 0 and b == 0):
                    continue
                span = (x,y-x,a,b-a,end,self.area,fn)
                self.starts.append(x)
                self.spans.append(span)
                self.area = self._integral(span,end)
        self.corners = sorted({v+d for x,_,_,_,end,_,_ in self.spans
                               for v in (x,end) for d in (0,train_length)})

    @staticmethod
    def _integral(span, s):
        x, width, a, delta, end, area, fn = span
        distance = min(end,s)-x
        if fn:
            return area+distance*sum(weight*fn(x+distance*t) for t,weight in GAUSS)
        t = distance/width
        return area + distance*(a+delta*t**3*(2.5+t*(-3+t)))

    def integrated_level(self,s):
        i = bisect_right(self.starts,s)-1
        if i < 0:
            return 0.
        span = self.spans[i]
        if s >= span[4]:
            return self.spans[i+1][5] if i+1 < len(self.spans) else self.area
        return self._integral(span,s)

    def mean_level(self,s):
        return (self.integrated_level(s)-self.integrated_level(s-self.train_length))/self.train_length

    def level(self,s):
        i = bisect_right(self.starts,s)-1
        if i < 0:
            return 0.
        x,width,a,delta,end,_,fn = self.spans[i]
        if s > end:
            return 0.
        if fn:
            return fn(s)
        return a+delta*ease((s-x)/width)
