"""Station-relative, direction-local guidance. Distances use the cab and rear
couplers. Timetable hints never grant movement authority."""
from headway import MIN_GAP
from traffic_dispatch import active


def location(a):
    m=a.motion
    if m.status=='waiting':return (a.origin or {}).get('name','起點')+' 待發'
    if m.status=='finished':return a.schedule[-1][-1]+' 已出清'
    if m.yard:return a.schedule[-1][-1]+' 調車中'
    # Stop coordinates in schedule are already shifted by half this train.
    if m.status in ('dwell','terminal'):
        name=a.schedule[max(0,m.index-1)][-1]
        return name+(' 終到停靠' if m.status=='terminal' else ' 停靠')
    if m.index>=len(a.schedule):return a.schedule[-1][-1]+' 已通過'
    end,stop,_,_,b=a.schedule[m.index]
    if m.index:
        start,stopped,_,_,prev=a.schedule[m.index-1]
    else:
        start,stopped,prev=a.start,True,(a.origin or {}).get('name','起點')
    zone=min((end-start)*.4,max(180.,a.length*1.5))
    if end-m.s<=zone:
        if m.status=='held':return b+' 站前待行'
        return '駛入 '+b+' 中' if stop else '即將通過 '+b
    if m.s-start<=zone:
        if stopped:return '從 '+prev+' 駛離' if m.v>.01 else prev+' 待發'
        return '通過 '+prev
    return prev+' → '+b+' 區間'+(' · 待行' if m.status=='held' else '')


def separate_tracks(w,a,i):
    st=w.game.route.stations[i]
    own=active(st,w.game.route.direction)
    return bool(own and a.tracks[i] and own!=a.tracks[i])


def through_at_platform(w,a):
    """The player must already be stopped in an open-door berth. Only a
    through service assigned another track can run alongside the player."""
    g=w.game
    if w.is_opposite or not w.overtake or not g.doors or g.v>.001:return False
    i=g.index-1
    return (a.first<=i<a.end-1 and not a.schedule[i-a.first][1]
            and a.first+a.motion.index>=i and not a.motion.yard
            and g.route.stations[i]['stop_enabled'] and separate_tracks(w,a,i)
            and a.motion.s-a.length<=g.s+MIN_GAP+5)


def committed(w,a):
    # Protect an overlapping train, or one already too close to stop safely
    # before the departing player's rear. Never wait solely for a timetable.
    g=w.game
    if a.motion.status not in ('running','held') or not through_at_platform(w,a):return False
    room=g.s-g.train['length']-a.motion.s
    if room<=MIN_GAP+5:return True
    return a.motion.v>.1 and room<=w.curve(a)[3]+a.motion.v*2


def wait_for(w):
    if not w.services or not w.game.doors:return None
    return next((a.name for a in w.services if committed(w,a)),None)


def notices(w):
    """Find the next overtaking and waiting station from the adjusted
    schedule and current allocations, also after restoring without columns."""
    g=w.game
    if not w.overtake or g.done:return []
    first=max(0,g.index-int(g.doors))
    result={}
    for a in w.services:
        m=a.motion
        if m.status in ('finished','terminal') or m.yard:continue
        crossing=committed(w,a)
        # Keep the current indication until the rear has cleared the platform.
        live_pass=m.status=='dwell' and m.yield_to=='' and m.pass_at==g.index-1
        begin=max(first-int(live_pass),a.first+m.index-int(m.status=='dwell' or crossing))
        for i in range(begin,a.end-1):
            st=g.route.stations[i]
            _,stop,arr,dwell,name=a.schedule[i-a.first]
            if stop==st['stop_enabled'] or not separate_tracks(w,a,i):continue
            live=False
            when=st.get('operational_arrival',st['scheduled_arrival'])
            if stop:
                # The slower AI must be in a clearable siding.
                if i not in a.sidetrack:continue
                here=m.status=='dwell' and a.first+m.index-1==i
                live=here and m.yield_to==''
                leave=max(m.release,m.order_until) if here else arr+dwell
                if not here and m.order_at==i-a.first:leave+=m.order_seconds
                if not live and not (arr<=when<=leave):continue
                kind='pass'
            else:
                here=g.doors and i==g.index-1
                live=here and crossing
                leave=g.release if here else st.get('operational_departure',when+st['dwell'])
                if not live and not (when<=arr<=leave):continue
                when=arr
                kind='wait'
            priority=(not live,i,when)
            if kind not in result or priority<result[kind][0]:
                result[kind]=(priority,dict(kind=kind,station=name,train=a.name,
                    live=live,at=round(when,1),track=active(st,g.route.direction),
                    other_track=a.tracks[i]))
    return [row for _,row in sorted(result.values(),key=lambda pair:pair[0])]
