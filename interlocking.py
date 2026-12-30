"""Interlocked routes. Coordinates are distances in the player's direction.
A turnout can change before approach locking. The last axle releases it.
"""
from bisect import bisect_right
from copy import deepcopy
from math import inf
import shunting
from headway import envelope, MIN_GAP
from traffic_dispatch import active, platform, OTHER

PLAYER=''
ACTIVE=('running','held','dwell','terminal')


def boundary_points(route, platforms, service=None):
    """The same 2/3/2 storage-road definitions as track_network.js."""
    edits=route.data.get('track_boundary_overrides',{})
    sections=route.track_network.sections
    segments=route.data['segments']
    i=0
    while i<len(sections):
        a=sections[i]
        if a['count']!=3 or a['forward_track']==a['backward_track']:
            i+=1
            continue
        j=i
        while j+1<len(sections) and all(sections[j+1][k]==a[k] for k in ('count','forward_track','backward_track')):
            j+=1
        left,right=a['start'],sections[j]['end']
        spare=next(t for t in ('L1','L2','L3') if t not in (a['forward_track'],a['backward_track']))
        for side,n in [('start',i-1),('end',j+1)]:
            if not 0<=n<len(sections):continue
            low=sections[n]
            if low['count']!=2 or low['forward_track']==low['backward_track']:continue
            first=side=='start'
            length=min((a if first else sections[j])['transition_m'],low['transition_m'],(right-left)/4)
            for x,y in platforms:
                if x<right and y>left:length=min(length,x-left if first else right-y)
            if length<10:continue
            direction=service or route.direction
            key=f"B:{segments[i].get('id') or i+1}:{segments[j].get('id') or j+1}:{side}:{direction}"
            edit=edits.get(key,{})
            if edit.get('disabled'):continue
            main=a[direction+'_track']
            row=dict(s=left if first else right-length,length_m=length,from_track=main if first else spare,
                     to_track=spare if first else main,double=False)
            row.update(edit)
            row.update(id=f'B{i+1}-{j+1}:{side}:{direction}',boundary=True)
            yield row
        i=j+1


def throats(route,train,mode):
    """Produce the actual approach, platform and departure boundaries."""
    from engine import platform_length
    net=route.track_network
    reverse=route.direction=='backward'
    boxes=[]
    for st in ([route.origin] if route.origin else [])+route.stations:
        c=route.length-st['center'] if reverse else st['center']
        size=platform_length(st,train,route,mode)
        l,r=c-size/2,c+size/2
        scene=st.get('station_scene') or {}
        for deck in scene.get('platforms',[]):
            mid=c+deck.get('center_shift_m',0)
            half=(deck.get('length_m') or size)/2
            l,r=min(l,mid-half),max(r,mid+half)
        boxes.append((l,r,st,scene.get('mainline_connections',{})))
    boxes.sort(key=lambda b:b[0])
    spans={}
    for i,(l,r,st,links) in enumerate(boxes):
        before,after=net.station_distances(links,l,r,boxes[i-1][1] if i else None,
                                             boxes[i+1][0] if i+1<len(boxes) else None)
        if not links.get('enabled'):before=after=0.
        spans[st['center']]=((route.length-r-after,route.length-r,route.length-l,route.length-l+before)
                             if reverse else (l-before,l,r,r+after))
    return spans,[(l,r) for l,r,_,_ in boxes]


def routes(route,spans,platforms):
    """Pair a divergent edge with a reachable return to the directional main."""
    net=route.track_network
    rev=route.direction=='backward'
    points=[]
    for x in list(net.crossovers)+list(boundary_points(route,platforms)):
        if x['id'].startswith('B') and x['id'][1:].isdigit() and x not in route.data.get('track_crossovers',[]):continue
        s,t=x['s'],x['s']+x['length_m']
        a,b=x['from_track'],x['to_track']
        if rev:s,t,a,b=route.length-t,route.length-s,b,a
        if any(s<end-.001 and t>begin+.001 for begin,_,_,end in spans.values()):continue
        for f,to in ([(a,b),(b,a)] if x['double'] else [(a,b)]):
            points.append(dict(start=s,end=t,src=f,dst=to,id=x['id'],boundary=x.get('boundary',False)))
    points.sort(key=lambda p:p['start'])
    pairs=[]
    for i,x in enumerate(points):
        a,b=x['src'],x['dst']
        if net.at(x['start']+.001,route.direction)['active_track']!=a:continue
        for y in points[i+1:]:
            if y['start']<x['end']+MIN_GAP*2 or y['src']!=b or y['dst']!=a:continue
            lo,hi=x['start'],y['end']
            if any(lo<end-.001 and hi>begin+.001 for begin,_,_,end in spans.values()):break
            if rev:lo,hi=route.length-hi,route.length-lo
            sections=net.sections[bisect_right(net.ends,lo+.0001):bisect_right(net.ends,hi-.0001)+1]
            if not sections or any(sec[route.direction+'_track']!=a or int(b[1:])>sec['count'] for sec in sections):break
            # A diagonal crossing an opposing main needs the same protection
            # as running on it, even if it exits on a spare rail.
            low,high=sorted((int(a[1:]),int(b[1:])))
            shared=any(low<=int(sec[OTHER[route.direction]+'_track'][1:])<=high for sec in sections)
            pairs.append(dict(key=str(len(pairs)),start=x['start'],enter=x['end'],leave=y['start'],end=y['end'],
                              main=a,via=b,first=x['id'],last=y['id'],shared=shared,
                              entry_boundary=x['boundary'],exit_boundary=y['boundary']))
            break
    return pairs


class Interlocking:
    def __init__(self,w):
        self.w=w
        self.g=g=w.game
        self.r=r=g.route
        self.spans,platforms=throats(r,g.train,g.mode)
        self.pairs=routes(r,self.spans,platforms)
        self.assignments={}
        self.holds=set()
        self.locks={}
        self.stops={}
        self.detail={}
        self.serial=0
        self.changes=0
        self.fleet={a.name:a for a in w.services}
        self.opposing={a.name:a for a in w.other.services} if w.other else {}
        self.stations={str(i):st for i,st in enumerate(r.stations)
                       if len((st.get('station_scene') or {}).get('stopping_tracks',{}).get(r.direction,[]))>1}
        self.station_centers=sorted(st['center'] for st in self.stations.values())
        self.tokens=[]
        if self.opposing:
            for seg in r.track_network.sections:
                if seg['forward_track']!=seg['backward_track']:continue
                l,h=seg['start'],seg['end']
                if r.direction=='backward':l,h=r.length-h,r.length-l
                self.tokens.append((l,h))
            merged=[]
            for l,h in sorted(self.tokens):
                if merged and l<=merged[-1][1]+max([g.train['length']]+[a.length for a in self.fleet.values()])+80:
                    merged[-1]=(merged[-1][0],h)
                else:merged.append((l,h))
            self.tokens=merged
        for a in self.fleet.values():
            if a.routing=='siding':
                for p in self.pairs:
                    if p['start']>=a.start and p['end']<=a.schedule[-1][0] and not p['shared'] and self.fits(a.length,p) and not self.overlap(a.name,p):
                        self.assignments.setdefault(a.name,[]).append(p['key'])
        self.turns=any(a.source_trip for group in (self.fleet,self.opposing) for a in group.values())
        self.reservations={}
        self.enabled=bool(self.pairs or self.stations or self.tokens or self.turns)
        self.update()

    @staticmethod
    def fits(length,p):
        return p['leave']-p['enter']>=length+2*MIN_GAP

    def overlap(self,key,p):
        return any(x['key']!=p['key'] and p['start']<x['end'] and p['end']>x['start'] for x in self.path(key))

    def path(self,key):
        return [self.pairs[int(i)] for i in self.assignments.get(key,[])]

    def position(self,key):
        if key==PLAYER:return self.g.s,self.g.train['length'],self.g.v
        a=self.fleet.get(key) or self.opposing[key]
        return a.motion.s,a.length,a.motion.v

    def approach(self,key):
        s,length,v=self.position(key)
        if key==PLAYER:
            train=self.g.train
        else:
            a=self.fleet.get(key) or self.opposing[key]
            train=a.train_view(self.g.environment)
        route=self.w.other.game.route if key in self.opposing else self.r
        grade=route.grade_between(max(0,s-.5),min(route.length,s+.5))
        return max(35.,envelope(train,v,grade)[3]+15.)

    def track(self,key,s):
        for p in self.path(key):
            if p['start']<=s<=p['end']:
                if s<p['enter']:return p['main']+' → '+p['via']
                if s>p['leave']:return p['via']+' → '+p['main']
                return p['via']
        x=self.r.length-s if key in self.opposing else s
        i=bisect_right(self.station_centers,x)
        for center in self.station_centers[max(0,i-1):i+1]:
            _,l,r,_=self.spans[center]
            if l<=x<=r:
                if key:
                    a=self.fleet.get(key) or self.opposing[key]
                    tid=a.path.get(str(round(center*1000)))
                else:
                    st=next(t for t in self.stations.values() if t['center']==center)
                    tid=active(st,self.r.direction)
                if tid:return tid
        if key in self.opposing:
            return self.r.track_network.at(self.r.length-s,self.r.direction)[OTHER[self.r.direction]+'_track']
        return self.r.track_network.at(s,self.r.direction)['active_track']

    def separate(self,a,b):
        """Release following protection only when the whole train is clear."""
        for key,other in ((a,b),(b,a)):
            if key not in self.assignments:continue
            s,length,_=self.position(key)
            for p in self.path(key):
                if p['enter']<=s-length and s<p['leave']:
                    if not any(x['via']==p['via'] and x['start']<=s and x['end']>=s-length for x in self.path(other)):
                        return True
        return False

    def live(self,player=True):
        keys=([PLAYER] if player else [])
        return keys+[k for group in (self.fleet,self.opposing) for k,a in group.items() if a.motion.status in ACTIVE]

    def reserve_shunt(self,b):
        p=b.storage or shunting.plan(self,b)
        self.reservations[b.name]=(p['low'],p['high'])

    def admit(self,a):
        if not self.reservations:return True
        lo,hi=a.start-a.length,a.start
        if a.mirror:lo,hi=self.r.length-hi,self.r.length-lo
        return all(hi<x-MIN_GAP or lo>y+MIN_GAP for x,y in self.reservations.values())

    def update(self,player=True):
        self.player_present=player
        self.reservations={}
        if not self.enabled:return
        live=self.live(player)
        positions={key:self.position(key) for key in live}
        prior_stops=self.stops
        self.stops={}
        self.detail={}
        old=self.locks
        self.locks={}
        approach={}
        def deny(k,s,why):
            if s<self.stops.get(k,inf):
                self.stops[k]=s
                self.detail[k]=why
        def gate(label,lo,hi,users,same_direction=False,hold=False):
            candidates=[]
            for k in users:
                x,length,v=positions[k]
                a,b=(self.r.length-hi,self.r.length-lo) if k in self.opposing else (lo,hi)
                if k and (self.fleet.get(k) or self.opposing[k]).schedule[-1][0]<a:continue
                if x-length>b+MIN_GAP:continue
                d=a-x
                if d>40000:continue
                if k not in approach:approach[k]=self.approach(k)
                inside=x>=a
                # Keep a denied approach visible during braking. Its computed
                # braking distance shrinks faster than the distance to the points.
                if (not inside and d>approach[k] and old.get(label)!=k
                        and not hold and prior_stops.get(k)!=a-5):continue
                candidates.append((not inside,k!=old.get(label),d,k,a))
            if not candidates:return
            candidates.sort()
            owner=candidates[0][3]
            if not hold:self.locks[label]=owner
            for outside,_,dist,k,a in candidates:
                if not outside:continue
                if hold or (owner!=k and not (same_direction and (k in self.opposing)==(owner in self.opposing))):
                    deny(k,a-5,label+' '+('調度停車' if hold else '由 '+(owner or '本車')+' 鎖定'))
        # Lock the selected platform and the conflicting station throat from
        # approach to tail clearance. Independent platform tracks stay usable.
        if self.stations:
            for idx,st in self.stations.items():
                lo,left,right,hi=self.spans[st['center']]
                groups={}
                for k in live:
                    x,length,v=positions[k]
                    a,b=(self.r.length-hi,self.r.length-lo) if k in self.opposing else (lo,hi)
                    if x-length>b+MIN_GAP or a-x>40000:continue
                    if k in self.opposing:
                        tid=self.opposing[k].path.get(str(round(st['center']*1000)))
                    else:tid=self.fleet[k].tracks[int(idx)] if k else active(st,self.r.direction)
                    if tid:groups.setdefault(tid,[]).append(k)
                for tid,keys in groups.items():
                    label=st['name']+' '+tid+' #'+idx
                    gate(label,lo,hi,keys,True)
        for i,(lo,hi) in enumerate(self.tokens):
            gate('單線 '+str(i+1),lo,hi,live,True)
        for p in self.pairs:
            idx=p['key']
            users=[k for k in live if k not in self.opposing]
            diverted=[k for k in users if idx in self.assignments.get(k,[])]
            if p['shared'] and diverted:
                gate('借線 '+idx,p['start'],p['end'],diverted+[k for k in live if k in self.opposing],True)
            for side,lo,hi in [('first','start','enter'),('last','leave','end')]:
                name=p[side]
                if name in self.holds or diverted:
                    gate(name,p[lo],p[hi],users,hold=name in self.holds)
        if self.turns:
            for key in live:
                if not key:continue
                a=self.fleet.get(key) or self.opposing[key]
                if a.storage:
                    if a.motion.yard:
                        p=a.storage
                        self.locks[p['key']+' L2']=key
                        for point in p['points']:self.locks[point]=key
                        if a.motion.yard!='park':
                            self.reserve_shunt(a)
                            users=[k for k in live if k!=key and (k in self.opposing)==bool(a.mirror)]
                            gate(p['key']+' 儲車軌調車',p['low'],p['high'],users,hold=True)
                        for k in live:
                            if k!=key and any(leg['first'] in p['points'] or leg['last'] in p['points'] for leg in self.path(k)):
                                gate('儲車軌占用',p['low'],p['high'],[k],hold=True)
                    continue
                if a.return_trip:
                    # Protect the arrival side against followers even while
                    # the opposite main is still draining a through train.
                    b=a.return_trip
                    p=shunting.plan(self,b)
                    if a.motion.s<(self.r.length-p['high'] if a.mirror else p['low']):continue
                    users=[k for k in live if k!=key and (k in self.opposing)==bool(a.mirror)]
                    gate('折返 '+key,p['low'],p['high'],users,hold=True)
                if shunting.moving(a):
                    self.reserve_shunt(a)
                    p=shunting.plan(self,a)
                    label=p['switch'] or '調車 '+key
                    self.locks[label]=key
                    gate(label,p['low'],p['high'],[k for k in live if k!=key],hold=True)
        if old!=self.locks:self.serial+=1

    def reverse_floor(self):
        # Reverse is for minor stopping corrections. Do not back onto a
        # shared section after the direction lock has already been released.
        if not self.opposing:return -inf
        length=self.g.train['length']
        ends=[hi for _,hi in self.tokens]
        ends.extend(p['end'] for p in self.path(PLAYER) if p['shared'])
        return max((hi+length+MIN_GAP+.01 for hi in ends
                    if self.g.s-length>hi+MIN_GAP),default=-inf)

    def target(self):
        if PLAYER not in self.stops:return None
        return dict(id='route:lock',kind='traffic',name=self.detail[PLAYER],s=self.stops[PLAYER],speed=0.)

    def choices(self,st,key):
        scene=st['station_scene']
        d=self.r.direction
        pool=scene['stopping_tracks'][d]
        links=scene.get('mainline_connections',{}).get('track_links',{})
        rails={'T0':scene.get('main_track',{})}
        rails.update((t['id'],t) for t in scene['tracks'])
        i=self.r.stations.index(st)
        if key:
            a=self.fleet[key]
            if not a.first<=i<a.end or (i==a.end-1 and a.finish=='siding'):return []
            stop=a.schedule[i-a.first][1]
        else:stop=st['stop_enabled']
        length=self.position(key)[1]
        current=active(st,d)
        # Switching a platform is allowed only on a connected approach.
        sides=['start','end'] if i+1<len(self.r.stations) else (['start'] if d=='forward' else ['end'])
        def compatible(t):
            for side in sides:
                link=links.get(t,{}).get(side,'auto')
                main=links.get(current,{}).get(side,'auto')
                if link=='none' or link!='auto' and main!='auto' and link!=main:return False
            return True
        return [t for t in pool if compatible(t) and
                rails[t].get('usage','both') in ('both','platform' if stop else 'pass')
                and (not stop or platform(st,t,length))]

    def change(self,request):
        if self.g.done:raise ValueError('班次已結束')
        if request.get('serial')!=self.serial:raise ValueError('聯鎖狀態已更新，請再確認進路')
        key=request.get('train','')
        if not isinstance(key,str) or key and key not in self.fleet:raise ValueError('找不到列車')
        if key and self.fleet[key].motion.status=='finished':raise ValueError('該車已終到出清')
        cmd=request.get('action')
        idx=request.get('id')
        if not isinstance(idx,str):raise ValueError('進路編號無效')
        if cmd=='platform':
            st=self.stations.get(idx)
            tid=request.get('track')
            if not st or tid not in self.choices(st,key):raise ValueError('股道用途、進路銜接或月台長度不適用')
            begin,_,_,end=self.spans[st['center']]
            if any(owner==key and label.endswith(' #'+idx) for label,owner in self.locks.items()):
                raise ValueError('站場進路已鎖定')
            if self.position(key)[0]+self.approach(key)>=begin:raise ValueError('已接近或通過站場，進路鎖定')
            i=int(idx)
            for k in self.live():
                if k==key:continue
                x,length,_=self.position(k)
                if k in self.opposing:
                    other=self.opposing[k].path.get(str(round(st['center']*1000)))
                    rear,x=self.r.length-x,self.r.length-x+length
                else:
                    other=self.fleet[k].tracks[i] if k else active(st,self.r.direction)
                    rear=x-length
                if other==tid and (self.locks.get(st['name']+' '+tid+' #'+idx)==k or
                                   rear<=end and x+self.approach(k)>=begin):
                    raise ValueError('目標股道已有列車占用或鎖定')
            if not key and any(a.finish=='siding' and i==a.end-1 and a.tracks[i]==tid and a.motion.status!='finished'
                               for a in self.fleet.values()):
                raise ValueError('該股道已預留給終到待避列車')
            if key:
                a=self.fleet[key]
                a.tracks[i]=tid
                a.path[str(round(st['center']*1000))]=tid
            else:
                scene=deepcopy(st['station_scene'])
                scene['resolved_tracks'][self.r.direction]=tid
                self.g.incidents._commit_station_track(st,scene)
                self.g.incidents._remember_stations()
            for a in self.fleet.values():
                if a.first<=i<a.end and a.schedule[i-a.first][1] and a.tracks[i] and a.tracks[i]!=active(st,self.r.direction):
                    a.sidetrack.add(i)
                else:a.sidetrack.discard(i)
        elif cmd in ('straight','divert','hold','release'):
            p=next((p for p in self.pairs if p['key']==idx),None)
            if not p:raise ValueError('找不到連通的橫渡軌')
            if key and p['end']>self.fleet[key].schedule[-1][0]:raise ValueError('此道岔超出列車行駛區間')
            if cmd in ('hold','release'):
                if cmd=='release':self.holds.discard(p['first'])
                else:
                    self.check_points(p)
                    self.holds.add(p['first'])
            else:
                if self.position(key)[0]+self.approach(key)>=p['start']:raise ValueError('已接近或通過道岔，無法切換')
                self.check_points(p)
                selected=self.assignments.setdefault(key,[])
                if cmd=='divert':
                    if self.overlap(key,p):raise ValueError('進路重疊，請先取消衝突進路')
                    if not self.fits(self.position(key)[1],p):raise ValueError('側線容納不下全編組')
                    if idx not in selected:selected.append(idx)
                elif idx in selected:selected.remove(idx)
        else:raise ValueError('道岔指令無效')
        self.serial+=1
        self.changes+=1
        self.update()
        self.w.observe()
        self.w.protect()
        if self.g.safety.enabled:self.g.safety.refresh(force=True)

    def check_points(self,p):
        if p['first'] in self.locks or p['last'] in self.locks or '借線 '+p['key'] in self.locks:
            raise ValueError('進路已鎖定，請等待車尾出清')
        for k in self.live():
            s,length,_=self.position(k)
            if k in self.opposing:
                if not p['shared']:continue
                lo,hi=self.r.length-p['end'],self.r.length-p['start']
            else:lo,hi=p['start'],p['end']
            if s-length<=hi+MIN_GAP and s+self.approach(k)>=lo:
                raise ValueError('列車已接近或占用進路，須等車尾出清')

    def panel(self,key=''):
        if key and key not in self.fleet:raise ValueError('找不到列車')
        s,length,v=self.position(key)
        stations=[]
        for idx,st in self.stations.items():
            if self.spans[st['center']][3]<s-length:continue
            choices=self.choices(st,key)
            if len(choices)<2:continue
            tid=self.fleet[key].tracks[int(idx)] if key else active(st,self.r.direction)
            stations.append(dict(id=idx,name=st['name'],s=st['center'],track=tid,choices=choices,
                                 approach=self.spans[st['center']][0]))
        return dict(serial=self.serial,train=key,s=s,stations=stations,pairs=[p for p in self.pairs if not key or (p["start"]>=self.fleet[key].start and p["end"]<=self.fleet[key].schedule[-1][0])],
                    selected=self.assignments.get(key,[]),holds=sorted(self.holds),locks=self.locks)

    def state(self):
        return dict(enabled=self.enabled,serial=self.serial,changes=self.changes,track=self.track('',self.g.s),
                    path=self.path(''),locks=self.locks,reason=self.detail.get(''),stop=self.stops.get(''),
                    tokens=len(self.tokens))

    def snapshot(self):
        return dict(locks=self.locks,stops=self.stops,holds=sorted(self.holds),routes=self.assignments,changes=self.changes,serial=self.serial)

    def restore(self,data):
        if data is not None:
            self.locks=data['locks']
            self.stops=data.get('stops',{})
            self.holds=set(data['holds'])
            self.assignments=data['routes']
            self.changes=data['changes']
            self.serial=data['serial']
        self.update()
