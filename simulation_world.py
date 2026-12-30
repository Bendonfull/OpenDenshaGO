"""Two independently protected directions, in metres and game seconds."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, asdict
import math
from headway import spacing, envelope, follow_speed, MIN_GAP as GAP
from interlocking import Interlocking
from types import SimpleNamespace
from traffic_dispatch import dispatch, opposite_route, active, assign, HEADWAY
from traffic_calendar import (SECONDS, manual, number, published, apply_calls, repeat_config, repeat_row)
import shunting
import storage_tracks
import dispatch_orders
import traffic_guidance


from traffic_sections import section, selected, terminal, release_time
from braking import effective_deceleration
from environment import effective_dynamics, traction_acceleration
from safety_profiles import resolved_settings, warning_sequence

ACTIVE=('running','dwell','held','terminal')


def incident_clearance(st):
    # A skip brings the player's target forward, but the follower was
    # dispatched against the old timetable. Preserve its original margin.
    arr=st['scheduled_arrival']
    dwell=st['dwell'] if st['stop_enabled'] else 0
    return max(arr+st.get('original_dwell',dwell),
               st.get('operational_departure',st.get('operational_arrival',arr)+dwell))


@dataclass
class Motion:
    status:str='waiting'
    s:float=0.
    v:float=0.
    index:int=0
    release:float=0.
    actual_start:float|None=None
    arrival:float|None=None
    delay:float=0.
    control:str='待發'
    signal:str='green'
    target_speed:float=0.
    yard:str=''
    travel:float=0.
    order_at:int=-1
    order_seconds:int=0
    order_until:float=0.
    yield_to:str|None=None
    yield_until:float=0.
    exit_station:int=-1
    pass_at:int=-1
    served:list|None=None
    expired:list|None=None


class Service:
    def __init__(self,world,row,index):
        from engine import TRAINS,departure_position
        if not isinstance(row,dict):raise ValueError('AI 班次格式錯誤')
        g=world.game
        self.name=row.get('name',f'AI-{index+1:02}')
        if not isinstance(self.name,str) or not self.name.strip() or len(self.name)>(28 if world.is_opposite else 24):
            raise ValueError('AI 車次名稱需要 1～24 個字')
        self.name=self.name.strip()
        self.routing=row.get('routing','main')
        if self.routing not in ('main','siding'):raise ValueError('AI 道岔模式無效')
        self.world=world
        self.offset=number(row.get('offset'),-SECONDS,SECONDS,'AI 發車秒差')
        self.id=row.get('train') or g.train_id
        if not isinstance(self.id,str) or self.id not in TRAINS:raise ValueError('找不到 AI 車型')
        self.base=TRAINS[self.id]
        regular=g.route.data.get('_regular_calls',{})
        active=g.route.data.get('_active_trip') or {}
        if active.get('special')=='night':
            self.base=dict(self.base,_regular_cap=active['regular_limit'])
        self.length=self.base['length']
        self.first,self.end,self.origin=section(g.route,row)
        self.finish,self.extra=terminal(row)
        self.storage=None
        self.source_trip=None
        self.return_trip=None
        self.ordinal=None
        self.start=(self.origin['center']+self.length/2 if self.first else departure_position(g.route,self.base))
        if self.start<self.length:raise ValueError(self.name+' 起站無法容納全編組')
        self.profile=resolved_settings(g.route.data,self.base)
        self.motion=Motion(s=self.start)
        self.schedule=[]
        mode=row.get('pattern','route')
        if mode not in ('route','all','express','custom'):raise ValueError('AI 停站方式無效')
        stops=row.get('stops',[])
        if not isinstance(stops,list) or not all(isinstance(k,str) for k in stops):
            raise ValueError('AI 停靠站清單格式錯誤')
        stops=set(stops)
        pace=number(row.get('pace',100),70,160,'AI 運轉時分比例')/100
        dwell=row.get('dwell')
        if dwell is not None:dwell=number(dwell,0,600,'AI 停站秒數')
        previous=0.
        if self.first:
            previous=self.origin['scheduled_arrival']+(self.origin['dwell'] if self.origin['stop_enabled'] else 0.)
        departure=self.offset
        for i in range(self.first,self.end):
            st=g.route.stations[i]
            last=i==self.end-1
            call,seconds=regular.get(world.ids.get(st['center']),(st['stop_enabled'],st['dwell']))
            stop=last or mode=='all' or (mode=='route' and call) or (
                mode=='custom' and world.ids.get(st['center']) in stops)
            position=st['center']+self.length/2
            if position>g.route.length or position<=self.start:raise ValueError(self.name+' 編組長度不適用這段路線')
            base=st.get('scheduled_arrival') or st.get('arrival') or previous+60
            due=departure+max(1.,base-previous)*pace
            wait=(seconds if dwell is None else dwell) if stop else 0.
            self.schedule.append((position,stop,due,wait,st['name']))
            previous=base+(st['dwell'] if st['stop_enabled'] else 0.)
            departure=due+wait
        apply_calls(self,world,row)
        pos,_,due,wait,label=self.schedule[-1]
        self.schedule[-1]=(pos,True,due,wait+self.extra,label)
        self.return_spec=dict(train=self.id,pattern='custom',pace=pace*100,dwell=dwell,
            stops=[world.ids[g.route.stations[self.first+j]['center']] for j,r in enumerate(self.schedule[:-1])
                   if r[1] and world.ids.get(g.route.stations[self.first+j]['center'])]) if self.finish=='turnback' else None
        self.index_stops()
        self.reductions=world.reductions(self.id,self.base)
        self.red_x=[r[0] for r in self.reductions]
        self.dynamics_key=None

    def index_stops(self):
        self.station_ahead=[0.]*len(self.schedule)
        for i in reversed(range(len(self.schedule))):
            pos,stop,*_=self.schedule[i]
            self.station_ahead[i]=pos if stop else self.station_ahead[i+1]

    def train_view(self,env):
        if not env.config['enabled']:return self.base
        front=self.mirror-self.motion.s+self.length if self.mirror else self.motion.s
        exposure=env.profile.average(front,self.length) if env.profile else 1.
        key=env.weather,round(exposure,2)
        if key!=self.dynamics_key:
            self.dynamics=effective_dynamics(self.base,env.config,0,env.weather,self.id,exposure)
            self.dynamics_key=key
        return self.dynamics

    def advance(self,w,now,dt,leader):
        m=self.motion
        if m.status=='finished':return
        if m.status=='waiting':
            if now<self.offset-1e-8:return
            if leader and w.endpoint(self.start,leader[0])[0]<=self.start+1:
                m.control='待發閉塞';return
            m.actual_start=now
            m.status='running'
        if m.status in ('dwell','terminal'):
            if now<m.release-1e-8:return
            if m.status=='terminal':
                if self.return_trip:
                    m.control='折返待放行'
                    return
                m.status='finished'
                m.control='已出清'
                return
            m.status='running'
        route=w.game.route
        train=self.train_view(w.game.environment)
        grade=route.grade_between(max(0,m.s-.5),min(route.length,m.s+.5))
        drag=effective_deceleration(0,grade,m.v)
        decel=max(.15,train['brake']*.68+min(0.,9.81*grade))
        limit=route.permanent_train_speed_limit(m.s,train)/3.6
        shunt=shunting.moving(self)
        if shunt:limit=min(limit,shunting.SHUNT_SPEED)
        # Restrict the approach before reaching a slower section. Never release
        # a section until the entire consist has left it.
        horizon=m.v*m.v/(2*decel)+m.v*4+150
        j=bisect_left(self.red_x,m.s)
        for ix in range(j,len(self.reductions)):
            pos,speed=self.reductions[ix]
            if pos-m.s>horizon:break
            limit=min(limit,math.sqrt((speed/3.6)**2+2*decel*max(0.,pos-m.s-m.v*1.2)))
        for e in w.slow:
            if e['end_s']>=m.s-self.length:
                limit=min(limit,math.sqrt((e['speed_kmh']/3.6)**2+2*decel*max(0.,e['start_s']-m.s-m.v)))
        curve=envelope(train,m.v,grade,w.density)
        end=w.control.stops.get(self.name,math.inf)
        leader_end=leader_cap=math.inf
        m.signal='green'
        if leader:
            leader_end,blocks=w.endpoint(m.s,leader[0])
            # At walking speed the final fixed stop profile takes over.
            # A reaction buffer alone would approach zero asymptotically.
            leader_cap=max(2.,follow_speed(leader[0]-m.s,curve))
            m.signal=w.aspect(blocks,self.profile)
            if blocks<=3:
                leader_cap=min(leader_cap,self.profile['aspect_speeds'].get(w.aspect(max(2,blocks),self.profile),400)/3.6)
        if w.obstacle is not None and w.obstacle>=m.s:end=min(end,w.obstacle-10)
        k=bisect_right(w.lamp_x,m.s+1e-7)
        # A restrictive code applies through its main block. A new head
        # releases it, and open track beyond the final head uses a virtual one.
        if k:
            pos,aspect=w.lamps[k-1]
            if pos>=w.boundary(m.s) and aspect not in ('red','off'):
                limit=min(limit,self.profile['aspect_speeds'].get(aspect,400)/3.6)
                if m.signal=='green':m.signal=aspect
        for ix in range(k,len(w.lamps)):
            pos,aspect=w.lamps[ix]
            if pos-m.s>horizon:break
            if aspect in ('red','off'):
                end=min(end,pos-4);break
            cap=self.profile['aspect_speeds'].get(aspect,400)/3.6
            limit=min(limit,math.sqrt(cap*cap+2*decel*max(0,pos-m.s-m.v)))
        # Use this service's departure, stop pattern and scheduled times.
        position,stop,due,wait,name=self.schedule[m.index]
        station=self.station_ahead[m.index]
        if due>now+3:
            # Reserve time for braking, avoid crawling at passing points.
            budget=max(1,due-now-(min(m.v,limit)/decel*.48 if stop else 0))
            limit=min(limit,max(2.5,(position-m.s)/budget*1.035))
        # The unimpeded speed still respects red signals, scheduled stops,
        # weather and track limits. Only the incremental loss is attributable.
        free=min(limit,math.sqrt(2*decel*max(0.,min(station,end)-m.s)))
        end=min(end,leader_end)
        limit=min(limit,leader_cap)
        bound=min(station,end)
        distance=max(0.,bound-m.s)
        if end<=station and distance<=horizon:m.signal='red'
        if end<station:
            # Obey the service's own protected stop profile.
            margin=self.profile['stop_margin_m'] if self.profile['system']!='off' else 1.
            distance=max(0.,distance-margin)
            if distance<.02:m.signal='red'
        speed=min(limit,math.sqrt(2*decel*distance))
        if self.profile['system']=='ATC' and end<station and speed>2. and distance<horizon:
            speed=math.floor(speed*3.6/5)*5/3.6
        if leader and leader[1]=='' and now>=0 and leader_end<=end and free>.1 and speed<free-.05:
            ratio=max(0.,1-max(m.v,speed)/free)
            if ratio:w.obstructed(self,dt*ratio)
        m.target_speed=speed*3.6
        accel=min(traction_acceleration(train,m.v)-drag,max(-train['brake']-drag,(speed-m.v)/max(dt,.55)))
        v=max(0.,m.v+accel*dt)
        ds=.5*(v+m.v)*dt/math.hypot(1,grade)
        m.control='制動' if accel<-.04 else '牽引' if accel>.04 else '巡航'
        if shunt:m.control='跨股道調車' if not shunting.plan(w.control,self)['same'] else '換端駛出'
        m.s+=min(distance,ds)
        m.v=v
        if distance<=ds+.015:
            m.v=0.;m.target_speed=0.
            if end<station:
                m.status='held';m.control='聯鎖停車' if self.name in w.control.stops else '等待放行';return
            m.s=station
        m.status='running'
        while m.index<len(self.schedule):
            pos,stop,due,wait,name=self.schedule[m.index]
            if m.s<pos-1e-6:break
            m.index+=1
            m.arrival=now+dt
            m.delay=m.arrival-due
            if stop:
                m.s=pos;m.v=0.;m.target_speed=0.
                m.release=max(m.arrival,due)+wait
                m.status='terminal' if m.index==len(self.schedule) else 'dwell'
                m.control=self.terminal_label() if m.status=='terminal' else '停站'
                return

    def terminal_label(self):
        return {'clear':'終到','turnback':'折返整備','siding':'終到待避'}[self.finish]

    def parked(self,route):
        m=self.motion
        i=self.first+m.index-1
        if m.status not in ('dwell','terminal') or i not in self.sidetrack:return False
        st=route.stations[i]
        return (self.tracks[i]!=active(st,route.direction)
                and abs(m.s-self.length/2-st['center'])<.01 and m.v==0.)

    def visible_path(self):
        if len(self.path)<=12:return self.path
        # The train occupies the current station or the throat of an adjacent
        # one. Long routes must not resend hundreds of assignments per frame.
        nearby={}
        for pos,*_ in self.schedule[max(0,self.motion.index-3):self.motion.index+2]:
            x=pos-self.length/2
            key=str(round((self.mirror-x if self.mirror else x)*1000))
            if key in self.path:nearby[key]=self.path[key]
        if (self.mirror or self.first) and self.motion.index<2:
            x=self.start-self.length/2
            key=str(round((self.mirror-x if self.mirror else x)*1000))
            if key in self.path:nearby[key]=self.path[key]
        return nearby

    def door_state(self):
        m=self.motion
        if m.status not in ('dwell','terminal') or m.yard or m.arrival is None:return None,0
        i=self.first+m.index-1
        r=self.world.game.route
        st=r.stations[i]
        tid=self.tracks[i]
        scene=st.get('station_scene') or {}
        side=st.get('platform_side_'+r.direction) or st.get('platform_side','right')
        if tid and scene:
            from traffic_dispatch import platform
            deck_id=platform(st,tid,self.length)
            rail=scene.get('main_track') if tid=='T0' else next((x for x in scene.get('tracks',[]) if x['id']==tid),None)
            deck=next((x for x in scene.get('platforms',[]) if x['id']==deck_id),None)
            if deck and rail:
                right=deck['offset_m']>rail.get('offset_m',0)
                side='right' if right==(r.direction=='forward') else 'left'
        end=max(m.order_until,m.release-(self.extra if self.return_trip and self.storage else 0))
        return side,round(max(0,min(1,(self.world.now-m.arrival)/1.5,(end-self.world.now)/1.5)),3)

    def view(self):
        m=self.motion
        here=m.status in ('terminal','dwell','finished')
        pos,stop,due,wait,name=self.schedule[max(0,m.index-int(here))]
        side,fraction=self.door_state()
        return dict(door_side=side,door_fraction=fraction,name=self.name,order=dispatch_orders.info(self),train=self.id,model=self.base['model'],length=self.length,cars=self.base['cars'],
            location=traffic_guidance.location(self),status=m.status,s=round(self.mirror-m.s if self.mirror else m.s,3),
            brake_distance=round(self.world.curve(self)[3],1),
            shunt=shunting.view(self),line='L2 儲車軌' if m.yard=='park' else self.world.control.track(self.name,m.s),diversions=self.world.control.path(self.name),
            interlock=self.world.control.detail.get(self.name),
            opposing=bool(self.mirror),path=self.visible_path() if m.status in ACTIVE else {},
            origin=self.origin['name'] if self.origin else '起點',terminal=self.schedule[-1][-1],finish=self.finish,
            track=self.tracks[self.first+max(0,m.index-int(here))],active=m.status in ACTIVE,speed=round(m.v*3.6,2),
            target_speed=round(m.target_speed,2),station=name,stop=stop,due=round(due,2),
            release=max(m.release,m.order_until) if here else None,offset=self.offset,actual_start=m.actual_start,
            arrival=m.arrival,delay=round(m.delay,1),control=m.control,aspect=m.signal,system=self.profile['system'])


class SimulationWorld:
    """One authoritative clock. Only in-service trains have a physical footprint."""
    def __init__(self,game,restoring=False,*,reverse_of=None):
        self.game=game
        self.services=[]
        self.front=self.behind=None
        self.exit_lock=None
        self.guard=0
        self.approach_lamps={}
        self.approach=None
        self._last_chime=None
        self.revision=0
        self.rows={}
        self.now=0.
        self.cache={}
        self.other=None
        self.cycle=None
        self.is_opposite=False
        self.start_hold=0
        self.impacts={}
        self.passes=self.ai_passes=0
        self.orders=[]
        self.changes=[]
        self.columns=[]
        self.notes=[]
        self.adjust=True
        self.density=0.
        self.block=400.
        if reverse_of:
            self.is_opposite=True
            self.orders=reverse_of.orders
            self.overtake=False
            self.adjust=reverse_of.adjust
            self.columns,self.changes,self.notes=reverse_of.columns,reverse_of.changes,reverse_of.notes
            self.block=reverse_of.block
            self.slow=[]
            self.obstacle=None
            return
        raw=game.route.data.get('traffic',{})
        if not isinstance(raw,dict) or type(raw.get('enabled',False)) is not bool:
            raise ValueError('AI 營運設定格式錯誤')
        if not raw.get('enabled'):
            self.boundaries=[0.,game.route.length]
            self.main=game._signal_controller.main
            self.control=Interlocking(self)
            return
        mode=raw.get('mode','manual')
        opposite=raw.get('opposing_mode','mirror') if raw.get('opposing',True) else 'off'
        if mode not in ('manual','weekday') or opposite not in ('off','mirror','manual','continuous','weekday'):
            raise ValueError('發車模式無效')
        rows=published(game.route,raw.get('weekday')) if mode=='weekday' else manual(raw.get('services',[]))
        back=manual(raw.get('opposite_services',[])) if opposite=='manual' else []
        if opposite=='manual' and not back:raise ValueError('請設定對向發車班次')
        if not rows and mode=='manual' and opposite in ('off','mirror'):
            raise ValueError('請至少設定一班同向 AI 或選擇獨立對向排班')
        if mode=='weekday' or opposite=='weekday':
            self.notes.append('班表採當地時間。同站同時同向發車的班次由本車行駛。')
        if mode=='weekday' and not rows:self.notes.append('本時段已無同向班次')
        self.block=number(raw.get('block_m',400),100,3000,'補充閉塞長度')
        route=game.route
        self.ids={round(route.length-float(st['center']) if route.direction=='backward' else float(st['center']),6):st.get('id')
                  for st in route.data['stations']+([route.data['start_station']] if route.data.get('start_station') else [])}
        self.ids={st['center']:self.ids.get(round(st['center'],6)) for st in route.stations}
        self.main=game._signal_controller.main
        self.boundaries=sorted({0.,route.length,*(o['s'] for o in self.main)})
        rows=selected(route,rows,self.notes)
        self.services=sorted([Service(self,r,i) for i,r in enumerate(rows)],key=lambda x:x.offset)
        if len({s.name for s in self.services})!=len(rows):raise ValueError('AI 車次名稱不可重複')
        self.density,self.block=spacing(self.services,self.block)
        for key in ('opposing','overtake','auto_adjust','single_line'):
            if type(raw.get(key,True)) is not bool:raise ValueError('AI 調度開關格式錯誤')
        self.adjust=raw.get('auto_adjust',True)
        self.overtake=raw.get('overtake',True)
        turns=any(a.finish=='turnback' for a in self.services)
        if turns and opposite=='off':raise ValueError('折返班次需要啟用對向車')
        if opposite!='off':
            from engine import TRAINS
            cycle=raw.get('continuous',{})
            extra=back if opposite=='manual' else [cycle] if opposite=='continuous' else [raw.get('weekday',{})]
            lengths=[game.train['length']]+[a.length for a in self.services]
            for spec in extra:
                if isinstance(spec,dict) and isinstance(spec.get('train'),str) and spec['train'] in TRAINS:
                    lengths.append(TRAINS[spec['train']]['length'])
            rev=opposite_route(route,max(lengths))
            if rev:
                if opposite=='weekday':back=published(rev,raw.get('weekday'),True)
                if opposite=='mirror':
                    back=[dict(r,name=r.get('name',f'AI-{i+1:02}')) for i,r in enumerate(rows)]
                    if mode=='weekday':
                        back=[{k:v for k,v in r.items() if not k.startswith('_')} for r in back]
                    else:
                        # Keep existing saved allocation names, even when two
                        # long forward identifiers have the same prefix.
                        back=[]
                        used={a.name for a in self.services}
                        for i,row in enumerate(sorted(rows,key=lambda r:r['offset'])):
                            name=self.services[i].name[:21]
                            if '對向 '+name in used:
                                name=next(f'{i+1}-{j}' for j in range(1024)
                                          if '對向 '+f'{i+1}-{j}' not in used)
                            used.add('對向 '+name)
                            back.append(dict(row,name=name))
                    back=[r for r in back if r.get('finish')!='turnback']
                self.reverse_fleet(rev,back,restoring,cycle if opposite=='continuous' else None)
            elif turns or any(r.get('finish')=='turnback' for r in back) or (opposite=='continuous' and cycle.get('finish')=='turnback'):
                raise ValueError('此路線沒有可供折返的對向進路')
            else:self.notes.append('沒有可獨立行駛的雙線站間，未排對向班次')
        dispatch(self,restoring=restoring)
        if self.other or getattr(self,"dense",False):
            self.services.sort(key=lambda a:a.offset)
        if self.other:
            self.other.services.sort(key=lambda a:a.offset)
        self.control=Interlocking(self)
        if self.other:
            self.other.control=self.control

        if self.control.tokens:self.notes.append('單線區間採方向聯鎖，實際交會可能延後')
        if self.control.pairs:self.notes.append(f'可用站間分歧進路 {len(self.control.pairs)} 組')
        self.refresh_lamps()
        if not restoring:
            # Negative offsets run before the player enters. Keep the launch
            # zone clear; conflicting departures remain queued behind the player.
            first=min([a.offset for a in self.services+(self.other.services if self.other else [])]+[0.])
            self.now=first
            if first<-1800 or mode=='weekday' or opposite=='weekday' or self.other and self.other.cycle:
                # Reconstruct an in-progress timetable without simulating
                # hours of history during the loading screen.
                self.now=max(first,-12.)
                self.position_early()
            while self.now<0:self.step(min(.5,-self.now),False)
            self.control.update()
            self.observe()
            self.protect()

    def position_early(self):
        occupied=[]
        for group in (self,self.other):
            if not group:continue
            ceiling=math.inf
            underway=[]
            for a in group.services:
                if a.offset>=self.now:continue
                m=a.motion
                if a.storage and a.return_trip and storage_tracks.preload(a,self.now):continue
                start,depart=a.start,a.offset
                for i,(pos,stop,due,dwell,_) in enumerate(a.schedule):
                    if self.now<due:
                        m.index=i
                        m.status='running'
                        m.s=start+(pos-start)*max(0.,(self.now-depart)/max(.001,due-depart))
                        m.v=min(a.base['vmax']/3.6,(pos-start)/max(.001,due-depart))
                        break
                    m.index=i+1
                    m.arrival=due
                    if stop and self.now<due+dwell:
                        m.s=pos
                        m.status='terminal' if i+1==len(a.schedule) else 'dwell'
                        m.release=due+dwell
                        break
                    start,depart=pos,due+dwell
                else:
                    m.s=a.schedule[-1][0]
                    m.status='finished'
                    m.control='已出清'
                    m.actual_start=a.offset
                    continue
                m.actual_start=a.offset
                m.control=a.terminal_label() if m.status=='terminal' else '停站' if m.status=='dwell' else '巡航'
                if shunting.moving(a):m.v=min(m.v,shunting.SHUNT_SPEED)
                underway.append(a)
            # Mid-line origins invalidate departure order as a proxy for position.
            for a in sorted(underway,key=lambda a:-a.motion.s):
                m=a.motion
                if group.is_opposite:
                    for lo,hi in occupied:
                        if m.s-a.length<=hi+GAP:ceiling=min(ceiling,lo-GAP)
                if m.s>ceiling:
                    m.s=ceiling
                    m.v=0.
                    m.status='held'
                    m.control='等待放行'
                    m.index=next((j for j,x in enumerate(a.schedule) if x[0]>ceiling),0)
                    m.arrival=None
                if m.s<=a.start or (not group.is_opposite and m.s-a.length<=self.game.s+GAP):
                    a.motion=Motion(s=a.start,control='待發閉塞')
                    continue
                ceiling=m.s-a.length-GAP
                if not group.is_opposite:
                    for lo,hi in self.control.tokens:
                        if m.s>=lo and m.s-a.length<=hi+GAP:
                            occupied.append((self.game.route.length-hi,self.game.route.length-lo))

    def reverse_fleet(self,rev,rows,restoring,cycle=None):
        from dynamic_signals import MAIN_TYPES
        from route_objects import service_objects
        g=self.game
        w=SimulationWorld(SimpleNamespace(route=rev,train_id=g.train_id,environment=g.environment),reverse_of=self)
        w.ids={round(rev.length-st['center'] if rev.direction=='backward' else st['center'],6):st.get('id')
               for st in rev.data['stations']+([rev.data['start_station']] if rev.data.get('start_station') else [])}
        w.ids={st['center']:w.ids.get(round(st['center'],6)) for st in rev.stations}
        heads=[o for o in service_objects(rev.data,rev.direction)
               if o['kind']=='signal' and o['type'] in MAIN_TYPES]
        w.boundaries=sorted({0.,rev.length,*(o['s'] for o in heads)})
        w.lamps=[(o['s'],o['aspect']) for o in heads if o.get('control')!='automatic' and o['aspect']!='green']
        w.lamp_x=[s for s,a in w.lamps]
        from engine import TRAINS
        w.reserved={a.name for a in self.services}
        if cycle is not None:
            if not isinstance(cycle,dict) or section(rev,cycle) is None:
                raise ValueError('持續發車區間不在對向可用路段內')
            probe=w.reverse_service(dict(cycle,offset=0),0)
            span=release_time(probe)*(2 if probe.finish=='turnback' else 1)
            w.cycle=repeat_config(cycle,span,exact=True)
            count=min(512,12+max(0,math.ceil(-cycle.get('first',0)/w.cycle['interval'])-w.cycle['next']))
            rows=[repeat_row(w.cycle,w.cycle['next']+j) for j in range(count)]
            w.cycle['next']+=count
            self.notes.append('對向持續發車，每 '+str(w.cycle['interval'])+' 秒一班，表中僅預覽首批')
        seen=set()
        for i,row in enumerate(selected(rev,rows,self.notes)):
            tid=row.get('train') or g.train_id
            if not isinstance(tid,str) or tid not in TRAINS:raise ValueError('找不到對向車型')
            _,end,origin=section(rev,row)
            if min(origin['center'],rev.length-rev.stations[end-1]['center'])<TRAINS[tid]['length']/2:
                self.notes.append('對向編組超出端站，未排班')
                continue
            a=w.reverse_service(row,i)
            if w.cycle:a.ordinal=w.cycle['next']-len(rows)+i
            if a.name in seen:raise ValueError('對向車次名稱不可重複')
            seen.add(a.name)
            w.services.append(a)
        for source,target in ((self,w),(w,self)):
            for a in list(source.services):
                if a.finish=='turnback':self.link_return(a,target)
        if not w.services:
            self.notes.append('本時段無適用的對向班次')
            return
        w.services.sort(key=lambda a:a.offset)
        w.density,w.block=spacing(w.services,g.route.data['traffic'].get('block_m',400),False)
        self.services.sort(key=lambda a:a.offset)
        self.density,self.block=spacing(self.services,g.route.data['traffic'].get('block_m',400))
        self.other=w
        self.notes.append('對向可用範圍 '+rev.origin['name']+' → '+rev.stations[-1]['name']+'，'+('預覽 ' if w.cycle else '共 ')+str(len(w.services))+' 班')

    @staticmethod
    def link_return(a,target):
        if not a.origin:raise ValueError(a.name+' 折返需有實體始發站')
        src=a.world.game.route
        dst=target.game.route
        x=src.length-a.schedule[-1][0]+a.length/2
        y=src.length-a.origin['center']
        by_position={round(float(st['center']),5):st.get('id') for st in
                     ([src.data['start_station']] if src.data.get('start_station') else [])+src.data['stations']}
        lo,hi=sorted([dst.length-z if dst.direction=='backward' else z for z in (x,y)])
        bounds=[by_position.get(round(z,5)) for z in (lo,hi)]
        if not all(bounds):raise ValueError(a.name+' 折返起訖站需有車站代碼')
        spec=dict(a.return_spec,section=bounds,offset=release_time(a))
        match=section(dst,spec)
        if not match or not match[2] or abs(match[2]['center']-x)>.001 or abs(dst.stations[match[1]-1]['center']-y)>.001:
            raise ValueError(a.name+' 折返超出對向可用路段，請縮短運行區間')
        prefix='對向 折返 ' if target.is_opposite else '折返 '
        short=a.name.removeprefix('對向 ')
        limit=28 if target.is_opposite else 24
        name=(prefix+short)[:limit]
        used={v.name for w in (a.world,target) for v in w.services}
        j=1
        while name in used:
            suffix='-'+str(j)
            name=(prefix+short)[:limit-len(suffix)]+suffix
            j+=1
        player=target if a.world.is_opposite else a.world
        pocket=storage_tracks.select(a,player)
        if pocket:
            spec['offset']+=2*pocket['seconds']
            note=a.schedule[-1][-1]+' 使用中央儲車軌 L2，進出各 '+str(pocket['seconds'])+' 秒'
            if note not in player.notes:player.notes.append(note)
        b=Service(target,dict(spec,name=name),0)
        a.storage=b.storage=pocket
        b.source_trip=a
        a.return_trip=b
        target.services.append(b)
        return b

    def reverse_service(self,row,i):
        name=row.get('name',f'AI-{i+1:02}')
        if not isinstance(name,str) or not name.strip() or len(name)>24:raise ValueError('對向車次名稱需要 1～24 個字')
        name='對向 '+name.strip()
        while name in self.reserved:name='↔'+name
        return Service(self,dict(row,name=name),i)

    def replenish(self):
        # Materialize a small queue. A blocked origin applies back pressure
        # without discarding its pending departure. Retire completed vehicles.
        w=self.other
        if not w or not w.cycle:return
        pending=0
        keep=[]
        for a in w.services:
            if a.ordinal is None:
                keep.append(a)
                continue
            if a.motion.status=='finished' and (not a.return_trip or a.return_trip.motion.status=='finished'):
                if a.return_trip:
                    self.services.remove(a.return_trip)
                    self.control.fleet.pop(a.return_trip.name,None)
                    self.control.assignments.pop(a.return_trip.name,None)
                self.control.opposing.pop(a.name,None)
                continue
            keep.append(a)
            if a.motion.status=='waiting' or (a.motion.status=='finished' and a.return_trip and
                                               a.return_trip.motion.status=='waiting'):
                pending+=1
        w.services=keep
        if pending>=3:return
        for _ in range(3-pending):
            index=w.cycle['next']
            row=repeat_row(w.cycle,index)
            if w.adjust:
                prev=max((a.offset for a in w.services if a.ordinal is not None),default=-math.inf)
                row['offset']=max(row['offset'],prev+15)
            a=w.reverse_service(row,index)
            a.ordinal=index
            assign(w,True,[a])
            w.services.append(a)
            if a.finish=='turnback':
                b=self.link_return(a,self)
                assign(self,False,[b])
                self.control.fleet[b.name]=b
            self.control.opposing[a.name]=a
            w.cycle['next']+=1

    def dispatch_log(self,text):
        self.orders.append(dict(time=round(self.now,1),text=text))
        del self.orders[:-12]

    def timetable(self):
        return dict(start=self.game.route.start_time,columns=sorted(self.columns,key=lambda c:(not c['player'],c['opposing'])),
                    changes=self.changes,notes=self.notes,adjust=self.adjust)

    def impact(self):
        rows=[dict(name=name,front=round(row[0],1),rear=round(row[1],1)) for name,row in self.impacts.items()]
        seconds=round(sum(sum(row) for row in self.impacts.values()),1)
        return dict(seconds=seconds,penalty=min(15.,round(seconds*.1,1)),trains=rows)

    def obstructed(self,a,dt,front=False,station=-1):
        # Only count time lost beyond the player's scheduled clearance.
        g=self.game
        if self.now<0 or self.is_opposite or g.incidents.obstruction():return
        # Mandatory dwell, braking and signal waits cannot be attributed
        # to the driver. Once clear, use the revised planned clearance.
        for event in g.incidents.records:
            if event['status']!='active':continue
            if event['kind'] in ('temporary_hold','extended_dwell'):
                st=g.incidents.runtime_stations.get(event.get('station_id'))
                if st and g.doors and g._departure_station and st['center']==g._departure_station['center'] and self.now<=g.release:return
            if event.get('repair_started_at') is not None:return
            if event['kind'] in ('temporary_limit','construction','dense_fog') and event['start_s']<=g.s<=event['end_s']+g.train['length'] and g.v>=.8*min(g.limit(),event['speed_kmh'])/3.6:return
        if front or station>=0:
            st=g.route.stations[station if station>=0 else a.first+a.motion.index-1]
            due=incident_clearance(st)
        else:
            # Interpolate scheduled progress at the actual blocking position.
            prev=g.route.origin or dict(center=g.train['length']/2)
            due=self.start_hold
            pos=g.s-g.train['length']/2
            for i,st in enumerate(g.route.stations):
                arr=max(st['scheduled_arrival'],st.get('operational_arrival',0))
                if pos<st['center']-1:
                    fraction=max(0,(pos-prev['center'])/max(1,st['center']-prev['center']))
                    due+=(arr-due)*fraction
                    # The time lost in an early slow zone has already accrued
                    # once the tail clears. Do not spread it over the whole leg.
                    if st.get('operational_delay_seconds',0)>0:
                        for e in g.incidents.records:
                            if 'speed_preview' not in e or g.s<e['end_s']+g.train['length']:continue
                            shares=e['speed_preview']
                            incurred=max(0,shares.get(str(i),0)-shares.get(str(i-1),0))
                            due+=(1-fraction)*incurred
                    break
                due=incident_clearance(st)
                prev=st
        if self.now>due+10:
            self.impacts.setdefault(a.name,[0.,0.])[0 if front else 1]+=dt

    def reductions(self,key,base):
        if key not in self.cache:
            self.cache[key]=[(e['s'],e['limit']) for e in self.game.route.permanent_speed_events(base) if not e['release']]
        return self.cache[key]

    def refresh_lamps(self):
        g=self.game
        from dynamic_signals import expire_overrides
        overrides=expire_overrides(g)
        events=g.incidents.signal_overrides()
        signature=(g.incidents.revision,tuple(overrides.items()),tuple(events))
        if signature==getattr(self,'lamp_key',None):return
        self.lamp_key=signature
        self.slow=g.incidents.speed_limits()
        obstacle=g.incidents.obstruction()
        self.obstacle=obstacle['s'] if obstacle else None
        self.lamps=[]
        for obj in self.main:
            key=obj['id']
            aspect=events[key][0] if key in events else overrides.get(key,'green' if obj['control']=='automatic' else obj['aspect'])
            if aspect!='green':self.lamps.append((obj['s'],aspect))
        self.lamp_x=[s for s,a in self.lamps]

    def traffic_service(self,key):
        """Occupancy keys belong to this direction. Only the player has no AI."""
        if key == '' and not self.is_opposite:
            return None
        fleet = self.control.opposing if self.is_opposite else self.control.fleet
        return fleet[key]

    def curve(self,service=None):
        g=self.game
        if service:
            train=service.train_view(g.environment)
            s,v=service.motion.s,service.motion.v
        else:train,s,v=g.train,g.s,g.v
        return envelope(train,v,g.route.grade_between(s-.5,s+.5),self.density)

    def boundary(self,s):
        # Authored main heads define actual blocks. Subdivide long gaps,
        # including routes with no main signals, for virtual cab protection.
        i=max(0,bisect_right(self.boundaries,s)-1)
        base=self.boundaries[i]
        return base+math.floor((s-base)/self.block)*self.block

    def endpoint(self,s,rear):
        start=self.boundary(rear)
        stop=min(start-4,rear-GAP) if start>s else rear-GAP
        count=0
        while count<4 and start>s:
            count+=1
            start=self.boundary(start-.001)
        return stop,count

    @staticmethod
    def aspect(blocks,profile):
        lamps=warning_sequence(profile)
        color='red'
        for _ in range(min(4,max(0,blocks-1))):color=lamps.get(color,'green')
        return color

    def parallel_departure(self,a):
        """A booked stop on another platform does not occupy the exit.
        Only a train with an earlier departure may reserve the merge.
        This is called only for a fully berthed, release-ready siding train.
        """
        g=self.game
        m=a.motion
        i=a.first+m.index-1
        if g.reverse or i!=g.index-int(g.doors) or m.status!='dwell':return False
        st=g.route.stations[i]
        if not st['stop_enabled'] or not traffic_guidance.separate_tracks(self,a,i):return False
        if max(self.now,m.release,m.order_until)+HEADWAY>incident_clearance(st)+1e-8:return False
        if a.name in self.control.stops and self.control.stops[a.name]<=m.s:return False
        _,left,right,exit_end=self.control.spans[st['center']]
        # Never waive a shared-rail conflict or release past an overrun.
        return (exit_end>right and left<=m.s-a.length and m.s<=right
                and st['center']+g.train['length']/2<=right and g.s<=right)

    def exit_pending(self,a):
        m=a.motion
        if m.exit_station<0:return False
        st=self.game.route.stations[m.exit_station]
        return m.s-a.length<=self.control.spans[st['center']][3]+GAP

    def step(self,dt,player=True):
        g=self.game
        if not self.is_opposite:
            self.replenish()
            self.control.update(player)
        occupied=[(g.s,g.s-g.train['length'],'') ] if player else []
        if self.other:
            self.other.now=self.now
            self.other.step(dt,False)
        sidings={}
        speeds={'':g.v if player else 0.}
        for a in self.services:
            m=a.motion
            if m.status not in ACTIVE:continue
            if m.yard=='park':continue
            if m.status=='terminal' and not a.return_trip and self.now>=m.release-1e-8:
                # A terminal train leaves the simulation without rejoining.
                a.advance(self,self.now,dt,None)
                continue
            if a.parked(g.route):
                sidings[a.first+m.index-1,a.tracks[a.first+m.index-1]]=a
            else:
                occupied.append((m.s,m.s-a.length,a.name))
                speeds[a.name]=m.v
        # Admit at most one train per conflicting throat. The train remains
        # off the main until a safe gap exists both ahead and behind it.
        held=set()
        if sidings:occupied.sort(reverse=True)
        for a in sidings.values():
            m=a.motion
            waiting_order=dispatch_orders.manual(a,self.now)
            if dispatch_orders.passing(self,a,occupied,speeds) or waiting_order:
                held.add(a.name)
                continue
            if self.now<m.release-1e-8 or m.status=='terminal':
                held.add(a.name)
                continue
            parallel=player and self.parallel_departure(a)
            blocks=[]
            for nose,rear,key in occupied:
                v=speeds[key]
                if (parallel and not key) or self.control.separate(a.name,key):continue
                if rear>m.s+GAP+5:continue
                margin=self.curve(self.traffic_service(key))[3] if v else GAP
                if nose>=m.s-a.length-max(GAP+5,margin):
                    blocks.append(key)
            if blocks:
                held.add(a.name)
                m.control='待匯流'
                if blocks==['']:self.obstructed(a,dt,True)
            else:
                if parallel:m.exit_station=a.first+m.index-1
                occupied.append((m.s,m.s-a.length,a.name))
                speeds[a.name]=0.
        occupied.sort(reverse=True)
        leads={name:(occupied[i-1][1],occupied[i-1][2]) if i else None for i,(_,_,name) in enumerate(occupied)}
        if self.control.assignments and not self.is_opposite:
            for i,(_,_,name) in enumerate(occupied):
                leads[name]=next(((rear,k) for _,rear,k in reversed(occupied[:i]) if not self.control.separate(name,k)),None)
        waiting={}
        for a in self.services:
            if a.motion.status in ACTIVE:
                m=a.motion
                if a.storage and ((a.return_trip and m.status=='terminal') or m.yard):
                    if m.yard=='park':
                        if self.now>=m.release:m.control='儲車軌待放行'
                        continue
                    if not m.yard and self.now>=m.release-a.extra-1e-8:
                        if not storage_tracks.free(a,self.control):
                            m.control='待儲車軌放行'
                            continue
                        m.yard='entry'
                        m.release=self.now+a.storage['seconds']+a.extra
                        self.control.reserve_shunt(a)
                    if m.yard:storage_tracks.glide(a,self.now,dt)
                    continue
                if a.name in held or dispatch_orders.manual(a,self.now):continue
                if m.exit_station>=0 and not self.exit_pending(a):m.exit_station=-1
                leader=leads[a.name]
                if (player and leader and leader[1]=='' and
                        (m.exit_station>=0 or traffic_guidance.through_at_platform(self,a))):
                    # Look past the platform berth, never past another train.
                    leader=leads['']
                if sidings and m.index<len(a.schedule):
                    i=a.first+m.index
                    parked=sidings.get((i,a.tracks[i]))
                    if parked and (not leader or parked.motion.s-parked.length<leader[0]):
                        leader=(parked.motion.s-parked.length,parked.name)
                a.advance(self,self.now,dt,leader)
            elif a.motion.status=='waiting' and self.now>=a.offset-(a.storage['seconds'] if a.storage and a.source_trip else 0)-1e-8:
                if a.storage and a.source_trip and a.source_trip.motion.status!='finished':
                    m=a.source_trip.motion
                    if m.yard!='park' or self.now<m.release-1e-8 or not storage_tracks.free(a,self.control):
                        a.motion.control='等待儲車軌整備與放行'
                        continue
                elif a.source_trip and not a.storage:
                    source=a.source_trip.motion
                    if source.status!='finished' and (source.status!='terminal' or self.now<source.release-1e-8):
                        a.motion.control='等待去程到站與整備'
                        continue
                    if shunting.conflicts(self.control,a,self.control.live(self.control.player_present)):
                        a.motion.control='待調車進路'
                        continue
                waiting.setdefault(a.first,a)
        # Independent origin queues. Re-check the follower's braking room at
        # insertion; a late train at a different origin cannot block this one.
        for a in waiting.values():
            start=a.start
            rear=start-a.length
            blocked=None
            leader=None
            for nose,tail,key in occupied:
                if tail>=start:
                    if leader is None or tail<leader[0]:leader=(tail,key)
                    if tail-start<GAP or self.boundary(tail)<=start+5:
                        blocked=key
                        break
                else:
                    follower=self.traffic_service(key)
                    margin=max(GAP+5,self.curve(follower)[3]+speeds[key]*dt+5)
                    if rear-nose<margin:
                        blocked=key
                        break
            if blocked is None and a.first and (a.first-1,a.tracks[a.first-1]) in sidings:
                blocked=a.name
            if blocked is None and not self.control.admit(a):blocked=a.name
            if blocked is None and a.first and not self.clear_origin(a):
                blocked=a.name
            if blocked is not None or (not player and not self.is_opposite and self.now>-15 and not a.first):
                a.motion.control='待發閉塞'
                if player and blocked=='':self.obstructed(a,dt,station=a.first-1)
                continue
            if a.storage and a.source_trip and a.source_trip.motion.yard=='park':
                a.motion.status='running'
                a.motion.yard='exit'
                storage_tracks.glide(a,self.now,dt)
            else:a.advance(self,self.now,dt,leader)
            if a.motion.status in ACTIVE:
                if a.source_trip:
                    a.source_trip.motion.yard=''
                    a.source_trip.motion.status='finished'
                    a.source_trip.motion.control='交接回程'
                    if not a.storage or a.motion.yard:self.control.reserve_shunt(a)
                occupied.append((a.motion.s,a.motion.s-a.length,a.name))
                speeds[a.name]=a.motion.v
        self.now=round(self.now+dt,9)
        if not player and not self.is_opposite and self.now>=0:
            for a in self.services:
                if a.motion.status in ACTIVE and not a.motion.yard and a.motion.s-a.length<g.s+GAP:
                    a.motion=Motion(s=a.start,control='待發閉塞')

    def clear_origin(self,a):
        # Do not insert a vehicle into a shared block which is in use
        # in the other direction. Convert both envelopes to player coordinates.
        c=self.control
        if not c.tokens and not c.assignments:return True
        L=self.game.route.length
        lo,hi=(L-a.start,L-a.start+a.length) if self.is_opposite else (a.start-a.length,a.start)
        shared=[(x,y) for x,y in c.tokens if hi+GAP>=x and lo-GAP<=y]
        if self.is_opposite:
            shared.extend((p['start'],p['end']) for key in c.assignments for p in c.path(key)
                          if p['shared'] and hi+GAP>=p['start'] and lo-GAP<=p['end'])
        if not shared:return True
        for key in c.live():
            if (key in c.opposing)==self.is_opposite:continue
            s,length,_=c.position(key)
            left,right=(L-s-c.approach(key),L-s+length) if key in c.opposing else (s-length,s+c.approach(key))
            if any(left-GAP<=y and right+GAP>=x for x,y in shared):return False
        return True

    def wait_for_exit(self):
        if not self.game.doors:return None
        return next((a.name for a in self.services if a.motion.exit_station==self.game.index-1
                     and a.motion.exit_station>=0 and self.exit_pending(a)),None)

    def wait_for_pass(self):
        return traffic_guidance.wait_for(self)

    def observe(self):
        g=self.game
        old=self.front
        old_rows=self.rows
        prior_exit=self.exit_lock
        self.exit_lock=None
        self.approach_lamps={}
        self.front=self.behind=None
        self.rows={}
        for a in self.services:
            m=a.motion
            if m.status not in ACTIVE or m.yard=='park' or a.parked(g.route) or self.control.separate(a.name,''):continue
            rear=m.s-a.length
            if self.exit_pending(a):
                # While the two trains are alongside, protect the player's
                # platform end instead of placing a stop behind its cab.
                st=g.route.stations[m.exit_station]
                right=self.control.spans[st['center']][2]
                if not self.exit_lock or right<self.exit_lock[0]:
                    self.exit_lock=(right,a.name)
                continue
            if traffic_guidance.through_at_platform(self,a) and m.s>g.s:continue
            boundary=self.boundary(rear)
            self.rows[a.name]=(boundary,m.s)
            for blocks in range(1,4):
                if boundary<=0:break
                boundary=self.boundary(boundary-.001)
                current=self.approach_lamps.get(boundary)
                if not current or current[1]>blocks:self.approach_lamps[boundary]=(a.name,blocks)
            if m.s>g.s:
                if not self.front or rear<self.front[0]:self.front=(rear,a.name)
            elif not self.behind or m.s>self.behind[0]:self.behind=(m.s,a.name)
        lock=self.control.target()
        if lock:
            line=lock['s']
            i=bisect_right(self.boundaries,line)-1
            marker=self.boundaries[max(0,i)]
            if marker>=g.s:self.rows['進路鎖定']=(marker,line)
        if prior_exit!=self.exit_lock or old!=self.front or old_rows.keys()!=self.rows.keys() or getattr(self,'_last_lock',None)!=lock:self.revision+=1
        self._last_lock=lock

    def advance(self):
        if not self.services and not self.other and not self.control.enabled:return
        if self.game.t-self.now>=.1-1e-8:
            self.refresh_lamps()
            while self.game.t-self.now>=.1-1e-8:self.step(.1)
            self.observe()
        self.protect()
        if self.approach:self.warn_driver()

    def skip(self):
        if not self.services and not self.other and not self.control.enabled:return
        self.refresh_lamps()
        while self.now<self.game.t-1e-8:self.step(min(.5,self.game.t-self.now))
        self.observe()
        self.protect()

    def target(self):
        lock=self.control.target()
        if self.exit_lock:
            right,name=self.exit_lock
            # The safety pattern subtracts its stop margin from the target.
            # constrain() separately enforces the actual platform boundary.
            limit=right+max(5.,self.game.safety.config['stop_margin_m'])
            if not lock or limit<lock['s']:
                lock=dict(id='exit:'+name,kind='traffic',name='出站匯流等待 '+name,s=limit,speed=0.)
        if not self.front:return lock
        rear,name=self.front
        # The virtual stop line coincides with the occupied block's entrance.
        line=self.boundary(rear)
        s=min(line,rear-GAP+4) if line>self.game.s else rear-GAP+4
        if lock and lock['s']<s:return lock
        return dict(id='traffic:'+name,s=s,speed=0.,kind='traffic',name='前車 '+name+' 占用閉塞')

    def protect(self):
        g=self.game
        self.guard=0
        self.approach=None
        if g.t<self.start_hold:
            self.guard=8;return
        if g.reverse:
            if g.s<=self.control.reverse_floor()+3 or (
                self.behind and g.s-g.train['length']-self.behind[0]<=GAP+5):self.guard=8
            return
        target=self.target()
        if not target:return
        d=target['s']-g.s
        if self.front and g.v>.1:
            rear,name=self.front
            curve=self.curve()
            cap=follow_speed(rear-g.s,curve)
            if g.v>cap+.3:self.guard=min(7,max(2,math.ceil((g.v-cap)*1.5)))
            if target['id']=='traffic:'+name:
                self.follow_approach(target)
        # Independent last-resort supervision also covers safety-off routes.
        if d<=5:
            self.guard=8
        elif g.v>0:
            grade=g.route.grade_between(g.s-.5,g.s+.5)
            decel=max(.1,g.train['brake']*.8+min(0,9.81*grade))
            if g.v*(g.v/(2*decel)+1.)>=d-5:self.guard=8

    def follow_approach(self,target):
        """Advisory horizon uses closing speed. Hard stops never credit
        predicted motion of the leader or depend on the driver responding."""
        g=self.game
        rear,key=self.front
        leader=self.control.fleet[key].motion
        closing=max(0.,g.v-leader.v)
        distance=target['s']-g.s
        # Reserve up to one subdivision to avoid toggling at each release.
        # A moving preview never extends the actual stop authority.
        usable=min(distance,rear-g.s-min(self.block,g.v*5))
        reserve=usable-envelope(g.train,g.v,0.,self.density)[3]
        safety=getattr(g,'safety',None)
        # Check the grade/adhesion integral too. In particular, a steep
        # descent ahead may be invisible to the local braking estimate.
        if safety and safety.patterns and usable>0:
            preview=dict(target,s=g.s+usable)
            speed=safety.patterns.allowed(g.s,preview)/3.6
            reserve=min(reserve,(speed*speed-g.v*g.v)/(1.5*max(.1,g.train['brake'])))
        seconds=reserve/max(closing,1.)
        # Keep the normal low-speed approach and final stop logic. A long
        # closing-time reserve there causes repeated crawl/brake cycles.
        if g.v<40/3.6 or (reserve>g.v*6 and (closing<1 or seconds>75)):return
        stage='prepare'
        # Gradually remove traction before the service curve. Continue to
        # enforce the existing independent B8 guard and EB supervision.
        if reserve<=g.v*6 or seconds<=25:
            stage='brake'
            if closing>.5 or reserve<=g.v*3:
                level=2 if seconds>16 else 4 if seconds>9 else 6
                if reserve<=g.v*3:level=max(level,7)
                if reserve<=g.v:level=8
                self.guard=max(self.guard,level)
        text=('請減速' if stage=='brake' else '請準備減速')+f' · 前車 {key} · 速差 {closing*3.6:.0f} km/h'
        self.approach=dict(stage=stage,closing_kmh=round(3.6*closing,1),message=text)

    def warn_driver(self):
        g=self.game
        if g.paused:return
        key=self.front[1]
        stage=self.approach['stage']
        # No event on rendering or restore. Avoid repeated chimes as the
        # train clears successive blocks and the margin oscillates.
        last=self._last_chime
        if not last or last[0]!=key or g.t-last[2]>=90 or (
                stage=='brake' and last[1]=='prepare' and g.t-last[2]>3):
            self._last_chime=(key,stage,g.t)
            g.emit('safety.warning',system=g.safety.system,message=self.approach['message'])

    def constrain(self,new_s,new_v):
        g=self.game
        if g.t<self.start_hold:return g.s,0.
        if g.reverse:
            low=self.control.reverse_floor()
            if self.behind:low=max(low,self.behind[0]+GAP+g.train['length'])
            if new_s<low:return min(g.s,low),0.
        elif not g.reverse and (self.front or self.exit_lock or '' in self.control.stops):
            high=self.target()['s']-1.
            if self.exit_lock:high=min(high,self.exit_lock[0])
            if self.front:high=min(self.front[0]-GAP,high)
            if new_s>high:return max(g.s,high),0.
        return new_s,new_v

    def occupied(self,s):
        return next((k for k,(start,end) in self.rows.items() if start<=s<=end),None)

    def state(self):
        g=self.game
        if not self.services and not self.other:return dict(enabled=False,trains=[],interlocking=self.control.state(),guard=self.guard)
        front=self.front
        opposing=self.other.services if self.other else []
        curve=self.curve()
        def visible(fleet):
            if len(fleet)<=40:return fleet
            running,upcoming=[],[]
            for a in fleet:
                if a.motion.status in ACTIVE:running.append(a)
                elif len(upcoming)<6 and a.motion.status=='waiting':upcoming.append(a)
            return running+upcoming
        return dict(enabled=True,orders=self.orders,passes=self.passes,ai_passes=self.ai_passes,scheduled=len(self.services)+len(opposing),
            continuous=bool(self.other and self.other.cycle),interlocking=self.control.state(),density=round(self.density,2),
            brake_distance=round(curve[3],1),
            follow_kmh=round(min(g.train['vmax'],follow_speed(front[0]-g.s,curve)*3.6),1) if front else None,
            trains=[a.view() for a in visible(self.services)+visible(opposing)],opposing_count=len(opposing),
            start_hold=max(0,self.start_hold-g.t),impact=self.impact(),clock=g.route.start_time+g.t,
            length=g.route.length,block_m=self.block,guard=self.guard,
            overtaking=self.overtake,notices=traffic_guidance.notices(self),
            approach=self.approach,leader=front[1] if front else None,gap=round(front[0]-g.s,2) if front else None,
            stop=round(self.target()['s']-g.s,2) if front else None,
            behind=self.behind[1] if self.behind else None,
            rear_gap=round(g.s-g.train['length']-self.behind[0],2) if self.behind else None)

    def snapshot(self):
        return dict(now=self.now,last_chime=self._last_chime,passes=self.passes,ai_passes=self.ai_passes,orders=self.orders,cycle_next=self.cycle['next'] if self.cycle else None,interlocking=None if self.is_opposite else self.control.snapshot(),impacts=self.impacts,start_hold=self.start_hold,
                    allocations=[dict(name=a.name,ordinal=a.ordinal,tracks=a.tracks,sidings=sorted(a.sidetrack),path=a.path) for a in self.services],
                    reverse=self.other.snapshot() if self.other else None,
                    offsets=[a.offset for a in self.services],motions=[asdict(a.motion) for a in self.services],
                    schedules=[a.schedule for a in self.services])

    def restore(self,data):
        if self.other and self.other.cycle and data and data.get('reverse'):
            w=self.other
            saved=data['reverse']
            w.cycle['next']=saved['cycle_next']
            self.services=[a for a in self.services if not (a.source_trip and a.source_trip.ordinal is not None)]
            w.services=[a for a in w.services if a.ordinal is None]
            for item in saved['allocations']:
                # 0.4.1.1 only stored the number in the train label.
                ordinal=item['ordinal'] if 'ordinal' in item else int(item['name'].rsplit(' ',1)[1])-1
                if ordinal is None:continue
                a=w.reverse_service(repeat_row(w.cycle,ordinal),ordinal)
                a.ordinal=ordinal
                w.services.append(a)
                if a.finish=='turnback':self.link_return(a,self)
            assign(w,True)
            assign(self)
        if not self.services and not self.other:
            if data:
                self.now=data.get('now',self.game.t)
                self.control.restore(data.get('interlocking'))
                self.observe()
                self.protect()
            return
        if not data or len(data['motions'])!=len(self.services):raise ValueError('AI 班次進度不相符')
        self.now=data['now']
        self._last_chime=tuple(data['last_chime']) if data.get('last_chime') else None
        self.impacts=data.get('impacts',{})
        self.passes=data.get('passes',0)
        self.ai_passes=data.get('ai_passes',0)
        if not self.is_opposite:self.orders[:]=data.get('orders',[])
        self.start_hold=data.get('start_hold',0)
        if 'allocations' in data:
            fleet={a.name:a for a in self.services}
            self.services=[fleet[r['name']] for r in data['allocations']]
            for a,r in zip(self.services,data['allocations']):
                a.tracks=r['tracks']
                a.sidetrack=set(r['sidings'])
                a.path=r['path']
        else:
            # A 0.4.0 save used a single path, even at a multi-track station.
            for a in self.services:
                a.tracks=[active(st,self.game.route.direction) for st in self.game.route.stations]
                a.sidetrack=set()
                a.path={}
        for a,t in zip(self.services,data.get('offsets',[])):a.offset=t
        if self.other and data.get('reverse'):self.other.restore(data['reverse'])
        elif self.other:
            # Pre-0.4.0.1 saves contain no opposing motion.
            self.other=None
        for a,m,rows in zip(self.services,data['motions'],data['schedules']):
            a.motion=Motion(**m)
            a.schedule=[tuple(row) for row in rows]
            a.index_stops()
        if self.is_opposite:return
        self.control=Interlocking(self)
        if self.other:self.other.control=self.control
        self.control.restore(data.get('interlocking'))
        self.lamp_key=None
        self.refresh_lamps()
        self.observe()
        self.protect()
