"""Track-local repeaters of the live dispatcher and movement authority.

Build only the cab view. A second set of main block boundaries would turn
a neighbouring red aspect into a stop on the driver's route.
"""
from bisect import bisect_left, bisect_right
from traffic_dispatch import active, OTHER
from headway import MIN_GAP


def layout(g):
    """Index fixed head mounts in service coordinates. Resolve paths at display time."""
    c,r=g.world.control,g.route
    direction=r.direction
    stations=([(-1,r.origin)] if r.origin else [])+list(enumerate(r.stations))
    rows=[]
    existing={}
    for head in g._signal_controller.signals:
        if head['type'] not in ('entry','departure'):continue
        st=g._signal_controller.bound.get(head['id'])
        if not st:continue
        key=(st['index'],head['type'])
        # Keep authored heads at their real chainage, even on edited lines.
        if key not in existing or abs(head['s']-st['center'])<abs(existing[key]['s']-st['center']):
            existing[key]=head
    for i,st in stations:
        scene=st.get('station_scene') or {}
        pool=scene.get('stopping_tracks',{}).get(direction,[])
        if not pool or (len(pool)<2 and not scene.get('tracks')):continue
        links=scene.get('mainline_connections',{}).get('track_links',{})
        lo,left,right,hi=c.spans[st['center']]
        for role,edge,span in [('entry',left,left-lo),('departure',right,hi-right)]:
            incoming=role=='entry'
            if incoming and i<0:continue
            side='start' if incoming==(direction=='forward') else 'end'
            tracks=[tid for tid in pool if links.get(tid,{}).get(side)!='none']
            if not tracks:continue
            head=existing.get((i,role))
            # A single existing direction-specific mast is already sufficient.
            if len(pool)==1 and head:continue
            if not incoming and i==len(r.stations)-1 and not head:continue
            offset=min(20.,span*.45)
            s=edge+(-offset if incoming else offset)
            if head and lo<=head['s']<=hi:s=head['s']
            elif head:
                # A remote station signal protects the common approach.
                # Give the separate tracks their own indication at the split.
                head=None
            if 0<=s<=r.length:
                rows.append((s,role,i,tracks,head and head['id']))
    net=r.track_network
    used=set()
    for p in c.pairs:
        for key in ('first','last'):used.add(p[key])
        rows.append((max(0.,p['start']-12),'split',p,None,None))
        rows.append((p['leave']-min(12.,(p['leave']-p['enter'])/2),'merge',p,None,None))
    # Standalone crossovers (including changes of the primary running rail)
    # may not form a complete dispatchable siding.
    for x in net.crossovers:
        if x['id'] in used:continue
        start,end=x['s'],x['s']+x['length_m']
        a,b=x['from_track'],x['to_track']
        if direction=='backward':start,end,a,b=r.length-end,r.length-start,b,a
        before=net.at(start+.001,direction)
        main=before['active_track']
        if main not in (a,b):continue
        if a!=main and x['double']:a,b=b,a
        other=b if a==main else a
        if other==before[OTHER[direction]+'_track'] and a!=main:continue
        dest=net.at(end-.001,direction)['active_track']
        rows.append((max(0.,start-12),'points',dict(first=x['id'],main=main,via=other,
                     start=start,end=end,destination=dest if dest in (a,b) else main,
                     returning=a!=main),None,None))
    # Some routes shift the running rail at a layout transition without
    # an explicit crossover object. A count change can just renumber rails.
    for k,(lo,hi) in enumerate(zip(net.window_starts,net.window_ends)):
        if direction=='backward':lo,hi=r.length-hi,r.length-lo
        a,b=net.at(lo,direction),net.at(hi,direction)
        src,dest=a['active_track'],b['active_track']
        if src==dest or a['count']!=b['count']:continue
        if any(role in ('points','split','merge') and p['start']<=hi and p['end']>=lo
               for _,role,p,_,_ in rows):continue
        rows.append((max(0.,lo-12),'points',dict(first=f'layout-{k}',main=src,via=dest,
                     start=lo,end=hi,destination=dest,returning=False),None,None))
    rows.sort(key=lambda x:x[0])
    return [x[0] for x in rows],rows


def cab_aspect(g,s,end):
    if g.done or g.failure or g.emergency:return 'red','行車停止'
    if g.s>=s:return 'red','本車已通過'
    if g.t<g.world.start_hold:return 'red','始發待發'
    c=g.world.control
    if s-20<=c.stops.get('',float('inf'))<=end+MIN_GAP:
        return 'red',c.detail.get('','進路鎖定')
    target=g.world.target()
    if target and s-20<=target['s']<=end+MIN_GAP:return 'red',target['name']
    obstruction=g.incidents.obstruction()
    if obstruction and s-20<=obstruction['s']<=end:return 'red','前方軌道有障礙'
    return 'green','本車進路開通'


def ai_aspect(g,a,s,end,role,index=None):
    m=a.motion
    if m.s>=s:return 'red',a.name+' 已進入，等待出清'
    stop=g.world.control.stops.get(a.name)
    if stop is not None and stop<=end:return 'red',a.name+' 等待聯鎖放行'
    if m.status=='dwell' and m.yield_to is not None:
        return 'red',a.name+' 待避 '+(m.yield_to or '本車')
    if m.status in ('dwell','held','terminal') or m.yard:
        return 'red',a.name+' '+m.control
    if role=='departure' and a.first<=index<a.end:
        j=index-a.first
        if m.index<=j and a.schedule[j][1]:return 'red',a.name+' 尚未完成停靠'
    return m.signal,a.name+' '+m.control


def view(g,objects):
    w=g.world
    c=w.control
    if not hasattr(c,'signal_layout'):c.signal_layout=layout(g)
    positions,rows=c.signal_layout
    ahead=rows[bisect_left(positions,g.s-50):bisect_right(positions,g.s+5000)]
    if not ahead:return objects
    direction=g.route.direction
    authored={o['id']:o for o in objects if o['kind']=='signal'}
    trains=[a for a in w.services if a.motion.status in ('running','dwell','held','terminal')
            and a.motion.yard!='park' and g.s-5100<=a.motion.s<=g.s+7500]
    added=[]
    seen=set()
    def emit(s,role,group,tid,own,aspect,reason,label,source=None,**fields):
        key=(role,group,tid)
        if key in seen:return
        seen.add(key)
        if source is not None:
            obj=source
            # Never open an authored red, dark, warning or failed signal.
            if aspect=='red' and obj['aspect'] not in ('red','off'):
                obj.update(aspect=aspect,aspect_reason=reason,aspect_source='interlocking')
        else:
            obj=dict(id=f'@rail:{direction}:{role}:{group}:{tid}',kind='signal',type=role,
                     control='interlocking',s=s,side='left',height=4.65,direction=direction,
                     name=label,aspect=aspect,aspect_source='interlocking',aspect_reason=reason)
            added.append(obj)
        obj.update(track_id=tid,on_path=own,track_label=label,**fields)

    for s,role,data,tracks,head_id in ahead:
        if role in ('entry','departure'):
            i=data
            st=g.route.origin if i<0 else g.route.stations[i]
            center=st['center']
            begin,left,right,end=c.spans[center]
            own=active(st,direction)
            for tid in tracks:
                path=tid==own
                code='進站' if role=='entry' else '出發'
                other=c.locks.get(f"{st['name']} {tid} #{i}")
                if other in c.opposing:
                    aspect,reason='red','對向列車占用股道'
                elif path:
                    aspect,reason=cab_aspect(g,s,right if role=='entry' else end)
                    if other in c.fleet and c.fleet[other].motion.s>=s:
                        aspect,reason='red',other+' 占用股道'
                    if role=='departure' and i>=0:
                        if i==len(g.route.stations)-1:
                            aspect,reason='red','本班終點'
                        elif i>=g.index and st['stop_enabled']:
                            aspect,reason='red','本車尚未完成停靠'
                        elif i==g.index-1 and (g.doors or g.t<g.release):
                            aspect,reason='red','等待關門與發車'
                    if role=='departure' and w.exit_lock and w.exit_lock[0]==right:
                        aspect,reason='red',w.exit_lock[1]+' 出站中，等待車尾出清'
                else:
                    a=max((a for a in trains if a.first-1<=i<a.end and i>=0 and a.tracks[i]==tid
                           and begin-5000<=a.motion.s and a.motion.s-a.length<=end+MIN_GAP
                           and (a.first+a.motion.index>=i or a.name==other)),
                          key=lambda a:a.motion.s,default=None)
                    if a is None:aspect,reason='red','尚無同向進路'
                    else:aspect,reason=ai_aspect(g,a,s,end,role,i)
                emit(s,role,i,tid,path,aspect,reason,tid+' '+code,
                     authored.get(head_id) if path else None,station_center=center,station_name=st['name'])
            continue
        p=data
        split=role=='split'
        merge=role=='merge'
        switch=p['last'] if merge else p['first']
        route=p.get('key')
        diverted=route in c.assignments.get('',[])
        rail=p['via'] if merge and diverted else p['main']
        end=p['enter'] if split else p['end']
        owner=c.locks.get(switch)
        # Use the actual reserved movement. Never grant both merging rails.
        selected=owner if owner is not None else ''
        if selected=='' and owner is None:
            approaching=[a for a in trains if a.motion.status in ('running','held') and g.s<a.motion.s<=end+a.length+MIN_GAP
                         and a.motion.s>=s-1500 and a.schedule[-1][0]>=s]
            if approaching:selected=max(approaching,key=lambda a:a.motion.s).name
        via=route in c.assignments.get(selected,[])
        allocated=p['via'] if merge and via else p['main']
        dest=p.get('destination',p['via'] if split and via else p['main'])
        roads=[p['main']]
        if merge or p.get('returning'):
            opp=g.route.track_network.at(s,direction)[OTHER[direction]+'_track']
            if p['via']!=opp or diverted or via:roads.append(p['via'])
        for tid in roads:
            path=tid==rail
            if (switch in c.holds or owner in c.opposing or
                (via and c.locks.get('借線 '+str(route)) in c.opposing)):
                aspect,reason='red','道岔調度停車或對向鎖定'
            elif tid!=allocated:
                aspect,reason='red','匯流區尚未開通'
            elif selected in c.fleet:
                aspect,reason=ai_aspect(g,c.fleet[selected],s,end,role)
            else:
                aspect,reason=cab_aspect(g,s,end)
            code=('匯流' if merge or p.get('returning') else '分歧')
            label=tid+(' → '+dest if dest!=tid else ' 直行')
            emit(s,role,switch,tid,path,aspect,reason,label,switch_id=switch,
                 destination=dest,junction=code,reserved_for=selected if tid==allocated else None)
    return sorted(objects+added,key=lambda o:o['s'])[:300]
