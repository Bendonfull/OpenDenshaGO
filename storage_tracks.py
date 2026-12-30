"""Turn beyond a platform on an existing central storage track.
Geometry is selected in map coordinates, then converted once to player chainage.
"""
from math import ceil, sqrt
from shunting import SHUNT_SPEED


def catalog(route):
    from interlocking import boundary_points
    platforms=[]
    d=route.data
    for st in d['stations']+([d['start_station']] if d.get('start_station') else []):
        x=st['center']
        h=(st.get('platform') or 160)/2
        l,r=x-h,x+h
        for deck in (st.get('station_scene') or {}).get('platforms',[]):
            c=x+(deck.get('center_shift_m') or 0)
            w=(deck.get('length_m') or h*2)/2
            l,r=min(l,c-w),max(r,c+w)
        platforms.append((l,r))
    groups={}
    for direction in ('forward','backward'):
        for row in boundary_points(route,platforms,direction):
            key,side,_=row['id'].split(':')
            groups.setdefault(key,{})[side,direction]=row
    for key,rows in groups.items():
        if len(rows)!=4:continue
        left=max(rows['start',k]['s']+rows['start',k]['length_m'] for k in ('forward','backward'))
        right=min(rows['end',k]['s'] for k in ('forward','backward'))
        if right<=left:continue
        region=route.track_network.at((left+right)/2)
        if {region['forward_track'],region['backward_track']}!={'L1','L3'}:continue
        if any((row['from_track'],row['to_track'])!=(
                (region[k+'_track'],'L2') if side=='start' else ('L2',region[k+'_track']))
               for (side,k),row in rows.items()):continue
        yield key,rows,left,right,platforms


def select(a,player):
    r=player.game.route
    if not hasattr(player,'storage_catalog'):
        player.storage_catalog=list(catalog(r))
    if not player.storage_catalog:return
    direction=a.world.game.route.direction
    forward=direction=='forward'
    c=a.schedule[-1][0]-a.length/2
    x=c if forward else r.length-c
    other='backward' if forward else 'forward'
    side='start' if forward else 'end'
    candidates=[]
    for key,rows,left,right,platforms in player.storage_catalog:
        if right-left<a.length+4:continue
        middle=(left+right)/2
        distance=(middle-x)*(1 if forward else -1)
        if not 0<distance<=1200:continue
        enter,leave=rows[side,direction],rows[side,other]
        edge=min(row['s'] for row in (enter,leave)) if forward else max(row['s']+row['length_m'] for row in (enter,leave))
        if (edge-x)*(1 if forward else -1)<a.length/2:continue
        low,high=sorted((x,middle))
        if any(l<high and h>low and not l<=x<=h for l,h in platforms):continue
        if any(l<=x<=h and l<edge<h for l,h in platforms):continue
        if any(seg['start']<high and seg['end']>low and seg['forward_track']==seg['backward_track']
               for seg in r.track_network.sections):continue
        def pos(s):return s if r.direction=='forward' else r.length-s
        def leg(row,ascending):
            l,h=row['s'],row['s']+row['length_m']
            return dict(start=pos(l if ascending else h),end=pos(h if ascending else l),switch=row['id'])
        # Symmetric acceleration, cruise and brake. Both ends are at rest.
        acc=min(.65,a.base['accel'],a.base['brake']*.75)
        peak=min(SHUNT_SPEED,sqrt(acc*distance))
        ramp=peak/acc
        seconds=ceil(distance/peak+ramp)
        candidates.append(dict(key=key,distance=distance,center=pos(x),berth=pos(middle),
            seconds=seconds,ramp=ramp,low=min(pos(x),pos(middle))-a.length/2,
            high=max(pos(x),pos(middle))+a.length/2,
            entry=leg(enter,forward),exit=leg(leave,not forward),points=[v['id'] for v in rows.values()]))
    return min(candidates,key=lambda p:p['distance'],default=None)


def free(a,control):
    p=a.storage
    for point in p['points']:
        if point in control.holds or control.locks.get(point,a.name) not in (a.name,a.source_trip.name if a.source_trip else None):return False
    for key in control.live(control.player_present):
        if key==a.name or key==(a.source_trip and a.source_trip.name):continue
        t=control.fleet.get(key) or control.opposing.get(key)
        if t and t.storage and p['key']==t.storage['key'] and t.motion.yard:return False
        if (key in control.opposing)!=bool(a.mirror):continue
        s,length,v=control.position(key)
        lo,hi=(control.r.length-p['high'],control.r.length-p['low']) if a.mirror else (p['low'],p['high'])
        if s+(control.approach(key) if v else 0)>=lo and s-length<=hi+2:return False
    return True


def glide(a,now,dt):
    p,m=a.storage,a.motion
    entry=m.yard=='entry'
    m.travel=min(p['seconds'],m.travel+dt)
    t=m.travel
    r,total=p['ramp'],p['seconds']
    v=p['distance']/(total-r)
    u=min(t,total-t)
    d=.5*v*u*u/r if u<r else (u-r/2)*v
    if t>total/2:d=p['distance']-d
    m.v=v*min(1,u/r)
    m.target_speed=v*3.6
    m.s=(a.schedule[-1][0] if entry else a.start-p['distance'])+d
    m.control='進入中央儲車軌' if entry else '出庫回月台'
    if t>=total-1e-7:
        m.v=m.target_speed=0.
        if entry:
            m.yard='park'
            m.release=now+dt+a.extra
            m.control='儲車軌整備'
        else:
            m.yard=''
            m.s=a.start
            m.actual_start=now+dt
            m.control='回程發車'


def view(a):
    m,p=a.motion,a.storage
    inbound=m.yard!='exit'
    leg=p['entry' if inbound else 'exit']
    half=a.length/2
    start=p['center'] if inbound else p['berth']
    station=a.schedule[-1][-1] if inbound else a.origin['name']
    tid=a.path.get(str(round(p['center']*1000)),'月台')
    return dict(leg,station=station,source=tid if inbound else 'L2',target='L2' if inbound else tid,
        storage=p['key'],phase=m.yard,approach=abs(start-leg['start'])-half,
        distance=p['distance'],progress=round(m.travel/p['seconds'],4))


def preload(a,now):
    """Place a turn already underway when joining a long-running service."""
    b=a.return_trip
    p=a.storage
    enter=b.offset-2*p['seconds']-a.extra
    if now<enter or now>=b.offset:return False
    m=a.motion
    m.index=len(a.schedule)
    m.arrival=a.schedule[-1][2]
    m.actual_start=a.offset
    m.status='terminal'
    m.yard='entry'
    m.release=enter+p['seconds']+a.extra
    glide(a,enter,min(now-enter,p['seconds']))
    exit_at=b.offset-p['seconds']
    if now>=exit_at:
        m.status='finished'
        m.yard=''
        m.control='交接回程'
        b.motion.status='running'
        b.motion.yard='exit'
        glide(b,exit_at,now-exit_at)
    return True
