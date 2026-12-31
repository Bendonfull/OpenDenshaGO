"""OpenDenshaGO prototype: all geometry, train dynamics and scoring in Python/SI units."""
from __future__ import annotations
import bisect, copy, math, random, time
from braking import BrakeAdvisor, effective_deceleration
from route_gradients import validate_downhill
from dynamic_signals import SignalController
import route_indications, special_services, auto_driver
from events import EventJournal, validate_announcements
from route_objects import migrate, object_issues, remap_objects, new_id, service_objects
from station_scenery import validate_station_scene, stopping_side, resolve_stopping_track
from track_layout import TrackNetwork
from station_grades import StationGrades
from operational_events import OperationalEvents, definitions as validate_operational_events
from safety import SafetyController
from safety_profiles import settings as safety_settings, resolved_settings
from environment import (Environment, settings as environment_settings, station_settings,
                         planning_train, at_position, traction_acceleration, brake_acceleration, dwell_seconds)
from traction import TractionDrive, matching_power_fraction
from timetable_grid import schedule_grid, MAX_ARRIVAL_SECONDS, SCHEDULE_MARGINS
from driving_results import DrivingResults, grade as result_grade
from missions import configure as configure_mission, outcome as mission_outcome

from train_catalog import load_trains

TRAINS = load_trains()


def service_train(route, train_id):
    """Bind a speed ceiling to this run without changing the vehicle catalogue."""
    base = TRAINS[train_id]
    if route.speed_test:
        return dict(base, vmax=base['theoretical_max_kmh'])
    return base

def curve_acceleration(train):
    """Simplified comfort + tilt allowance, capped independently for track forces.
    Track cant is added separately by Route._curve_speed_limit.
    """
    curve=train.get('curve')
    if not curve: return train['lateral']
    angle=curve['max_tilt_deg'] if curve['tilt_enabled'] else 0
    return min(curve['max_unbalanced_mps2'],curve['comfort_lateral_mps2']+9.81*math.tan(math.radians(angle)))

def curve_group_boundaries(train):
    """Simulation grouping: 80 km/h baseline, radius scales with speed squared.

    Keep the metro bands for <=80 km/h. These are grouping thresholds only;
    raw curve limits still use each train's lateral/tilt allowance.
    """
    scale=max(1.,train['vmax']/80.)**2
    return tuple(radius*scale for radius in (400.,1000.,2500.))

MAX_SEGMENTS=20000
MAX_STATIONS=10000
MAX_TERRAIN=200000
HEIGHT_JOIN_TOLERANCE=.05

MODES = {'ground', 'underground', 'elevated', 'transition', 'absolute', 'smooth'}

def number(value, lo=-1e7, hi=1e7):
    value = float(value)
    if not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f'數值必須介於 {lo:g} 和 {hi:g}')
    return value

class Route:
    """Analytic tangent lines/circular arcs; s is horizontal engineering chainage."""
    def __init__(self, data, editing=False):
        if "schema_version" in data or "objects" in data or "operational_events" in data or "event_definitions" in data:
            data = migrate(data)
            self.data = data  # migrate() already made a private deep copy
        else:
            self.data = copy.deepcopy(data)
        self.safety_config = safety_settings(data)
        self.environment_config = environment_settings(data)
        self.gauge_mm = number(data.get("gauge_mm",1435),600,2000)
        trip = data.get('_active_trip')
        self.speed_test = isinstance(trip,dict) and trip.get('special') == 'test'
        # Special runs omit posted limits. Support the full vehicle schema
        # (up to 600 km/h) without changing the ordinary 400 km/h default.
        self.global_limit = (600 if self.speed_test else 400) if data.get('global_limit') in (None,'') else number(data['global_limit'],5,400)
        self.announcements = validate_announcements(data.get('announcements'))
        self.name = str(data.get('name', '自訂路線'))[:80]
        self.lat = number(data.get('lat', 25.03), -85, 85)
        self.projection_lat = number(data.get('projection_lat',self.lat), -85, 85)
        self.lon = number(data.get('lon', 121.56), -180, 180)
        self.heading = math.radians(number(data.get('heading', 0), -360, 360))
        self.start_time = number(data.get('start_time', 28800), 0, 86399)
        self.early = number(data.get('early', 30), 0, 600)
        self.late = number(data.get('late', 30), 0, 600)
        raw_ground = data.get('terrain', [[0, 0], [100000, 0]])
        if not 2 <= len(raw_ground) <= MAX_TERRAIN:
            raise ValueError('地形資料需至少兩點，最多 200000 點')
        self.ground = [(number(s,0,1e7),number(z,-500,9000)) for s,z in raw_ground]
        if any(b[0] <= a[0] for a,b in zip(self.ground,self.ground[1:])):
            raise ValueError('地形里程必須遞增')
        self.ground_s = [p[0] for p in self.ground]
        self.segments, self.ends = [], []
        self.warnings = []
        self.height_junctions=[];self.height_offsets=[];height_offset=0.
        x=y=s=0.0; heading=self.heading; last_z=self.terrain(0)
        raw = data.get('segments', [])
        if not 1 <= len(raw) <= MAX_SEGMENTS:
            raise ValueError('路線需 1–20000 個區段')
        for seg in raw:
            if seg.get('heading') is not None:
                heading=math.radians(number(seg['heading'],-360,360))
            length=number(seg.get('length',500),1,100000)
            radius=number(seg.get('radius',0),-1e12,1e12)
            if radius and abs(radius)<15: raise ValueError('彎道半徑至少 15 m，0 代表直線')
            if radius and length/abs(radius)>math.pi+1e-9: raise ValueError('每段圓弧不得超過 180 度')
            mode=seg.get('mode','ground')
            if mode not in MODES: raise ValueError('不支援的高度模式')
            offset=number(seg.get('offset',0),-300,300)
            if mode=='ground' and offset!=0: raise ValueError('貼地模式偏移必須為 0')
            if mode=='underground' and offset>=0: raise ValueError('地下模式偏移必須為負值')
            if mode=='elevated' and offset<=0: raise ValueError('高架模式偏移必須為正值')
            z_end=number(seg.get('z_end',last_z),-500,9000)
            # A transition is an absolute linear grade. Relative modes follow supplied terrain.
            item=dict(s=s,end=s+length,length=length,x=x,y=y,h=heading,radius=radius,
                      cant_mm=None if seg.get('cant_mm') is None else number(seg['cant_mm'],0,220),
                      mode=mode,offset=offset,z0=number(seg.get('z_start',last_z),-500,9000),z1=z_end,
                      grade_start=number(seg.get('grade_start',0),-10,10),grade_end=number(seg.get('grade_end',0),-10,10),
                      limit=None if seg.get('limit') in (None,'') else number(seg['limit'],5,400))
            if mode=='absolute' and seg.get('height_points') is not None:
                pts=seg['height_points']
                if not isinstance(pts,list) or not 2<=len(pts)<=MAX_TERRAIN: raise ValueError('固定高程點數無效')
                # Accept endpoint roundoff from 0.1.5.1 exports, without hiding malformed profiles.
                tolerance=1e-9
                pts=[(number(a,-tolerance,1+tolerance),number(b,-500,9000)) for a,b in pts]
                if abs(pts[0][0])<=tolerance: pts[0]=(0.0,pts[0][1])
                if abs(pts[-1][0]-1)<=tolerance: pts[-1]=(1.0,pts[-1][1])
                if pts[0][0]!=0 or pts[-1][0]!=1 or any(b[0]<=a[0] for a,b in zip(pts,pts[1:])): raise ValueError('固定高程點必須由 0 遞增至 1')
                if abs(pts[0][1]-item['z0'])>1e-7 or abs(pts[-1][1]-item['z1'])>1e-7: raise ValueError('固定高程端點不符')
                item['height_points']=pts
                item['height_t']=[a for a,b in pts]
            start_z=self._height(item,0)
            if self.segments:
                delta=start_z-last_z
                tolerated=abs(delta)<=HEIGHT_JOIN_TOLERANCE+1e-9
                if tolerated:height_offset+=delta
                if abs(delta)>1e-7:
                    index=len(self.segments)
                    message=(f'第 {index}、{index+1} 段接點高程差：原里程 {s:.3f} m，'
                             f'前段終點 {last_z:.6f} m、後段起點 {start_z:.6f} m，高差 {delta*1000:+.3f} mm；')
                    if tolerated:
                        message+='在 50 mm 容差內，坡度計算已排除接點落差；建議對齊端點高程'
                    else:
                        message+='高度不連續，超過 50 mm 容差，請插入切換坡道或緩坡銜接'
                        if not editing:raise ValueError(message)
                        self.warnings.append(message)
                    self.height_junctions.append(dict(severity='warning' if tolerated else 'error',code='height_junction_gap',
                        message=message,s=s,start_s=max(self.segments[-1]['s'],s-.5),end_s=min(item['end'],s+.5),
                        segment_index=index,previous_segment_index=index-1,segment_id=seg.get('id'),
                        previous_segment_id=raw[index-1].get('id'),height_before_m=last_z,height_after_m=start_z,
                        height_gap_mm=delta*1000,tolerated=tolerated,tolerance_mm=HEIGHT_JOIN_TOLERANCE*1000))
            self.height_offsets.append(height_offset)
            self.segments.append(item); self.ends.append(s+length)
            x,y,heading=self._xy(item,length)
            last_z=self._height(item,length); s+=length
        self.length=s
        validate_operational_events(self.data)
        self.objects = data.get("objects", [])
        if self.objects:
            issues = object_issues(data)
            if not editing and any(v["severity"]=="error" for v in issues):
                raise ValueError(issues[0]["message"])
            self.warnings.extend(v["message"] for v in issues if v['severity']=='error')
        self.door_margins={key:number(data.get('door_margins',{}).get(key,default),0,100)
                           for key,default in (('simple',20),('classic',10))}
        def platform_side(st,direction,scene):
            value=st.get('platform_side_'+direction,'right')
            if value not in ('left','right','both','random'):raise ValueError('月台方向必須為左側、右側、兩側或隨機')
            return stopping_side(scene, direction) or value
        def station(st, origin=False):
            scene=validate_station_scene(st.get('station_scene'))
            arrival=st.get('arrival')
            if not editing and not origin and arrival in (None,''):
                raise ValueError('抵達秒數尚有空白，請先自動計算或手動填寫')
            return dict(name=str(st.get('name','起始站' if origin else '車站'))[:50],
                passengers=station_settings(st),
                announcements=validate_announcements(st.get('announcements'),station=True),
                station_scene=scene,
                platform_side_forward=platform_side(st,'forward',scene),platform_side_backward=platform_side(st,'backward',scene),
                center=number(st.get('center',0),0,s),
                platform=None if st.get('platform') in (None,'') else number(st['platform'],10,1000),
                arrival=None if origin or arrival in (None,'') else number(arrival,1,MAX_ARRIVAL_SECONDS),
                dwell=number(st.get('dwell',20),0,600),stop_enabled=st.get('stop_enabled',True) is not False)
        if len(data.get('stations',[]))>MAX_STATIONS:raise ValueError('停靠站最多 10000 站')
        self.stations=[station(st) for st in data.get('stations',[])]
        self.origin=station(data['start_station'],True) if data.get('start_station') else None
        self.direction='forward'
        self.station_grades = None
        guidance=data.get('connection_guidance', {})
        if not isinstance(guidance, dict):raise ValueError('銜接參考車型設定必須是物件')
        if guidance.get('train_id') is not None and (not isinstance(guidance['train_id'],str) or guidance['train_id'] not in TRAINS):raise ValueError('未知的銜接參考車型')
        if guidance.get('speed_kmh') is not None:number(guidance['speed_kmh'],5,400)
        self.track_network=TrackNetwork(data)
        if not self.stations and not editing: raise ValueError('請至少加入一個停靠站')
        self.stations.sort(key=lambda v:v['center'])
        for a,b in zip(self.stations,self.stations[1:]):
            if b['center']<=a['center'] or (not editing and b['arrival']<=a['arrival']):
                raise ValueError('站點里程與到站時間都必須遞增')
        if self.origin and self.stations and self.origin['center']>=self.stations[0]['center']:
            raise ValueError('起始站中心必須在第一站之前')

    def terrain(self,s):
        i=max(0,min(len(self.ground)-2,bisect.bisect_right(self.ground_s,s)-1))
        a,b=self.ground[i],self.ground[i+1]
        t=max(0,min(1,(s-a[0])/(b[0]-a[0])))
        return a[1]+(b[1]-a[1])*t

    def _height(self,seg,d):
        if seg.get('height_points'):
            t=max(0,min(1,d/seg['length']));pts=seg['height_points']
            i=max(0,min(len(pts)-2,bisect.bisect_right(seg['height_t'],t)-1))
            a,b=pts[i],pts[i+1]
            return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0])
        if seg['mode']=='smooth':
            t=d/seg['length']
            return (2*t**3-3*t*t+1)*seg['z0']+(t**3-2*t*t+t)*seg['length']*seg['grade_start']+(-2*t**3+3*t*t)*seg['z1']+(t**3-t*t)*seg['length']*seg['grade_end']
        if seg['mode'] in ('absolute','transition'):
            return seg['z0']+(seg['z1']-seg['z0'])*d/seg['length']
        return self.terrain(seg['s']+d)+seg['offset']

    @staticmethod
    def _xy(seg,d):
        h=seg['h']; r=seg['radius']
        if r:
            h1=h+d/r
            chord=2*r*math.sin(d/(2*r)); mid=h+d/(2*r)
            return seg['x']+chord*math.sin(mid),seg['y']+chord*math.cos(mid),h1
        return seg['x']+math.sin(h)*d,seg['y']+math.cos(h)*d,h

    def point(self,s):
        s=max(0,min(self.length,s)); i=min(len(self.segments)-1,bisect.bisect_right(self.ends,s))
        seg=self.segments[i]; d=s-seg['s']; x,y,h=self._xy(seg,d)
        z=self._height(seg,d); ground=self.terrain(s)
        # Rail below DEM ground by >2 m is automatically classified as tunnel.
        tunnel=(z<ground-2) or seg['mode']=='underground'
        return dict(s=s,x=x,y=y,z=z,ground=ground,h=h,radius=seg['radius'],limit=seg['limit'],
                    cant_mm=seg['cant_mm'],gauge_mm=self.gauge_mm,
                    tunnel=tunnel,mode=seg['mode'],lat=self.lat+y/111320,
                    lon=self.lon+x/(111320*math.cos(math.radians(self.projection_lat))))

    def base_height_change(self,a,b):
        """Height work, excluding tolerated endpoint jumps, without editing geometry.

        The same segment index selects both height and accumulated join correction.
        This also handles a reversed boundary rounded one ULP into its neighbour.
        Real within-segment gradients (including tiny spikes) are kept intact.
        """
        def at(s):
            s=max(0,min(self.length,s))
            i=min(len(self.segments)-1,bisect.bisect_right(self.ends,s))
            seg=self.segments[i]
            return self._height(seg,s-seg['s'])-self.height_offsets[i]
        return at(b)-at(a)

    def height_change(self,a,b):
        change = self.base_height_change(a,b)
        profile = self.station_grades
        if profile and profile.spans:
            change += profile.mean_level(b)-profile.mean_level(a)
        return change

    def height_steps(self,xs):
        # All callers supply sorted service coordinates. Sample each endpoint
        # once. Keep join corrections and station work in the same arithmetic
        # order as height_change, including at a reverse segment boundary.
        source=getattr(self,'source',self)
        reverse=source is not self
        profile=self.station_grades
        adjust=profile and profile.spans
        ends=source.ends
        last=len(ends)-1
        previous=platform=0.
        for j,x in enumerate(xs):
            s=max(0.,min(self.length,self.length-x if reverse else x))
            i=min(last,bisect.bisect_right(ends,s))
            seg=source.segments[i]
            z=source._height(seg,s-seg['s'])-source.height_offsets[i]
            h=profile.mean_level(x) if adjust else 0.
            if j:yield (z-previous)+(h-platform)
            previous,platform=z,h

    def sampled_limits(self,xs,train):
        # Full train including the tail, in one sweep over sorted samples.
        values=self.effective_limits(train)
        length=train['length']
        lo=hi=0
        last=len(values)-1
        for x in xs:
            rear=max(0,x-length)+1e-9
            while lo<last and self.ends[lo]<=rear:lo+=1
            while hi<last and self.ends[hi]<=x:hi+=1
            yield values[hi] if lo==hi else min(values[lo:hi+1])

    def grade_between(self,a,b):
        a=max(0,min(self.length,a));b=max(0,min(self.length,b))
        return self.height_change(a,b)/(b-a) if b!=a else 0.

    def profile(self,step=10):
        count=min(20000,math.ceil(self.length/step))
        samples={self.length*i/count for i in range(count+1)}
        for ground_s in self.ground_s:
            # Reverse views retain the canonical terrain table.
            gs=self.length-ground_s if self.direction=='backward' else ground_s
            if 0<=gs<=self.length:samples.add(gs)
        for seg in self.segments:
            for boundary in (seg['s'],seg['end']):
                samples.add(boundary)
                if boundary>0:samples.add(max(0,boundary-.0001))
        return [self.point(s) for s in sorted(samples)]

    def raw_speed_limit(self,s,train):
        p=self.point(s)
        return min(self._curve_speed_limit(p['radius'],train,p.get('cant_mm')), self._section_speed_limit(p))

    def _curve_allowance(self,train):
        lateral = curve_acceleration(train)
        # Equivalent allowance for banked high-speed track. With the stock
        # N700S tilt enabled the reference is 270 km/h on R2500. Preserve
        # changes to the train's comfort/tilt settings and all posted caps.
        if (self.data.get('curve_profile') == 'tokaido_sanyo_n700'
                and train.get('curve_profile') == 'tokaido_sanyo_n700'):
            lateral += (270/3.6)**2/2500 - (.65 + 9.81*math.tan(math.radians(1)))
        return lateral

    def _curve_speed_limit(self,radius,train,cant_mm=None):
        # Positive crosslevel always raises the outside rail, in either
        # direction. Absence preserves the legacy N700 curve calibration.
        lateral = self._curve_allowance(train)
        if cant_mm is not None:
            base = curve_acceleration(train)
            gain = 9.81*cant_mm/self.gauge_mm
            if lateral > base:
                # R2500 calibration at 200 mm replaces, never stacks with,
                # the old constant correction.
                gain *= (lateral-base)/(9.81*200/1435)
            lateral = base+gain
        curve=math.sqrt(lateral*abs(radius))*3.6 if radius else 999
        return math.floor((min(train['vmax'],train.get('_regular_cap',self.global_limit),curve)+1e-9)/5)*5

    @staticmethod
    def _section_speed_limit(segment):
        limit=segment['limit']
        return math.floor((limit+1e-9)/5)*5 if limit is not None else math.inf

    def effective_limits(self,train):
        key=(train.get('_regular_cap',self.global_limit),train['length'],train['vmax'],self._curve_allowance(train),curve_acceleration(train),self.gauge_mm)
        cache=getattr(self,'_speed_cache',None)
        if cache is None:self._speed_cache={};cache=self._speed_cache
        if key in cache:return cache[key]
        segs=self.segments;values=[self._curve_speed_limit(seg['radius'],train,seg.get('cant_mm')) for seg in segs]
        # Train-specific bands keep gentle curves independent of sharp ones.
        # The same boundaries apply in both directions.
        boundaries=curve_group_boundaries(train)
        def curve_class(radius):
            return (radius>0, bisect.bisect_right(boundaries,abs(radius)))
        # OSM fillets often alternate arcs with short tangent connectors.
        # Join only same-sign, same-band curves across short connectors.
        i=0
        while i<len(segs):
            r=segs[i]['radius']
            if not r:i+=1;continue
            group=curve_class(r);end=i;j=i+1
            while j<len(segs):
                if segs[j]['radius']:
                    if curve_class(segs[j]['radius'])!=group:break
                    end=j;j+=1;continue
                k=j
                while k<len(segs) and not segs[k]['radius']:k+=1
                gap=(segs[k]['s'] if k<len(segs) else self.length)-segs[j]['s']
                if k<len(segs) and gap<train['length'] and curve_class(segs[k]['radius'])==group:end=k;j=k+1
                else:break
            low=min(values[i:end+1]);values[i:end+1]=[low]*(end-i+1);i=end+1
        # Only the geometric curve cap is shared by a group. A marked
        # section starts and ends at its own boundaries in either direction.
        values=[min(value,self._section_speed_limit(seg)) for value,seg in zip(values,segs)]
        # A release becomes usable only at boundary + train length. Require
        # another full train length before the following reduction (2L total).
        # Repeat when suppressing one rise exposes another at a former drop.
        while True:
            drops=[i for i in range(1,len(values)) if values[i]<values[i-1]]
            base=values[:]
            for i in range(1,len(values)):
                if base[i]>base[i-1]:
                    k=bisect.bisect_right(drops,i)
                    if k<len(drops):
                        j=drops[k]
                        if segs[j]['s']-segs[i]['s']<2*train['length']-1e-9:
                            held=values[i-1]
                            for n in range(i,j):values[n]=min(values[n],held)
            if values==base:break
        cache[key]=values
        return values

    def speed_limit(self,s,train):
        index=min(len(self.segments)-1,bisect.bisect_right(self.ends,max(0,min(self.length,s))))
        return self.effective_limits(train)[index]

    def permanent_train_speed_limit(self,s,train):
        """Limit for the full occupied train, with s measured at its front."""
        values=self.effective_limits(train)
        rear=max(0,s-train['length'])
        lo=min(len(values)-1,bisect.bisect_right(self.ends,rear+1e-9))
        hi=min(len(values)-1,bisect.bisect_right(self.ends,max(0,s)))
        return min(values[lo:hi+1])

    def train_speed_limit(self,s,train):
        base=self.permanent_train_speed_limit(s,train)
        incidents=getattr(self,'_operational_events',None)
        return incidents.limit_at(s,base) if incidents else base

    def speed_events(self,train):
        base=self.permanent_speed_events(train)
        incidents=getattr(self,'_operational_events',None)
        active=incidents.speed_limits() if incidents else ()
        if not active:return base
        limits=tuple((e['start_s'],e['end_s']+train['length'],e['speed_kmh']) for e in active)
        cached=getattr(self,'_temporary_speed_changes',None)
        if cached and cached[0] is base and cached[1]==limits:return cached[2]
        boundaries={s for a,b,_ in limits for s in (a,b)}
        points={e['s'] for e in base}|boundaries
        previous=self.train_speed_limit(0,train);result=[]
        for position in sorted(points):
            if position>self.length:continue
            limit=self.train_speed_limit(position,train)
            if limit!=previous:
                temporary=any(abs(position-boundary)<1e-7 for boundary in boundaries)
                result.append(dict(s=position,limit=limit,kind='speed',release=limit>previous,temporary=temporary))
                previous=limit
        self._temporary_speed_changes=(base,limits,result)
        return result

    def permanent_speed_events(self,train):
        """Actual front-position changes, shared by the distance display."""
        values=self.effective_limits(train)
        key=('events',train.get('_regular_cap',self.global_limit),train['length'],train['vmax'],self._curve_allowance(train),curve_acceleration(train),self.gauge_mm)
        if key in self._speed_cache:return self._speed_cache[key]
        candidates=set()
        for i in range(1,len(values)):
            if values[i]!=values[i-1]:
                boundary=self.segments[i]['s']
                candidates.update((boundary,boundary+train['length']))
        previous=self.permanent_train_speed_limit(0,train);events=[]
        for position in sorted(candidates):
            if position>self.length:continue
            limit=self.permanent_train_speed_limit(position,train)
            if limit!=previous:
                events.append(dict(s=position,limit=limit,kind='speed',release=limit>previous))
                previous=limit
        self._speed_cache[key]=events
        return events

def platform_length(station,train,route,mode='simple'):
    explicit=station.get('platform')
    return train['length']+2*route.door_margins[mode] if explicit in (None,'') else float(explicit)

class ReverseRoute(Route):
    """Exact reversed view of geometry. Canonical editor data remains forward-oriented."""
    def __init__(self,source):
        if not source.origin: raise ValueError('請先在工坊設定「起始站／逆向終點」')
        if not source.stations: raise ValueError('請先新增順向終點站')
        self.__dict__.update(source.__dict__)
        self.source=source;self.direction='backward';self._speed_cache={}
        # The former terminal is now the origin, not an arrival on this service.
        self.origin=dict(source.stations[-1],center=self.length-source.stations[-1]['center'],arrival=None)
        ordered=list(reversed(source.stations[:-1]))+[dict(source.origin)]
        self.stations=[dict(st,center=self.length-st['center'],arrival=None) for st in ordered]
        self.segments=[dict(seg,s=self.length-seg['end'],end=self.length-seg['s'],radius=-seg['radius']) for seg in reversed(source.segments)]
        self.ends=[seg['end'] for seg in self.segments]
    def point(self,s):
        s=max(0,min(self.length,s))
        p=self.source.point(self.length-s)
        # Select the entering segment at a boundary, not the segment just left.
        index=min(len(self.segments)-1,bisect.bisect_right(self.ends,s))
        seg=self.segments[index]
        return dict(p,s=s,h=p['h']+math.pi,radius=seg['radius'],limit=seg['limit'],cant_mm=seg['cant_mm'])

    def base_height_change(self,a,b):
        return self.source.base_height_change(self.length-a,self.length-b)


def departure_position(route,train):
    half=train['length']/2
    if route.origin:
        c=route.origin['center']
        if c<half or c+half>route.length: raise ValueError('起始月台中心太靠近路線邊界，列車無法完整放入路線')
        return c+half
    return train['length']


def service_route(data,direction='forward',start_station=None,end_station=None):
    if direction not in ('forward','backward'):raise ValueError('不支援的行車方向')
    source=Route(data,editing=True)
    if source.warnings:raise ValueError(source.warnings[0])
    station_ids={float(st['center']):i for i,st in enumerate(data.get('stations',[]))}
    for st in source.stations:st['station_id']=station_ids[st['center']]
    if source.origin:source.origin['station_id']=-1
    route=ReverseRoute(source) if direction=='backward' else source
    if start_station is not None:
        if isinstance(start_station,bool) or not isinstance(start_station,int):raise ValueError('起始站選擇無效')
        ordered=([route.origin] if route.origin else [])+route.stations
        index=next((i for i,st in enumerate(ordered) if st.get('station_id')==start_station),None)
        if index is None:raise ValueError('找不到指定起始站')
        if index==len(ordered)-1:raise ValueError('此方向已無下一站，請改選反方向')
        route.origin=dict(ordered[index],arrival=None,stop_enabled=True)
        route.stations=ordered[index+1:]
    if end_station is not None:
        end_index=next((i for i, st in enumerate(route.stations) if st['station_id']==end_station), None)
        if end_index is None:raise ValueError('指定終點不在本班次起站之後')
    else:
        end_index=len(route.stations)-1
    last_stop=next((i for i in range(end_index,-1,-1) if route.stations[i]['stop_enabled']),None)
    if last_stop is None:raise ValueError('此起站與方向的前方沒有停靠站，請設定至少一個停站或改選起站／方向')
    route.loop_seam=last_stop==len(route.stations)-1
    route.stations=route.stations[:last_stop+1]
    route.start_station_id=route.origin.get('station_id') if route.origin else None
    return route


def configure_station_grades(route, train, mode):
    stations = ([route.origin] if route.origin else []) + route.stations
    for st in stations:
        resolve_stopping_track(st.get('station_scene'), route.direction,
            entry=st is not route.origin, exit=bool(route.stations) and st is not route.stations[-1],
            stop_enabled=st is route.origin or st['stop_enabled'])
    rebuild_station_grades(route,train,mode)


def rebuild_station_grades(route, train, mode):
    default_platform = train['length']+2*route.door_margins[mode]
    route.station_grades = StationGrades(route,train['length'],default_platform)
    route._live_grid = None
    route._safety_geometry_cache = {}
    route._approach_geometry_cache = {}


def create_game(data,train='metro',mode='simple',direction='forward',start_station=None,*,progress=None,mission_id=None,record_detail=False,service_clock=None,player_trip=None):
    mission = None
    if '_active_trip' in data or '_regular_calls' in data:
        data = {k:v for k,v in data.items() if k not in ('_active_trip','_regular_calls')}
    if player_trip is not None:
        if mission_id is not None:raise ValueError('任務和指定車次請擇一')
        from player_trip import prepare, pin
        canonical = migrate(data)
        # Only station data and the service clock are changed before Route()
        # makes its private working copy of the line.
        data = dict(canonical, stations=copy.deepcopy(canonical['stations']),
                    start_station=copy.deepcopy(canonical.get('start_station')))
        if isinstance(player_trip,dict) and 'special' in player_trip:
            direction,start_station,end_station,timed,departure = special_services.prepare(data,player_trip,TRAINS[train])
        else:
            direction,start_station,end_station,timed,departure = prepare(data,player_trip)
    elif mission_id is not None:
        canonical = migrate(data)
        mission, data, start_station, end_station = configure_mission(canonical, mission_id, TRAINS)
        train, mode, direction = mission['train'], mission['mode'], mission['direction']
    else:
        end_station = None
    route=service_route(data,direction,start_station,end_station)
    if progress:progress(1, '驗證路線、車站與車型')
    if mode not in ('simple','classic'):raise ValueError('不支援的遊戲模式')
    base=service_train(route,train)
    configure_station_grades(route,base,mode)
    forecast,_=planning_train(route,base,train,conservative=True)
    def check():
        if progress:progress(1, '檢查班次坡度')
    validate_downhill(route,forecast,departure_position(route,forecast),
                      route.stations[-1]['center']+forecast['length']/2,check=check)
    needs_schedule=mission is not None or direction=='backward' or start_station is not None or any(st['arrival'] is None for st in route.stations)
    if not needs_schedule:
        validation=copy.deepcopy(data)
        validation['stations']=[st for st in validation['stations'] if float(st['center'])<=route.stations[-1]['center']]
        Route(validation)  # Validate only this service's supplied timetable.
    if player_trip is not None and timed and route.stations[-1]['station_id'] in timed:
        # Complete scheduled calls already fix the running times. Pass points
        # use distance interpolation, without a second physics timetable.
        if progress:progress(60,'套用指定列車到發時刻與通過站')
        for st in route.stations:
            st['arrival'] = st['center']-route.origin['center']
    elif needs_schedule:
        schedule=automatic_schedule(data,train,data.get('schedule_difficulty','normal'),mode,True,direction,_route=route,progress=progress)
        for st,leg in zip(route.stations,schedule['legs']):st.update(arrival=leg['arrival'],prediction_leg_seconds=leg['minimum_seconds'],planned_dwell=leg['dwell_seconds'],planned_passengers=leg['passengers_after'])
    if player_trip is not None and timed:pin(route,timed,departure,train)
    for st in route.stations:st.update(scheduled_arrival=st['arrival'],predicted_arrival=st['arrival'],actual_arrival=None)
    adjustments=[]
    if not needs_schedule and (resolved_settings(data,base)['system']!='off' or route.environment_config['enabled']):
        schedule=automatic_schedule(data,train,data.get('schedule_difficulty','normal'),mode,False,direction,_route=route,_adjust=True,progress=progress)
        for st,leg in zip(route.stations,schedule['legs']):
            st.update(planned_dwell=leg['dwell_seconds'],planned_passengers=leg['passengers_after'])
            st['prediction_leg_seconds']=leg['minimum_seconds']
            if st['arrival']!=leg['arrival']:
                adjustments.append(dict(station=st['name'],previous=st['arrival'],arrival=leg['arrival']))
                st['predicted_arrival']=leg['arrival']
    if service_clock is not None:route.start_time=service_clock
    if (route.data.get('_active_trip') or {}).get('special'):
        mission=special_services.configure(route)
    game=Game(route,train,mode,prepared_tracks=True);game.schedule_adjustments=adjustments
    game.mission=mission
    if mission is not None or player_trip is not None:game.canonical_route=canonical
    game.driving_results.detail=record_detail
    if record_detail:game.driving_results.sample(game,'service.ready')
    if adjustments:game.message=f'依號誌／天氣預測 {len(adjustments)} 站可能晚到；原定時刻與評分基準不變，按 P 發車'
    return game


def continue_service(game,action='turnback',*,progress=None):
    if getattr(game,'trip',{}).get('special'):raise ValueError('特別運行結束，請回班次選單重新發車')
    if action not in ('turnback','lap'):raise ValueError('不支援的續行方式')
    if not game.done or game.failure or not game.results or game.results[-1].get('missed') or game.results[-1].get('passed'):
        raise ValueError('請先在終點停妥並開門完成班次')
    if game.v>.001:raise ValueError('請先停妥')
    data=game.canonical_route or game.route.data;direction=game.route.direction
    if action=='lap':
        if not data.get('loop'):raise ValueError('此路線未設定為環線')
        canonical=Route(data,editing=True)
        if not canonical.origin:raise ValueError('環線需要起始站')
        a,b=canonical.point(canonical.origin['center']),canonical.point(canonical.stations[-1]['center'])
        if math.hypot(a['x']-b['x'],a['y']-b['y'])>30:raise ValueError('環線首尾站位置不相接')
        endpoint_id=max(range(len(data['stations'])),key=lambda i:float(data['stations'][i]['center'])) if direction=='forward' else -1
        if game.route.stations[-1].get('station_id')!=endpoint_id:raise ValueError('本班次提前終停，無法直接開始下一圈；可選擇折返')
        start=None
    else:
        direction='backward' if direction=='forward' else 'forward'
        start=game.route.stations[-1].get('station_id')
    new=create_game(data,game.train_id,game.mode,direction,start,progress=progress,record_detail=game.driving_results.detail,service_clock=game.route.start_time+max(game.t,game.release))
    new.sky_epoch=game.sky_epoch
    new.run_id=game.run_id
    score=game.driving_results.report(game)['score']
    new.prior_report_count=game.prior_report_count+int(not game.auto_used)
    new.prior_advanced_sum=game.prior_advanced_sum+(score or 0)
    new.prior_emergencies=game.emergencies
    new.prior_overspeed=game.overspeed
    new.prior_traffic_penalty=getattr(game,"prior_traffic_penalty",0)+game.world.impact()["penalty"]
    new.prior_incident_score=game.incidents.score_delta
    new.route.start_time=game.route.start_time+max(game.t,game.release)
    new.traction.temperature=game.traction.temperature
    new.traction.brake_temperature=game.traction.brake_temperature
    new.traction.step(max(0.,game.release-game.t),0.,0.)
    new.results=copy.deepcopy(game.results);new.overspeed=game.overspeed;new.emergencies=game.emergencies
    new.incidents.score_delta=game.incidents.score_delta
    if game.auto_used:
        new.overspeed=new.prior_overspeed=game.prior_overspeed
        new.emergencies=new.prior_emergencies=game.prior_emergencies
        new.incidents.score_delta=new.prior_incident_score=game.prior_incident_score
        new.prior_traffic_penalty=getattr(game,'prior_traffic_penalty',0)
    new.service_result_offset=len(new.results)
    new.run_number=getattr(game,'run_number',1)+1
    new.message='已準備'+('下一圈' if action=='lap' else '折返班次')+'；停站時間已計入，按 P 發車'
    return new

class Game:
    def __init__(self,route,train='metro',mode='simple',*,prepared_tracks=False,restoring=False):
        self.route=route; self.base_train=service_train(route,train); self.train=dict(self.base_train); self.train_id=train
        route.safety_config=resolved_settings(route.data,self.train)
        self.terminal_station=next((st['name'] for st in reversed(route.stations) if st['stop_enabled']),'')
        if mode not in ('simple','classic'):raise ValueError('不支援的遊戲模式')
        self.mode=mode
        self.autopilot=False
        self.auto_used=False
        self.auto_status=''
        self.trip=route.data.get('_active_trip') or {}
        self.nonstop=self.trip.get('special') in ('test','transfer')
        for station in route.stations:
            station.setdefault('scheduled_arrival',station['arrival'])
            station.setdefault('predicted_arrival',station['arrival'])
            station.setdefault('actual_arrival',None)
        self._last_prediction_update=0.
        # Resolve per service and stop/pass mode; authored JSON preferences stay unchanged.
        if not prepared_tracks:
            configure_station_grades(route,self.train,mode)
        for station in ([route.origin] if route.origin else [])+route.stations:
            route.track_network.check_station_clearance(station,platform_length(station,self.train,route,mode),
                route.length-station['center'] if route.direction=='backward' else station['center'])
            side=stopping_side(station.get('station_scene'), route.direction) or station['platform_side_'+route.direction]
            if not restoring:station['platform_side']=random.choice(('left','right')) if side=='random' else side
        self.door_side=None
        self.sky_epoch=int(time.time())
        self.journal=EventJournal()
        self.driving_results=DrivingResults()
        self.run_id=self.journal.session_id
        self.prior_report_count=0
        self.prior_advanced_sum=self.prior_emergencies=self.prior_overspeed=self.prior_incident_score=0
        self.mission=self.canonical_route=None
        self.history_seq=None
        self.history_retry_at=0.
        self.history_error=''
        self._approached=set(); self._departure_pending=True; self._departure_station=route.origin
        if any(st['center']+self.train['length']/2>route.length for st in route.stations):
            raise ValueError('末站停車線超出路線，請延長末段')
        if route.stations[0]['center']+self.train['length']/2<=departure_position(route,self.train):
            raise ValueError('第一個停靠站太靠近起點')
        self.s=departure_position(route,self.train); self.v=0.; self.t=0.; self.notch=0
        self.emergency=False; self.paused=True; self.reverse=False; self.index=0
        self.results=[]; self.overspeed=0.; self.emergencies=0; self.stop_arrival=None
        self.doors=False; self.release=0.; self.done=False; self.failure=None; self.skipped_dwell=False; self.message='按 P 開始；W 加速、S 減速。'
        self.traction=TractionDrive(self.train)
        self.environment=Environment(self)
        self.initial_passengers=self.environment.passengers
        self.initial_mass_t=self.train.get('_dynamics', {}).get('mass_t', self.base_train.get('reference_mass_t'))
        self.environment_schedule_warning=''
        from runtime_planning import RuntimePlanner
        self.prediction_planner=RuntimePlanner(self)
        self.incidents=OperationalEvents(self,restoring=restoring)
        self.route._operational_events=self.incidents
        self._signal_controller=SignalController(self)
        from simulation_world import SimulationWorld
        self.world=SimulationWorld(self,restoring)
        self.safety=SafetyController(self)
        if self.environment.config['enabled'] and self.route.length>20000 and not self.environment.lightweight:
            from weather_preparation import WeatherPreparations
            self.environment.preparations=WeatherPreparations(self)
            self.environment.preparations.initialize()
        if restoring:return
        self.environment.step()
        if self.environment.config['passengers'].get('initial',{}).get('mode')=='range':self.replan_environment()

    def refresh_station_grades(self):
        from safety_patterns import SafetyPatterns
        rebuild_station_grades(self.route,self.train,self.mode)
        self._advice_incident_signature = None
        self._signal_controller.approaches.cache.clear()
        self._signal_controller.approaches.patterns = None
        if self.safety.enabled:
            self.safety.patterns = SafetyPatterns(self.route,self.train,self.safety.config)
        if getattr(self.environment,'preparations',None):
            self.environment.preparations.schedule()
        if self.prediction_planner.busy:
            self.prediction_planner.request()

    def replan_environment(self,defer=False):
        if not self.environment.config['enabled'] or self.index>=len(self.route.stations) or self.done:return
        if self.environment.lightweight:
            # Retain the loading-time leg durations. Actual time, remaining
            # distance and boarding time are propagated by update_predictions.
            self._last_prediction_update=-1.
            return
        self.prediction_planner.request()

    def apply_speed_schedule(self,legs,event_ids):
        if not event_ids or all(e.get('schedule_booked') for e in self.incidents.records if e['id'] in event_ids):return
        import incident_timing
        events=[e for e in self.incidents.records if e['id'] in event_ids and not e.get('schedule_booked')]
        # Joint estimates are cumulative. Keep separate shares so that an
        # order cancelled before entry can be withdrawn independently.
        estimates=[e.get('speed_preview',{}) for e in events]
        for e in events:incident_timing.withdraw(self,e)
        for i,(st,leg) in enumerate(zip(self.route.stations[self.index:],legs),self.index):
            delay=max(0,math.ceil(leg.get('speed_delay_seconds',0)-1e-9))
            weights=[v.get(str(i),0) for v in estimates]
            if not sum(weights):weights=[1]*len(events)
            cumulative=assigned=0
            for e,w in zip(events,weights):
                cumulative+=w
                part=round(delay*cumulative/sum(weights))
                e.setdefault('speed_preview',{})[str(i)]=part-assigned
                assigned=part
            st['operational_delay_seconds']=st.get('operational_delay_seconds',0)+delay
            st['operational_arrival']=st['scheduled_arrival']+st['operational_delay_seconds']
            st['predicted_arrival']=max(st['predicted_arrival'],st['operational_arrival'])
        for event in self.incidents.records:
            if event['id'] in event_ids:event['schedule_booked']=True
        self.incidents._remember_stations()

    def apply_environment_schedule(self,legs,offset):
        departure=offset
        for st,leg in zip(self.route.stations[self.index:],legs):
            if st['predicted_arrival']<departure+leg['minimum_seconds']:
                st['predicted_arrival']=max(st['predicted_arrival'],math.ceil(offset+leg['arrival']),math.ceil(departure+leg['minimum_seconds']))
            st.update(planned_dwell=leg['dwell_seconds'],planned_passengers=leg['passengers_after'])
            st['prediction_leg_seconds']=leg['minimum_seconds']
            departure=st['predicted_arrival']+leg['dwell_seconds']
        self.environment_schedule_warning=''
        self.incidents._remember_stations()

    def update_predictions(self):
        if self.t-self._last_prediction_update<1 or self.done:return
        self._last_prediction_update=self.t;departure=max(self.t,self.release if self.doors else self.t);changed=False
        for i in range(self.index,len(self.route.stations)):
            st=self.route.stations[i];previous=self.route.stations[i-1] if i else self.route.origin
            begin=previous['center']+self.train['length']/2 if previous else self.train['length']
            stop=st['center']+self.train['length']/2
            seconds=st.get('prediction_leg_seconds')
            if seconds is None:
                last=(previous.get('arrival') or 0) if previous else 0
                if last and previous['stop_enabled']:
                    last+=previous.get('planned_dwell',previous['dwell'])
                seconds=max(0,st['arrival']-last)
            if i==self.index:seconds*=max(0,min(1,(stop-self.s)/max(1,stop-begin)))
            # The first seconds accelerating out of a station can temporarily
            # increase a distance-based ETA. Let the calibrated prediction
            # recover while preserving the scheduled and incident floors.
            floor=st.get('operational_arrival',st['scheduled_arrival'])
            if not st.get('calibrated_leg'):floor=max(floor,st['predicted_arrival'])
            prediction=max(floor,departure+seconds)
            if abs(prediction-st['predicted_arrival'])>1e-6:st['predicted_arrival']=prediction;changed=True
            departure=prediction+(st.get('planned_dwell',st['dwell']) if st['stop_enabled'] else 0)
        if changed:self.incidents._remember_stations()

    def time_record(self,station,actual):
        return dict(scheduled_arrival=station['scheduled_arrival'],operational_arrival=station.get('operational_arrival',station['scheduled_arrival']),predicted_arrival=station['predicted_arrival'],
                    actual_arrival=actual,service_start_time=self.route.start_time)

    def effective_controls(self):
        emergency=self.emergency or self.safety.emergency
        brake=8 if emergency else max(0,-self.notch,self.safety.brake_level,self.world.guard)
        power=0 if emergency or brake or self.doors else max(0,self.notch)
        return power,brake,emergency

    def emit(self, kind, station=None, **data):
        if station:
            data.update(station=station['name'],station_id=station.get('station_id'),
                        door_side=station.get('platform_side'),
                        station_announcements=station.get('announcements',{}))
        event=self.journal.emit(kind,self.t,self.s,direction=self.route.direction,terminal_station=self.terminal_station,**data)
        self.driving_results.event(self,event)
        return event

    def journey_events(self):
        if self.reverse or self.doors or self.v<.02: return
        if self._departure_pending:
            self._departure_pending=False
            target=next((st for st in self.route.stations[self.index:] if st['stop_enabled']),None)
            self.emit('train.departed',self._departure_station,
                      next_station=target['name'] if target else '',
                      next_stop_enabled=target['stop_enabled'] if target else True)
        st=self.target()
        if st and self.index not in self._approached:
            distance=self.route.announcements.get('approach_distance_m',max(300,min(2500,self.v*25)))
            if self.s>=st['stop']-distance:
                self._approached.add(self.index)
                self.emit('station.approaching',st,stop_enabled=st['stop_enabled'])

    def target(self):
        if self.index>=len(self.route.stations): return None
        st=self.route.stations[self.index]
        return dict(st,platform=platform_length(st,self.train,self.route,self.mode),stop=st['center']+self.train['length']/2)

    def limit(self):
        return self.route.train_speed_limit(self.s,self.train)

    def dispatch_wait(self):
        # Old checkpoints may have a pending dispatch with closed doors.
        if self.done or self.index or self.doors or not self._departure_pending:
            return 0.
        return max(0., self.world.start_hold-self.t)

    def set_autopilot(self,enabled,agreed=False):
        auto_driver.toggle(self,enabled,agreed)
        if self.auto_used:self.mark_unscored()

    def mark_unscored(self):
        self.auto_used=True
        for r in self.results[getattr(self,'service_result_offset',0):]:
            r['score']=None

    def command(self,cmd):
        if self.autopilot:
            if cmd=='emergency' and not self.done:self.set_autopilot(False)
            elif cmd in ('power','brake','coast','reverse','doors','release'):
                self.message='請先在駕駛頁關閉自動駕駛再操作'
                return
        if cmd=='resume_obstruction':
            if not self.failure or self.failure['kind']!='track_obstruction_collision':return
            self.failure=None;self.done=False;self.paused=True;self.emergency=False;self.reverse=False;self.notch=-1;self.v=0.
            self.message='已從碰撞位置準備續行；扣分保留，時刻表不調整，按 P 開始'
            self.emit('incident.resumed',message=self.message)
            return
        if self.done:return
        if cmd=='safety_confirm':
            self.message=self.safety.confirm();return
        previous_notch=self.notch
        if cmd=='skip_dwell':
            origin=self.dispatch_wait()
            if (not self.doors and not origin) or abs(self.v)>0.001:
                self.message='請先停妥，限始發待發或開門停站時使用';return
            until=self.world.start_hold if origin else self.release
            if until-self.t<=5 and not origin:
                self.message='距發車已不足或等於 5 秒，無須跳過';return
            target=until-5 if until-self.t>5 else until
            skipped=target-self.t
            self.t=target;self.skipped_dwell=True
            self.driving_results.sample(self,'dwell.skipped')
            self.traction.step(skipped,0.,0.)
            self.environment.step()
            self.incidents.update()
            self.world.skip()
            if origin:
                self.message='已跳過始發等待｜'+('距預定發車 5 秒' if self.t<until else '請確認號誌及進路')
            else:self.message='已跳過停站時間｜將於5秒後發車'
            return
        if not self.paused:self.incidents.update()
        if cmd=='pause': self.paused=not self.paused
        elif cmd=='power' and not self.emergency and not self.doors: self.notch=min(len(self.traction.limits),self.notch+1)
        elif cmd=='brake' and not self.emergency: self.notch=max(-8,self.notch-1)
        elif cmd=='coast' and not self.emergency: self.notch=0
        elif cmd=='emergency':
            if not self.emergency:
                self.emergencies+=1; self.emit('train.emergency_brake',self._departure_station if self.doors else self.target() or self._departure_station)
            self.emergency=True; self.notch=-8; self.message='緊急剎車鎖定；停妥後按 X 解除'
        elif cmd=='release':
            if self.v<0.001: self.emergency=False; self.notch=-1; self.message='緊急剎車已解除'
        elif cmd=='reverse':
            if self.v<0.001 and not self.doors:
                self.reverse=not self.reverse; self.message='倒車微調（限 5 km/h）' if self.reverse else '前進'
        elif cmd=='horn': self.message='鳴笛！'; self.emit('train.horn')
        elif cmd=='doors': self.station_action()
        if self.notch!=previous_notch: self.emit('train.notch_changed',previous=previous_notch,notch=self.notch)

    def station_action(self):
        if self.paused: self.message='請先按 P 恢復模擬'; return
        if self.v>0.001: self.message='列車仍在移動，不能開門'; return
        if self.nonstop:
            self.message='空車運行，終點停妥後自動結算'
            return
        if self.doors:
            if self.t<self.release: self.message=f'待發車：還需 {math.ceil(self.release-self.t)} 秒'; return
            leaving=self.world.wait_for_exit()
            if leaving:
                self.message=f'請等 {leaving} 出站並出清匯流區再關門';return
            through=self.world.wait_for_pass()
            if through:
                self.message=f'本站待避 {through}，請等車尾出清再關門';return
            self.emit('doors.closed',self._departure_station)
            self.doors=False; self.door_side=None; self.skipped_dwell=False; self.message='車門關閉，可以發車'
            self.incidents.update()
            if self.index>=len(self.route.stations):
                self.done=True;self.message='終點延長停留完成；本次行程完成';self.emit('service.completed',self._departure_station)
            return
        st=self.target()
        if not st: return
        if not st['stop_enabled']:self.message='本站設定為過站，無須開門';return
        error=self.s-st['stop']
        if abs(error)>self.route.door_margins[self.mode]+0.01: self.message=f'超出開門容許範圍 ±{self.route.door_margins[self.mode]:g} m'; return
        platform_ok=(self.s<=st['center']+st['platform']/2+0.01 and
                     self.s-self.train['length']>=st['center']-st['platform']/2-0.01)
        if not platform_ok: self.message='列車未完整進入月台，無法開門；請調整位置或月台長度'; return
        arrival_time=self.stop_arrival if self.stop_arrival is not None else self.t
        delta=arrival_time-st.get('operational_arrival',st['scheduled_arrival']); ontime=-self.route.early<=delta<=self.route.late
        position_score=max(0,100-abs(error)*20)
        timing_score=max(0,100-max(0,abs(delta)- (self.route.early if delta<0 else self.route.late))*2)
        result=dict(station=st['name'],door_side=st['platform_side'],error_cm=round(error*100,2),time_delta=round(delta,2),
                    arrival=round(arrival_time,2),ontime=ontime,missed=False,
                    score=round((position_score+timing_score)/2,1))
        result.update(self.time_record(st,round(arrival_time,2)))
        self.route.stations[self.index]['actual_arrival']=round(arrival_time,2)
        self.emit('station.arrived',st,error_cm=result['error_cm'],ontime=ontime)
        self.emit('doors.opened',st)
        self._departure_station=st; self._departure_pending=True
        if self.auto_used:result['score']=None
        self.results.append(result); self.index+=1; self.doors=True; self.door_side=st['platform_side']; self.notch=-2; self.reverse=False
        passenger_seconds=self.environment.open_doors(st,self.index>=len(self.route.stations))
        dwell=dwell_seconds(self.route,st,passenger_seconds)
        self.release=max(self.t,st.get('operational_arrival',st['arrival']))+dwell;self.skipped_dwell=False
        if self.environment.config['enabled']:self.replan_environment()
        self.message=f"{st['name']}：{'超過' if error>=0 else '未達'} {abs(error)*100:.1f} cm，{'準點' if ontime else '早到' if delta<0 else '晚點'}"
        self.message+='；'+{'left':'左側','right':'右側','both':'兩側'}[self.door_side]+'開門'
        if self.index>=len(self.route.stations):
            extended=any(e['status']=='active' and e['kind']=='extended_dwell' and self.incidents.runtime_stations.get(e['station_id'],{}).get('center')==st['center'] for e in self.incidents.records)
            if extended or self.environment.config['enabled'] and self.release>self.t:self.message+='；請完成停留與上下客，再關門結束班次'
            else:self.done=True; self.message+='；本次行程完成'; self.emit('service.completed',st)

    def finish_nonstop(self,st):
        t=self.stop_arrival if self.stop_arrival is not None else self.t
        error=self.s-st['stop']
        test=self.trip['special']=='test'
        score=min(100,100*self.trip['reference_seconds']/max(t,.01)) if test else 100
        result=dict(station=st['name'],door_side=None,error_cm=round(error*100,2),
                    time_delta=None,arrival=round(t,2),ontime=True,missed=False,score=round(score,1))
        result.update(self.time_record(st,result['arrival']))
        self.route.stations[self.index]['actual_arrival']=result['arrival']
        if self.auto_used:result['score']=None
        self.results.append(result)
        self.emit('station.arrived',st,error_cm=result['error_cm'],ontime=True)
        self.index+=1
        self.done=self.paused=True
        self.notch=-2
        self.message=(f"測試完成，耗時 {t:.2f} 秒" if test else
                      f"調度完成，距首班發車 {self.trip['deadline']-self.route.start_time-t:.1f} 秒")
        self.emit('service.completed',st)

    def tick(self,dt):
        self.prediction_planner.poll()
        if self.paused or self.done: return
        # Fixed/small-step integration is essential for centimetre-scale stop reporting.
        self.t+=dt
        self.environment.step()
        self.incidents.update()
        self.update_predictions()
        if self.done:return
        self.world.advance()
        self.safety.step()
        if self.autopilot:
            auto_driver.drive(self)
            if self.done:return
        direction=-1 if self.reverse else 1
        if self.v*3.6>self.derailment_limit():
            self.fail('derailed','嚴重超速，列車脫軌');return
        a, b = max(0,self.s-.5), min(self.route.length,self.s+.5)
        grade=self.route.grade_between(a,b)
        rail_grade = grade
        profile = self.route.station_grades
        if profile.spans and b > a:
            rail_grade = (self.route.base_height_change(a,b)+profile.level(b)-profile.level(a))/(b-a)
        power,brake_level,effective_emergency=self.effective_controls()
        brake=brake_acceleration(self.train,brake_level/8,effective_emergency)
        natural=-effective_deceleration(brake,grade*direction,self.v)
        traction,gear_slip,wheel_slip=self.traction.output(self.train,power,self.v,natural,dt)
        acceleration=traction+natural
        if self.nonstop and self.v==0 and power<=0:
            # A stationary working can still time out. Also process a saved
            # stopping position or a checkpoint exactly on a passing point.
            acceleration=0.
        elif self.doors or self.v==0 and power<=0:
            self.traction.step(dt,0.,0.)
            self.v=0.
            self.driving_results.periodic(self)
            return
        old=self.v; new=max(0,self.v+acceleration*dt)
        cap=(5 if self.reverse else 1000)/3.6
        new=min(cap,new)
        moving_dt=min(dt,old/-acceleration) if acceleration<0 and new==0 and old>0 else dt
        self.traction.step(moving_dt,(old+new)*.5,traction,gear_slip,wheel_slip,
                           brake=brake,emergency=effective_emergency)
        if moving_dt<dt:self.traction.step(dt-moving_dt,0.,0.)
        distance=(old+new)*0.5*moving_dt
        # s is horizontal chainage; v is speed along the 3D grade.
        previous_s=self.s
        next_s=self.s+direction*distance/math.sqrt(1+rail_grade*rail_grade)
        if self.mission and self.mission.get('no_signal_violation') and not self.safety.enabled:
            self.safety.observe_unprotected_move(next_s)
        if self.world.services or self.world.control.enabled:
            next_s,new=self.world.constrain(next_s,new)
            distance=abs(next_s-previous_s)*math.hypot(1,rail_grade)
        self.s=next_s; self.v=new
        excess = self.v*3.6-self.limit()
        self.driving_results.motion(self,dt,moving_dt,old,new,distance,traction,brake,power,brake_level,effective_emergency,excess)
        self.driving_results.periodic(self)
        self.safety.after_move(previous_s)
        if new>0: self.stop_arrival=None
        elif old>0: self.stop_arrival=self.t-dt+moving_dt
        if distance>0 and (self.s<=self.train['length'] or self.s>=self.route.length):
            self.s=max(self.train['length'],min(self.route.length,self.s))
            self.fail('buffer_collision','撞到路線端點止擋');return
        if self.v*3.6>self.derailment_limit():
            self.fail('derailed','嚴重超速，列車脫軌');return
        if excess>1: self.overspeed+=dt
        self.incidents.update()
        if self.done:return
        self.journey_events()
        st=self.target()
        while st and not st['stop_enabled'] and self.s>=st['stop']:
            crossed=self.t-min(dt,max(0,self.s-st['stop'])/max(.001,self.v))
            delta=crossed-st.get('operational_arrival',st['scheduled_arrival']);ontime=-self.route.early<=delta<=self.route.late
            self.route.stations[self.index]['actual_arrival']=round(crossed,2)
            self.results.append(dict(station=st['name'],passed=True,missed=False,error_cm=None,
                time_delta=round(delta,2),arrival=round(crossed,2),ontime=ontime,
                score=max(0,100-max(0,abs(delta)-(self.route.early if delta<0 else self.route.late))*2),**self.time_record(st,round(crossed,2))))
            if self.nonstop:
                self.results[-1].update(score=100,ontime=True,time_delta=None)
            if self.auto_used:self.results[-1]['score']=None
            self.emit('station.passed',st)
            self.index+=1;self.message=f"通過 {st['name']}（過站）"
            if self.index>=len(self.route.stations):self.done=True;self.paused=True;self.v=0;self.message+='；本次行程完成';self.emit('service.completed',st)
            st=self.target()
        if self.nonstop:
            stopped=st and st['stop_enabled'] and self.v==0 and abs(self.s-st['stop'])<=self.route.door_margins[self.mode]+.01
            if self.trip['special']=='transfer':
                t=self.stop_arrival if stopped and self.stop_arrival is not None else self.t
                if self.route.start_time+t>=self.trip['deadline']-1e-7:
                    self.fail('first_train','首班車已發車，調度逾時')
                    return
            if stopped:
                self.finish_nonstop(st)
                return
            if st and st['stop_enabled'] and self.s>st['stop']+max(50,self.route.door_margins[self.mode]+20):
                self.fail('missed_terminal','已越過終點停車區')
                return
        if st and self.s>st['stop']+max(50,self.route.door_margins[self.mode]+20):
            self.results.append(dict(station=st['name'],missed=True,score=None if self.auto_used else 0,error_cm=None,time_delta=None,ontime=False,**self.time_record(st,None)))
            self.emit('station.missed',st)
            self.index+=1; self.message=f"通過 {st['name']}，漏停扣分"
            if self.index>=len(self.route.stations): self.message+='；前方為路線止擋，請停車'

    def fail(self,kind,message):
        if self.failure:return
        self.emit('service.failed',self._departure_station if self.doors else self.target() or self._departure_station,reason=kind,message=message)
        self.failure=dict(kind=kind,speed=round(self.v*3.6,2),position=self.s)
        self.done=True;self.paused=True;self.v=0;self.notch=-8;self.doors=False
        self.message=message+('，遊戲結束；可選擇從碰撞位置續行（不調整時刻表）' if kind=='track_obstruction_collision' else '，遊戲結束；請重新開始')

    def derailment_limit(self):
        rule=self.train['derailment'];limit=self.route.permanent_train_speed_limit(self.s,self.train)
        return min(self.train['vmax']*rule['absolute_speed_ratio'],max(limit*rule['limit_ratio'],limit+rule['minimum_excess_kmh']))

    def platform_warnings(self):
        return [f"{st['name']}：月台 {platform_length(st,self.train,self.route,self.mode):g} m 短於列車 {self.train['length']:g} m，無法完整停靠"
                for st in ([self.route.origin] if self.route.origin else [])+self.route.stations
                if platform_length(st,self.train,self.route,self.mode)<self.train['length']]

    def legacy_score(self, single=False):
        if self.auto_used:return None
        if self.failure and self.failure['kind']!='track_obstruction_collision':
            return 0
        offset=getattr(self,'service_result_offset',0) if single else 0
        rows=[r for r in self.results[offset:] if r.get('score') is not None]
        overspeed=self.overspeed-(self.prior_overspeed if single else 0)
        emergencies=self.emergencies-(self.prior_emergencies if single else 0)
        incident_score=self.incidents.score_delta-(self.prior_incident_score if single else 0)
        penalty=self.world.impact()['penalty']+(0 if single else getattr(self,'prior_traffic_penalty',0))
        if self.nonstop and self.done:rows=rows[-1:]
        return round(max(0,max(0,sum(r['score'] for r in rows)/max(1,len(rows))-overspeed*.2-emergencies*5)+incident_score-penalty),1)

    def result_summary(self):
        advanced=self.driving_results.report(self)
        if self.auto_used:
            return dict(advanced=advanced,legacy=None,auto_used=True,scored=False,
                        cumulative=dict(runs=self.prior_report_count,score=None,grade=None,legacy=None),
                        mission=mission_outcome(self,advanced))
        run_count=self.prior_report_count+1
        run_score=round((self.prior_advanced_sum+advanced['score'])/run_count,1)
        return dict(advanced=advanced, legacy=self.legacy_score(single=True),
                    cumulative=dict(runs=run_count, score=run_score, grade=result_grade(run_score), legacy=self.legacy_score()),
                    mission=mission_outcome(self,advanced))

    def state(self,include_stations=True):
        self.prediction_planner.poll()
        p=self.route.point(self.s); st=self.target(); limit=self.limit()
        p['rail_z'] = p['z'] + self.route.station_grades.level(self.s)
        grade=self.route.grade_between(self.s-.5,self.s+.5)
        p['effective_grade_percent'] = 100*grade
        if self.safety.enabled:self.safety.refresh()
        power,brake,effective_emergency=self.effective_controls()
        coasting=-effective_deceleration(0.,-grade if self.reverse else grade,self.v)
        _,gear_slip,wheel_slip=self.traction.output(self.train,power,self.v,coasting)
        traction=self.traction.state(power,self.v,gear_slip,wheel_slip)
        ahead=[dict(distance=event['s']-self.s,limit=event['limit'],kind='speed',release=event['release'],temporary=event.get('temporary',False))
               for event in self.route.speed_events(self.train) if self.s<event['s']<=self.s+5000]
        distance=st['stop']-self.s if st else None
        assistance=None
        if self.mode=='simple' and not self.done:
            # Only speed restrictions invalidate this geometric envelope. Stops
            # and obstructions are already part of BrakeAdvisor's target key.
            signature=tuple((e['id'],e['start_s'],e['end_s'],e['speed_kmh']) for e in self.incidents.speed_limits())
            if getattr(self,'_advice_incident_signature',None)!=signature or not hasattr(self,'_brake_advisor'):
                self._brake_advisor=BrakeAdvisor(self.route,self.train);self._advice_incident_signature=signature
            assistance=self._brake_advisor.advice(self)
        if not hasattr(self,"_signal_controller"):
            self._signal_controller=SignalController(self)
        wayside=route_indications.view(self,self._signal_controller.evaluate(self))
        overrides=dict(getattr(self,"signal_overrides",{}))
        summary=self.result_summary() if self.done else None
        mission=summary['mission'] if summary else mission_outcome(self,None)
        # Opening a stop advances the schedule index immediately. The departure
        # event belongs to the station just served until forward motion starts.
        departing=self.index>0 and self._departure_pending and self._departure_station and not self.done and not self.nonstop
        departure=None
        if departing:
            departure=dict(station=self._departure_station['name'],time=self.route.start_time+self.release,
                           ready=self.t>=self.release,closed=not self.doors)
        return dict(autopilot=self.autopilot and not self.done,auto_used=self.auto_used,
                    auto_status=self.auto_status if self.autopilot and not self.done else '',
                    departure=departure,traffic=self.world.state(),result_summary=summary,mission=mission,record_detail=self.driving_results.detail,
                    history_error=self.history_error,traction=traction,environment=self.environment.state(traction['wheel_slip']),prediction_lightweight=self.environment.lightweight,prediction_updating=self.prediction_planner.busy,environment_schedule_warning=self.environment_schedule_warning,schedule_adjustments=getattr(self,'schedule_adjustments',[]),safety=self.safety.state(curve=self.mode=='simple'),safety_brake_level=self.safety.brake_level,safety_emergency=self.safety.emergency,effective_notch=-brake if brake else power,effective_emergency=effective_emergency,can_resume_obstruction=bool(self.failure and self.failure['kind']=='track_obstruction_collision'),incident_score=self.incidents.score_delta,operational_events=self.incidents.state(),service_station_updates=list(self.incidents.station_updates.values()),wayside=wayside,signal_overrides=overrides,signal_override_until=dict(getattr(self,"signal_override_until",{})),terminal_station=self.terminal_station,session_id=self.journal.session_id,event_seq=self.journal.seq,announcements=self.route.announcements,start_station_id=getattr(self.route,'start_station_id',None),player_trip=self.route.data.get('_active_trip'),service_start_time=self.route.start_time,run_number=getattr(self,'run_number',1),can_continue=not self.trip.get('special') and self.done and not self.failure and bool(self.results) and not self.results[-1].get('missed') and not self.results[-1].get('passed'),is_loop=bool(self.route.data.get('loop')),can_lap=bool(self.route.data.get('loop')) and getattr(self.route,'loop_seam',True),s=self.s,speed=self.v*3.6,clock=self.route.start_time+self.t,elapsed=self.t,sky_epoch=self.sky_epoch,
            notch=self.notch,emergency=self.emergency,paused=self.paused,reverse=self.reverse,
            game_mode=self.mode,train_id=self.train_id,service_direction=self.route.direction,
            mainline=self.route.track_network.at(self.s,self.route.direction),
            door_margin=self.route.door_margins[self.mode],platform_warnings=self.platform_warnings(),
            service_stations=[dict(st,platform=platform_length(st,self.train,self.route,self.mode)) for st in (([self.route.origin] if self.route.origin else [])+self.route.stations if include_stations else [])],
            point=p,target=st,distance=distance,limit=limit,restrictions=ahead[:20],global_limit=self.route.global_limit,
            eta=(self.route.start_time+self.t+max(0,distance)/self.v) if st and self.v>.2 else None,
            schedule=self.route.start_time+st.get('operational_arrival',st['arrival']) if st else None,
            predicted_schedule=self.route.start_time+st['predicted_arrival'] if st else None,
            brake_distance=self.v*self.v/(2*self.train['brake']),assistance=assistance,
            doors=self.doors,door_side=self.door_side,door_station_id=self._departure_station.get('station_id') if self.doors and self._departure_station else None,wait=max(0,self.release-self.t) if self.doors else 0,
            results=self.results,service_index=self.index,service_result_offset=getattr(self,'service_result_offset',0),overspeed=self.overspeed,emergencies=self.emergencies,
            score=self.legacy_score(),
            done=self.done,failure=self.failure,derailment_limit=self.derailment_limit(),
            dispatch_wait=self.dispatch_wait(),skipped_dwell=self.skipped_dwell,message=self.message,train={k:v for k,v in self.train.items() if k not in ('_dynamics_plan','appearance')},curve_group_boundaries_m=curve_group_boundaries(self.train))

def from_coordinates(coords, radius=300, name='匯入路線'):
    """[lon,lat] polyline -> tangent straight/circular arc alignment (local projection)."""
    if not 2<=len(coords)<=10000: raise ValueError('需 2–10000 個路線點')
    radius=number(radius,15,50000)
    lon,lat=coords[0][:2]; lon=number(lon,-180,180); lat=number(lat,-85,85)
    points=[((number(p[0],-180,180)-lon)*111320*math.cos(math.radians(lat)),
             (number(p[1],-85,85)-lat)*111320) for p in coords]
    lengths=[]; headings=[]
    for a,b in zip(points,points[1:]):
        length=math.hypot(b[0]-a[0],b[1]-a[1])
        if length<2: raise ValueError('路線點相距至少 2 m；請先簡化密集 GPS 點')
        lengths.append(length); headings.append(math.atan2(b[0]-a[0],b[1]-a[1]))
    trims=[0.]*len(points); turns=[0.]*len(points)
    for i in range(1,len(points)-1):
        turn=(headings[i]-headings[i-1]+math.pi)%(2*math.pi)-math.pi
        if abs(turn)>math.radians(170): raise ValueError('轉角過大，請修改控制點')
        turns[i]=turn; trims[i]=radius*math.tan(abs(turn)/2)
    segments=[]
    for i,length in enumerate(lengths):
        line=length-trims[i]-trims[i+1]
        if line<1: raise ValueError('指定 R 太大，圓弧無法放入控制點之間；請減小 R 或移動控制點')
        segments.append(dict(length=line,radius=0,mode='ground',offset=0,limit=None))
        turn=turns[i+1]
        if abs(turn)*radius>=1:
            segments.append(dict(length=abs(turn)*radius,radius=math.copysign(radius,turn),mode='ground',offset=0,limit=None))
        elif abs(turn)>1e-8:
            raise ValueError('小轉角產生不足 1 m 的圓弧，請簡化控制點')
    total=sum(s['length'] for s in segments)
    if total<700: raise ValueError('原型路線至少需 700 m，供長編組起步與停靠')
    return dict(name=name,lat=lat,lon=lon,heading=math.degrees(headings[0]),start_time=28800,early=30,late=30,
                terrain=[[0,0],[total,0]],segments=segments,
                stations=[dict(name='終點站',center=total-250,platform=450,arrival=max(120,round(total/12)),dwell=20)])

def automatic_schedule(data, train_id='metro', difficulty='normal', mode='simple', recompute=False, direction='forward',_route=None,_adjust=True,_start=None,_initial_speed=0.,_environment_start=None,_environment_iteration=0, *, progress=None):
    """One speed envelope across all stations; passing stations never reset speed or dwell."""
    repeated = _environment_iteration > 0
    def report(percent, stage):
        if progress:
            scaled = (_environment_iteration * 100 + percent) / 3 if repeated else percent
            progress(scaled, stage)
    report(2, '檢查線形、車站與坡度')
    if not isinstance(difficulty,str) or difficulty not in SCHEDULE_MARGINS:raise ValueError('不支援的難度')
    if mode not in ('simple','classic'):raise ValueError('不支援的遊戲模式')
    if direction not in ('forward','backward'):raise ValueError('不支援的行車方向')
    route=_route if _route is not None else Route(data,editing=True)
    if route.warnings: raise ValueError(route.warnings[0])
    repeated = route.environment_config['enabled'] and route.environment_config['passengers']['demand']=='clock'
    if direction=='backward' and _route is None:route=ReverseRoute(route)
    base=service_train(route,train_id)
    if route.station_grades is None:
        configure_station_grades(route,base,mode)
    train,passenger_stops=planning_train(route,base,train_id,**(_environment_start or {}));result=copy.deepcopy(data)
    result['schedule_difficulty']=difficulty
    result['stations'].sort(key=lambda st:float(st['center']))
    stations=route.stations
    if not stations:raise ValueError('請先新增停靠站')
    start=departure_position(route,train) if _start is None else _start
    targets=[st['center']+train['length']/2 for st in stations]
    if targets[0]<=start or targets[-1]>route.length:raise ValueError('站點停車線必須在起始月台之後且不超出路線')
    validation_train=planning_train(route,base,train_id,conservative=True,**(_environment_start or {}))[0] if route.environment_config['enabled'] else train
    validate_downhill(route,validation_train,start,targets[-1],check=lambda:report(6, '檢查線形、車站與坡度'))
    report(10, '規劃號誌及限速')
    from signal_schedule import NormalSignalPlan
    plan=NormalSignalPlan(route,train,start,check=lambda:report(10, '規劃號誌及限速'))
    report(20, '建立自適應排時節點')
    xs=schedule_grid(route,train,start,targets,plan,lambda:report(20, '建立自適應排時節點'))
    indices={x:bisect.bisect_left(xs,x) for x in targets}
    count=len(xs)
    limits=[]
    caps=(route.train_speed_limit(x,train) for x in xs) if getattr(route,'_operational_events',None) else route.sampled_limits(xs,train)
    for i,cap in enumerate(caps):
        if i%2048==0:report(25+10*i/count, '套用限速與車尾解限')
        limits.append(cap/3.6)
    report(35, '套用保安與號誌速度曲線')
    speeds=plan.apply(xs,limits,check=lambda:report(35, '套用保安與號誌速度曲線'))
    del limits
    for st,target in zip(stations,targets):
        if st['stop_enabled']:speeds[indices[target]]=0
    grades=[];distances=[]
    for i,dz in enumerate(route.height_steps(xs)):
        a,b=xs[i],xs[i+1]
        if i%2048==0:report(40+10*i/count, '計算各段坡度')
        grade=dz/(b-a)
        grades.append(grade);distances.append((b-a)*math.sqrt(1+grade*grade))
    for i in range(len(xs)-2,-1,-1):
        if i%2048==0:report(50+20*(count-i)/count, '逆推全線制動曲線')
        decel=effective_deceleration(at_position(train,(xs[i]+xs[i+1])/2)['brake'],grades[i])
        if decel<=0:raise ValueError('下坡超過常用制動能力，請加長緩坡')
        speeds[i]=min(speeds[i],math.sqrt(speeds[i+1]**2+2*decel*distances[i]))
    speeds[0]=min(speeds[0],_initial_speed);elapsed=[0.]
    for i,ds in enumerate(distances):
        if i%2048==0:report(70+25*i/count, '順推牽引與累加行車時間')
        v=speeds[i]
        section_train=at_position(train,(xs[i]+xs[i+1])/2)
        accel=traction_acceleration(section_train,v,matching_power_fraction(section_train,v))-.012-.000012*v*v-9.81*grades[i]
        reachable=v*v+2*accel*ds
        if reachable<=0 and v<.01:raise ValueError('上坡超過起步牽引能力，請加長緩坡')
        speeds[i+1]=min(speeds[i+1],math.sqrt(max(0,reachable)))
        if v+speeds[i+1]<=1e-8:raise ValueError('站點過近或限速過低，無法估算行車時間')
        elapsed.append(elapsed[-1]+2*ds/(v+speeds[i+1]))
    report(95, '彙整停靠站與過站時刻')
    departure=0.;last_elapsed=0.;legs=[];warnings=list(dict.fromkeys(plan.warnings));ratio,extra=SCHEDULE_MARGINS[difficulty];carry=0.
    for index,(st,target) in enumerate(zip(stations,targets)):
        if platform_length(st,train,route,mode)<train['length']:
            warnings.append(f"{st['name']}：月台短於列車，停站時無法開門")
        duration=elapsed[indices[target]]-last_elapsed
        recommended=max(math.floor(departure)+1,math.ceil(departure+duration*(1+ratio)+(extra if st['stop_enabled'] else 0)))
        manual=not recompute and direction=='forward' and st['arrival'] is not None
        arrival=st['arrival']+carry if manual else recommended
        adjusted=False
        if manual and (plan.enabled or route.environment_config['enabled']) and _adjust and arrival<departure+duration:
            arrival=max(arrival,recommended);adjusted=True
        if manual and arrival!=st['arrival']:
            carry=arrival-st['arrival'];adjusted=True
            warnings.append(f"{st['name']}：依常態號誌限速順延至 {arrival:g} 秒")
        if arrival<departure+duration:warnings.append(f"{st['name']}：手動時刻早於理論可達時間，已保留")
        if legs and arrival<=legs[-1]['arrival']:raise ValueError('手動抵達時間與前站衝突；請修改或清空後重算')
        if arrival>MAX_ARRIVAL_SECONDS:raise ValueError('抵達時刻超過 30 天排時上限')
        if direction=='forward' and _route is None:result['stations'][index]['arrival']=arrival
        exchange=passenger_stops.get(index,{})
        dwell=dwell_seconds(route,st,exchange.get('required_seconds',0)) if st['stop_enabled'] else 0
        legs.append(dict(station=st['name'],minimum_seconds=round(duration,1),arrival=arrival,manual=manual and not adjusted,adjusted=adjusted,
                         dwell_seconds=dwell,passengers_after=exchange.get('passengers'),passenger_exchange=exchange,
                         station_id=st.get('station_id'),stop_enabled=st['stop_enabled'],pass_speed_kmh=round(speeds[indices[target]]*3.6,2)))
        departure=arrival+dwell;last_elapsed=elapsed[indices[target]]
    if repeated and route.environment_config['passengers']['enabled'] and _environment_iteration<2:
        forecast=dict(_environment_start or {},forecast_times=[leg['arrival'] for leg in legs])
        solved=automatic_schedule(data,train_id,difficulty,mode,recompute,direction,_route=route,_adjust=_adjust,
                                  _start=_start,_initial_speed=_initial_speed,_environment_start=forecast,
                                  _environment_iteration=_environment_iteration+1,progress=progress)
        if _route is None and direction=='forward':
            for st,leg in zip(solved['route']['stations'],solved['legs']):st['arrival']=leg['arrival']
        return solved
    if route.environment_config['enabled']:warnings.append('天氣排時採本班預定天氣中的最低黏著；載客按停站需求預估，過站不更新。')
    report(99, '時刻演算完成')
    return dict(route=result,legs=legs,warnings=warnings,direction=direction,signal_aware=plan.enabled,
                environment_aware=route.environment_config['enabled'],node_count=count,distance_km=(targets[-1]-start)/1000)


def adjust_remaining_schedule(game,changed_index,old_dwell):
    """Replan an added stop from the live position, keeping unrelated lateness."""
    from runtime_planning import LONG_ROUTE_METERS
    if game.route.length>LONG_ROUTE_METERS:
        game.prediction_planner.request('stop',changed_index,old_dwell)
        return
    route=copy.copy(game.route);route.stations=game.route.stations[game.index:]
    schedule=automatic_schedule(game.route.data,game.train_id,game.route.data.get('schedule_difficulty','normal'),
                                game.mode,True,game.route.direction,_route=route,_start=game.s,_initial_speed=game.v,
                                _environment_start=dict(count=game.environment.passengers,weather=game.environment.weather,elapsed=game.t))
    apply_remaining_schedule(game,schedule['legs'],changed_index,old_dwell,game.t)


def apply_remaining_schedule(game,legs,changed_index,old_dwell,started):
    ratio,extra=SCHEDULE_MARGINS[game.route.data.get('schedule_difficulty','normal')]
    departure=started;carry=0.
    changed=changed_index if isinstance(changed_index,dict) else {changed_index:old_dwell}
    for offset,(st,leg) in enumerate(zip(game.route.stations[game.index:],legs)):
        minimum=departure+leg['minimum_seconds']*(1+ratio)+(extra if st['stop_enabled'] else 0)
        before=st['predicted_arrival'];st['predicted_arrival']=max(before+carry,math.ceil(minimum))
        carry=max(carry,st['predicted_arrival']-before)
        if game.index+offset in changed and 'original_dwell' not in st:carry+=st['dwell']-changed[game.index+offset]
        departure=st['predicted_arrival']+(max(st['dwell'],leg.get('dwell_seconds',st['dwell'])) if st['stop_enabled'] else 0)
    game.incidents._remember_stations()

def split_route(data,position):
    data=migrate(data)
    if any(v['severity']=='error' for v in object_issues(data)): raise ValueError('請先修正沿線物件定位，再處理線形')
    route=Route(data,editing=True);s=number(position,0,route.length)
    if len(route.segments)>=MAX_SEGMENTS:raise ValueError('線段已達 20000 段上限')
    index=min(len(route.segments)-1,bisect.bisect_right(route.ends,s));seg=route.segments[index];d=s-seg['s']
    if d<1 or seg['length']-d<1:raise ValueError('剪切後兩段長度均須至少 1 m，請避開端點')
    result=copy.deepcopy(data);left=copy.deepcopy(data['segments'][index]);right=copy.deepcopy(left)
    left['length']=d;right['length']=seg['length']-d
    right['heading']=(math.degrees(route._xy(seg,d)[2])+180)%360-180
    if seg['mode'] in ('absolute','transition','smooth'):
        left['z_start']=seg['z0'];left['z_end']=route._height(seg,d)
        right['z_start']=left['z_end'];right['z_end']=seg['z1']
        if seg.get('height_points'):
            t=d/seg['length'];z=left['z_end'];pts=seg['height_points']
            left['height_points']=[[u/t,h] for u,h in pts if u<t]+[[1,z]]
            right['height_points']=[[0,z]]+[[(u-t)/(1-t),h] for u,h in pts if u>t]
        if seg['mode']=='smooth':
            t=d/seg['length'];L=seg['length']
            slope=((6*t*t-6*t)*seg['z0']+(-6*t*t+6*t)*seg['z1'])/L+(3*t*t-4*t+1)*seg['grade_start']+(3*t*t-2*t)*seg['grade_end']
            left.update(grade_start=seg['grade_start'],grade_end=slope)
            right.update(grade_start=slope,grade_end=seg['grade_end'])
    left['id']=new_id('seg');right['id']=new_id('seg')
    result['segments'][index:index+1]=[left,right]
    remap_objects(result)
    Route(result,editing=True)
    return dict(route=result,index=index,position=s)
