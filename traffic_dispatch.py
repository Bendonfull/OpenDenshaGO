"""Station slots and timetable constraints. All times relative to the player's clock."""
from copy import copy
import dense_dispatch
from math import ceil
from types import SimpleNamespace

HEADWAY = 15
OTHER = {'forward':'backward', 'backward':'forward'}


def platform(st, tid, length):
    scene = st.get('station_scene') or {}
    rail = scene.get('main_track') if tid=='T0' else next((t for t in scene.get('tracks',[]) if t['id']==tid),None)
    if not rail:return None
    for deck in scene.get('platforms', []):
        edge = abs(rail.get('offset_m',0)-deck['offset_m']) - deck['width_m']/2
        usable = deck.get('length_m') or st.get('platform') or length
        if (1.8 <= edge <= 4.5 and abs(deck.get('level_m',0)-rail.get('level_m',0)) < .6
                and usable >= length + 2*abs(deck.get('center_shift_m',0))):
            return deck['id']
    return None


def track(st, direction, stop, length, avoid=(), fallback=None, prefer_pass=False):
    scene = st.get('station_scene') or {}
    pool = scene.get('stopping_tracks', {}).get(direction, [])
    links = scene.get('mainline_connections', {}).get('track_links', {})
    rails = {'T0':scene.get('main_track', {})}
    rails.update((row['id'], row) for row in scene.get('tracks', []))
    if not stop and prefer_pass:
        pool = sorted(pool, key=lambda tid: rails[tid].get('usage') != 'pass')
    for tid in pool:
        rail = rails[tid]
        if tid in avoid or 'none' in links.get(tid, {}).values():
            continue
        if rail.get('usage','both') not in ('both','platform' if stop else 'pass'):
            continue
        if not stop or platform(st,tid,length):
            return tid
    return fallback


def active(st, direction):
    return (st.get('station_scene') or {}).get('resolved_tracks',{}).get(direction)


def opposite_route(route, length):
    """Only send opposing trains over continuous, independently routed track."""
    points = [route.origin]+route.stations
    if not route.origin:
        points = points[1:]
    shared = []
    for sec in route.track_network.sections:
        if sec['forward_track']==sec['backward_track']:
            a,b = sec['start'],sec['end']
            shared.append((route.length-b,route.length-a) if route.direction=='backward' else (a,b))
    # A shared middle section is admissible only with holding space at
    # BOTH ends. Otherwise retain the previous double-track-only service.
    if (shared and points and route.data.get('traffic',{}).get('single_line',True)
        and min(a for a,b in shared)>points[0]['center']+length+100
        and max(b for a,b in shared)<points[-1]['center']-length-100):
        shared=[]
    runs = []
    start = 0
    for i,st in enumerate(points):
        if i and any(a < st['center']+length/2 and b > points[i-1]['center']-length/2 for a,b in shared):
            if i-start>=2:
                runs.append(points[start:i])
            start=i
    if len(points)-start>=2:
        runs.append(points[start:])
    if not runs:
        return None
    stations = max(runs,key=lambda r:r[-1]['center']-r[0]['center'])
    rev = copy(route)
    L = route.length
    rev.direction = OTHER[route.direction]
    rev._speed_cache = {}
    rev.segments = [dict(s,s=L-s['end'],end=L-s['s'],radius=-s['radius']) for s in reversed(route.segments)]
    rev.ends = [s['end'] for s in rev.segments]
    rev.grade_between = lambda a,b:-route.grade_between(L-b,L-a)
    rev.origin = dict(stations[-1],center=L-stations[-1]['center'],arrival=None)
    rev.stations = []
    clock = 0
    for a,b in reversed(list(zip(stations,stations[1:]))):
        departure = 0 if a is route.origin else a['scheduled_arrival']+(a['dwell'] if a['stop_enabled'] else 0)
        clock += max(1,b['scheduled_arrival']-departure)
        rev.stations.append(dict(a,center=L-a['center'],scheduled_arrival=clock,arrival=clock))
        if a['stop_enabled']:
            clock+=a['dwell']
    return rev


def assign(world, opposite=False, subset=None):
    route = world.game.route
    direction = route.direction
    choices = [active(st,direction) for st in route.stations]
    dense = getattr(world,'dense',False)
    for a in (world.services if subset is None else subset):
        a.tracks = [None]*len(route.stations)
        a.sidetrack = set()
        a.platform_choices = {}
        a.mirror = route.length if opposite else None
        if a.first:
            st=a.origin
            a.tracks[a.first-1]=(track(st,direction,True,a.length,[active(st,OTHER[direction])])
                                 if opposite else active(st,direction))
        for i,(_,stop,*_) in enumerate(a.schedule,a.first):
            st=route.stations[i]
            own = choices[i]
            scene = st.get('station_scene') or {}
            foreign = scene.get('stopping_tracks',{}).get(OTHER[direction],[])
            if dense:
                # The player's stopping track is not necessarily a through
                # road. Select each train's own usable rail, in both directions.
                main = track(st,direction,False,a.length,foreign,prefer_pass=True)
                if not stop:
                    own = main or own
                else:
                    avoid = [*foreign, main, choices[i]] if world.overtake else list(foreign)
                    own = (track(st,direction,True,a.length,avoid)
                           or track(st,direction,True,a.length,foreign) or own)
                    if world.overtake and own:
                        candidates = [own]
                        while True:
                            alt = track(st,direction,True,a.length,[*foreign,*candidates])
                            if not alt: break
                            candidates.append(alt)
                        a.platform_choices[i] = candidates
                        if own != choices[i] and (own != main or len(candidates)>1):
                            a.sidetrack.add(i)
            elif opposite:
                # Never divert a train to the track actually used by the player.
                own = track(st,direction,stop,a.length,[active(st,OTHER[direction])])
            elif (world.overtake and not stop and own and st['stop_enabled']
                  and st['scheduled_arrival']<=a.schedule[i-a.first][2]<=st['scheduled_arrival']+st['dwell']):
                # Give a through train a separate road where one exists.
                own=track(st,direction,False,a.length,[own,*foreign],prefer_pass=True) or own
            elif world.overtake and stop and own:
                alt = track(st,direction,True,a.length,[own,*foreign])
                if alt:
                    own = alt
                    a.sidetrack.add(i)
            if a.finish=='siding' and i==a.end-1:
                # A terminating service may use only a spare connected platform
                # of its own direction, even with automatic overtaking off.
                main=track(st,direction,True,a.length,[active(st,OTHER[direction])]) if opposite else choices[i]
                own=track(st,direction,True,a.length,[main,*foreign])
                if not own:raise ValueError(a.name+' 在'+st['name']+' 沒有相容的待避股道，請改用終到出清或其他車站')
                a.sidetrack.add(i)
            a.tracks[i]=own
        a.path = {}
        for st,tid in zip(route.stations,a.tracks):
            if tid:
                x = route.length-st['center'] if opposite else st['center']
                a.path[str(round(x*1000))] = tid
        if opposite and route.origin and not a.first:
            st=route.origin
            tid=track(st,direction,True,a.length,[active(st,OTHER[direction])])
            if tid:a.path[str(round((route.length-st['center'])*1000))]=tid
    return choices


def dispatch(world,restoring=False):
    """Build a shared constraint graph so a late inbound delays its return."""
    dense=dense_dispatch.supported(world)
    if dense:
        world.notes.append('新幹線分區排班 · 優先保留始發，區間調速不計入停站')
    groups=[]
    base=[]
    constraints=[]
    causes={}
    starts={}
    ends={}
    def bound(first,last,reason,interval=HEADWAY):
        x,t=first
        y,u=last
        constraints.append((x,y,ceil(t+interval-u-1e-7),reason))
    for w in (world,world.other):
        if w is None:continue
        route=w.game.route
        opposite=w.is_opposite
        w.dense=dense
        if dense and opposite:w.overtake=world.overtake
        choices=assign(w,opposite)
        if restoring:continue
        fleet=list(w.services)
        player=None
        if not opposite:
            player=SimpleNamespace(name='本車',length=w.game.train['length'],offset=0,tracks=choices,
                first=0,end=len(route.stations),origin=route.origin,sidetrack=set(),
                schedule=[(st['center']+w.game.train['length']/2,st['stop_enabled'],
                           st['scheduled_arrival'],st['dwell'] if st['stop_enabled'] else 0,st['name'])
                          for st in route.stations])
            fleet.insert(0,player)
        fleet.sort(key=lambda a:a.offset)
        if dense:
            write_plan(w,player,fleet,*dense_dispatch.plan(w,player,fleet))
            continue
        arr,dep={},{}
        groups.append((w,player,fleet,arr,dep))
        launching={}
        for j,a in enumerate(fleet):
            var=len(base)
            base.append((j,-1))
            dep[j,-1]=(var,a.offset)
            launching.setdefault(a.first-1,[]).append(j)
            if a is player:
                # A conflict at the first approach is not a launch conflict.
                # Keep direct departure spacing, take the rest on the line.
                base.append((j,-1))
                constraints.append((var,var+1,0,''))
                var+=1
            for i,(_,stop,t,dwell,name) in enumerate(a.schedule,a.first):
                arr[j,i]=(var,t)
                if stop:
                    base.append((j,i))
                    constraints.append((var,var+1,0,''))
                    var+=1
                dep[j,i]=(var,t+dwell)
            if a is not player:
                starts[a]=dep[j,-1]
                ends[a]=dep[j,a.end-1]
        order=launching.get(-1,[])
        for x,y in zip(order,order[1:]):
            bound(dep[x,-1],dep[y,-1],'起點發車間隔')
        for i,st in enumerate(route.stations):
            tracks={}
            for k,j in enumerate(order):
                if k:bound(arr[order[k-1],i],arr[j,i],st['name']+' 進站間隔')
                tid=fleet[j].tracks[i]
                if tid in tracks:bound(dep[tracks[tid],i],arr[j,i],st['name']+' 同股道占用')
                tracks[tid]=j
            # Insert new origins on this platform by local time. A short-turn
            # ending here still occupies its track, but has no outbound merge.
            # Keep each track's existing approach order. A through train
            # already at the platform must leave before a new origin can use it.
            starters=launching.get(i,[])
            if starters:
                # Use one merge order for both platform occupancy and departures.
                # Two independent time sorts can create cyclic headways when an
                # express catches a local at an intermediate origin.
                order=list(order)
                for j in starters:
                    slot=next((k for k,other in enumerate(order)
                               if arr.get((other,i),dep[other,-1])[1]>dep[j,-1][1]),len(order))
                    order.insert(slot,j)
                prior={}
                for j in order:
                    tid=fleet[j].tracks[i]
                    prev=prior.get(tid)
                    if prev is not None and ((prev,i) not in arr or (j,i) not in arr):
                        bound(dep.get((prev,i),dep[prev,-1]),arr.get((j,i),dep[j,-1]),st['name']+' 始發股道占用')
                    prior[tid]=j
            if i+1==len(route.stations):break
            order=[j for j in order if fleet[j].end>i+1]
            if not opposite:
                # Adjacent overtakes only, with distinct physical rails. A
                # through AI may take the main while a local waits off-line.
                for k in range(1,len(order)):
                    prev,j=order[k-1],order[k]
                    slow,fast=fleet[prev],fleet[j]
                    if fast.first>i or slow.first>i:continue
                    if i not in slow.sidetrack or slow.tracks[i]==fast.tracks[i]:continue
                    if fast is not player and fast.schedule[i-fast.first][1]:continue
                    if dep[prev,i][1]+HEADWAY>dep[j,i][1]:
                        order[k-1],order[k]=j,prev
                        if fast is not player:
                            note=st['name']+' · '+slow.name+' 待避 '+fast.name
                            if len(world.notes)<40:world.notes.append(note)
            def leave(j):return dep.get((j,i),dep[j,-1])
            for a,b in zip(order,order[1:]):
                bound(leave(a),leave(b),st['name']+' 出站匯流')
    if restoring or dense:return
    for a,start in starts.items():
        if a.source_trip:bound(ends[a.source_trip],start,'折返接續',2*a.storage['seconds'] if a.storage else 0)
    delays=[0]*len(base)
    # Queue-based longest paths. A conflicting pass order falls back to
    # conservative serialization, never an unbounded loop in the workshop.
    from collections import deque
    edges=[[] for _ in base]
    for x,y,c,why in constraints:edges[x].append((y,c,why))
    queue=deque(range(len(base)))
    pending=set(queue)
    depth=[0]*len(base)
    while queue:
        x=queue.popleft()
        pending.remove(x)
        for y,c,why in edges[x]:
            if delays[x]+c<=delays[y]:continue
            if why:causes[y]=why
            delays[y]=delays[x]+c
            depth[y]=depth[x]+1
            if depth[y]>=len(base):
                # Contradictory swaps cannot be honoured on this layout.
                if not world.overtake:raise ValueError('無法排定發車間隔，請調整班次')
                world.overtake=False
                world.notes.append('進路衝突，改用依序發車')
                return dispatch(world)
            if y not in pending:
                pending.add(y)
                queue.append(y)
    for w,player,fleet,arr,dep in groups:
        write_plan(w,player,fleet,arr,dep,delays,causes)


def write_plan(world,player,fleet,arr,dep,delays,causes):
    route=world.game.route
    opposite=world.is_opposite
    for j,a in enumerate(fleet):
        origin = a.origin or {'name':'起點','center':0}
        def cell(st,tid,arrival,departure,extra,why,stop=True):
            x=route.length-st['center'] if opposite else st['center']
            row=dict(station=st['name'],center=round(x,3),track=tid,stop=stop,
                     platform=platform(st,tid,a.length) if tid and stop else None,
                     arrival=arrival,departure=departure,extra=extra,reason=why if extra else '')
            if extra:
                world.changes.append(dict(name=a.name,**row))
            return row
        x=dep[j,-1][0]
        extra=delays[x]
        if world.adjust:a.offset+=extra
        tid=active(origin,route.direction) if not opposite else a.path.get(str(round((route.length-origin['center'])*1000)))
        if a.first:tid=a.tracks[a.first-1]
        cells=[cell(origin,tid,None,a.offset,extra,causes.get(x,''))]
        for i,(pos,stop,t,dwell,name) in enumerate(a.schedule,a.first):
            st=route.stations[i]
            x,y=arr[j,i][0],dep[j,i][0]
            extra=delays[y]-delays[x]
            if world.adjust:
                t+=delays[x]
                dwell+=extra
                a.schedule[i-a.first]=(pos,stop,t,dwell,name)
                if not opposite and a is player:
                    st['scheduled_arrival']=st['arrival']=t
                    st['predicted_arrival']+=delays[x]
                    if extra:
                        st['dwell']+=extra
                        st['dispatch_hold']=extra
                        if 'planned_dwell' in st:st['planned_dwell']+=extra
            row=cell(st,a.tracks[i],t,t+dwell,extra,causes.get(y,''),stop)
            if (world.dense and delays[x]) or (not world.dense and a is player
                    and i == 0 and delays[x]>delays[dep[j,-1][0]]):
                row['run_delay']=delays[x]
                row['reason']=causes.get(x,'區間調速')
                world.changes.append(dict(name=a.name,**row))
            cells.append(row)
        if not opposite and a is player:world.start_hold=a.offset
        else:
            cells[-1]['finish']=a.finish
            if a.source_trip:cells[0]['from_trip']=a.source_trip.name
        world.columns.append(dict(name=a.name,opposing=opposite,player=not opposite and a is player,cells=cells))
