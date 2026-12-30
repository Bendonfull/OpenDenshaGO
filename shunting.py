"""One physical consist changes ends. All rendered coordinates use player chainage."""
from headway import MIN_GAP

SHUNT_SPEED = 25 / 3.6


def plan(control, b):
    """Use a facing crossover in the adjacent block, otherwise connect the mains
    beyond the platform. The latter is a simulated connection, never a map edit.
    """
    if hasattr(b, '_shunt'):
        return b._shunt
    a = b.source_trip
    r = control.r
    sign = -1 if b.mirror else 1
    center = r.length - b.origin['center'] if b.mirror else b.origin['center']
    point = lambda s: center + sign*s
    spans = control.spans
    key = min(spans, key=lambda x: abs(center-x))
    lo, left, right, hi = spans[key]
    front = b.length/2
    deck = max(front, right-center if sign>0 else center-left)
    next_center = b.schedule[0][0]-front-b.origin['center']
    space = next_center-front
    for x, (_, l, h, _) in spans.items():
        if (x-center)*sign>0.01:
            space = min(space, l-center if sign>0 else center-h)
    start = min(deck+3, space-8)
    start = max(front, start)
    stop = max(start+1, min(space-2, start+100))
    rail = r.track_network
    def tracks(s):
        data = rail.at(point(s),r.direction)
        main = data['active_track']
        rev = data[('backward' if r.direction=='forward' else 'forward')+'_track']
        return (main, rev) if sign<0 else (rev, main)
    switch = None
    nearest = min(space-2, deck+360)
    out = max(start, hi-center if sign>0 else center-lo)
    for cross in rail.crossovers:
        x,y = cross['s'],cross['s']+cross['length_m']
        f,t = cross['from_track'],cross['to_track']
        if b.world.game.route.direction=='backward':
            x,y,f,t=r.length-y,r.length-x,t,f
        x,y = x-b.origin['center'],y-b.origin['center']
        if x<out or y>nearest:continue
        pair = tracks((x+y)/2)
        if pair==(f,t) or (cross['double'] and pair==(t,f)):
            start,stop,switch,nearest = x,y,cross['id'],y
    orig = str(round(center*1000))
    src,dst = tracks((start+stop)/2)
    b._shunt = dict(approach=start-front,start=point(start),end=point(stop),path={orig:a.path[orig]} if orig in a.path else {},
                    station=b.origin['name'],source=a.path.get(orig,src),target=b.path.get(orig,dst),
                    switch=switch,same=src==dst,clear=b.origin['center']+stop+b.length,
                    low=min(point(-front),point(stop)),high=max(point(-front),point(stop)))
    return b._shunt


def moving(b):
    return b.source_trip is not None and not b.storage and b.motion.s<plan(b.world.control,b)['clear']


def view(b):
    if b.motion.yard:
        from storage_tracks import view as yard_view
        return yard_view(b)
    if b.motion.status not in ('running','held','dwell','terminal') or not moving(b):return None
    p=plan(b.world.control,b)
    progress=(b.motion.s-b.start)/max(1,p['clear']-b.start)
    return dict(p,progress=round(max(0,min(1,progress)),4))


def conflicts(control,b,live):
    p=plan(control,b)
    if p['switch'] in control.holds:return True
    for key in live:
        if key in (b.source_trip.name,b.name):continue
        s,length,v=control.position(key)
        margin=control.approach(key) if v>0 else 0.
        low,high=p['low'],p['high']
        if key in control.opposing:low,high=control.r.length-high,control.r.length-low
        if s+margin>=low and s-length<=high+MIN_GAP:return True
    return False
