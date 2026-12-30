"""Weekday station departures and scheduled calls use the route's local clock."""
from math import isfinite
from running_times import reference, fit
from dense_dispatch import pass_time, shinkansen
import re

MAX_ROWS=1024
SECONDS=10**12


def manual(rows):
    if not isinstance(rows,list) or len(rows)>MAX_ROWS or not all(isinstance(r,dict) for r in rows):
        raise ValueError(f'每方向最多可編輯 {MAX_ROWS} 班，持續發車不受班數限制')
    return rows


def number(v,low,high,label):
    if type(v) not in (int,float) or not low<=v<=high or not isfinite(v):
        raise ValueError(f'{label}須介於 {low}～{high}')
    return float(v)


def clock(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:[01]\d|2[0-9]):[0-5]\d',value):
        raise ValueError('平日表發車時間格式錯誤')
    h,m=map(int,value.split(':'))
    return h*3600+m*60


def trip_key(table, direction, index, row):
    # Only concurrent trains need an extra suffix. Old files keep HH:MM keys.
    stamp = row[0] if isinstance(row, list) else row
    return table.get('keys', {}).get(direction, {}).get(str(index), stamp)


def trip_label(table, direction, index, row):
    if isinstance(row, list): return row[1]
    return table.get('labels', {}).get(direction, {}).get(str(index), table.get('day', '平日')+' '+row)


def published(route,table,opposite=False):
    """Pick the physical direction, independent of the player's chosen direction."""
    if not isinstance(table,dict):raise ValueError('路線沒有平日時刻表')
    rows=table.get(route.direction)
    ids=table.get('ids',[])
    if not isinstance(rows,list) or not rows or len(rows)>MAX_ROWS or not isinstance(ids,list):
        raise ValueError('缺少正確的平日發車資料')
    if not all(isinstance(k,str) for k in ids):raise ValueError('平日表車站代碼錯誤')
    start=route.start_time%86400
    if start<4*3600:start+=86400
    out=[]
    # Include through trains still en route at launch. At midnight keep the
    # preceding service day. A late run can cross into the next morning.
    duration=route.stations[-1]['scheduled_arrival']
    points_by_id={r.get('id'):float(r['center']) for r in
                  ([route.data['start_station']] if route.data.get('start_station') else [])+route.data['stations']}
    sign=1 if route.direction=='forward' else -1
    route_origin=(route.origin['center'] if sign==1 else route.length-route.origin['center']) if route.origin else 0.
    route_end=route.stations[-1]['center'] if sign==1 else route.length-route.stations[-1]['center']
    source_start=min(points_by_id.values()) if sign==1 else max(points_by_id.values())
    source_end=max(points_by_id.values()) if sign==1 else min(points_by_id.values())
    ref=reference(route.data,table,table.get('train'))
    ids_at={x:uid for uid,x in points_by_id.items()}
    def interpolate(timeline,x,departure):
        uid=ids_at.get(x)
        if uid in passes:return passes[uid]
        for index,(pos,a,b) in enumerate(timeline):
            if abs(pos-x)<.001:return b if departure else a
            if (pos-x)*sign>0 and index:
                prev,_,leave=timeline[index-1]
                if shinkansen(route.data):return pass_time(leave,a,(x-prev)/(pos-prev))
                return leave+(a-leave)*(x-prev)/(pos-prev)
        return None
    from traffic_sections import section,terminal
    edits=table.get('edits',{})
    if not isinstance(edits,dict) or not isinstance(edits.get(route.direction,{}),dict):
        raise ValueError('平日班次區間設定格式錯誤')
    changes=edits.get(route.direction,{})
    defaults=table.get('defaults',{})
    if not isinstance(defaults,dict) or not isinstance(defaults.get(route.direction,{}),dict):
        raise ValueError('原班表區間設定格式錯誤')
    originals=defaults.get(route.direction,{})
    # A second service number may represent the same physical consist.
    # Keep the longer path for AI. Selecting either number owns that slot.
    links = {}
    for field in ('coupled', 'variants'):
        groups = table.get(field, {})
        if not isinstance(groups, dict) or not isinstance(groups.get(route.direction, {}), dict):
            raise ValueError('共線班次對應格式錯誤')
        links.update(groups.get(route.direction, {}))
    if links:
        valid_keys = {trip_key(table, route.direction, i, row) for i, row in enumerate(rows)}
        if any(not isinstance(main, str) or key not in valid_keys or main not in valid_keys
               or main in links for key, main in links.items()):
            raise ValueError('找不到對應班次或共線班次重複連結')
    active = route.data.get('_active_trip') if not opposite else None
    player_key = active.get('key') if active and active.get('direction') == route.direction else None
    main_key = links.get(player_key, player_key)
    for index,trip in enumerate(rows):
        stamp=trip[0] if isinstance(trip,list) and trip else trip
        clock(stamp)
        stamp=trip_key(table,route.direction,index,trip)
        if stamp in links:
            continue
        original=originals.get(stamp,{})
        if not isinstance(original,dict):raise ValueError('原班次設定錯誤')
        edit=changes.get(stamp,original)
        # A published local's time belongs to its own origin. Keep this
        # anchor when the player trims just the far end of the trip.
        source=source_start
        if 'section' in original:
            section(route,original)
            uid=original['section'][0 if sign==1 else 1]
            source=points_by_id.get(uid,source_start)
        if not isinstance(edit,dict):raise ValueError('平日班次設定錯誤')
        extra={k:edit[k] for k in ('section','pattern','stops','finish','hold_seconds') if k in edit}
        origin,end=route_origin,route_end
        first=0
        length=duration
        departure_shift=0
        if 'section' in extra:
            match=section(route,extra)
            if match is None:continue
            first,past,depart_station=match
            if first:
                origin=depart_station['center'] if sign==1 else route.length-depart_station['center']
                departure_shift=depart_station['scheduled_arrival']+(depart_station['dwell'] if depart_station['stop_enabled'] else 0.)
            final=route.stations[past-1]
            end=final['center'] if sign==1 else route.length-final['center']
            length=final['scheduled_arrival']-departure_shift
        calls={}
        passes={}
        if isinstance(trip,list):
            if len(trip)!=3 or not isinstance(trip[2],list):raise ValueError('平日表停靠資料錯誤')
            when,name,points=trip
            previous=clock(when)
            for p in points:
                if not isinstance(p,list) or len(p)!=3 or type(p[0])!=int or not 0<=p[0]<len(ids):
                    raise ValueError('平日表車站編號錯誤')
                _,arr,dep=p
                a=number(arr,0,1800,'到站分')*60 if arr is not None else None
                b=number(dep,0,1800,'發車分')*60 if dep is not None else None
                if (a or b or 0)<=previous or (b or a)<(a or b):raise ValueError('平日表時刻順序不符')
                if a is not None and a==b:
                    if shinkansen(route.data):b+=30
                calls[ids[p[0]]]=(a,b)
                previous=b or a
            departure=clock(when)
            if ref and 'pattern' not in extra:
                calls,passes,_=fit(ref,ids_at.get(source),departure,calls)
                if calls:
                    arr,dep=next(reversed(calls.values()))
                    previous=dep or arr
            span=previous-departure
            # Clip the original station times to the selected driving section
            # or the double-track section that admits opposing trains.
            timetable=[(source,departure,departure)]
            for uid,(a,b) in calls.items():
                pos=points_by_id.get(uid)
                if pos is not None and (pos-source)*sign>0:
                    timetable.append((pos,a if a is not None else b,b if b is not None else a))
            if len(timetable)>1 and (abs(origin-source)>.001 or abs(end-source_end)>.001):
                begin=interpolate(timetable,origin,True)
                finish=interpolate(timetable,end,False)
                if begin is not None and finish is not None and finish>begin:
                    departure=begin
                    span=finish-begin
                    end_id=next((k for k,v in points_by_id.items() if abs(v-end)<.001),None)
                    if end_id is not None:
                        # A truncated opposing movement clears at its boundary station.
                        calls[end_id]=(finish,None)
            else:departure=clock(when)
        else:
            when=trip
            name=trip_label(table,route.direction,index,trip)
            span=length
            if source!=source_start:
                src=next((st for st in route.stations if abs((st['center'] if sign==1 else route.length-st['center'])-source)<.001),None)
                if src:departure_shift=max(0,departure_shift-src['scheduled_arrival']-(src['dwell'] if src['stop_enabled'] else 0))
            departure=clock(when)+departure_shift
        if not isinstance(name,str) or not name.strip():raise ValueError('平日表車次名稱無效')
        if 'pattern' in extra:
            calls={}
            span=length
        action,hold=terminal(extra)
        span+=hold
        if action=='turnback':span+=length
        dep=departure
        for day in (0,1):
            offset=dep+day*86400-start
            if day and offset>duration+1800:continue
            if offset+span+60<0:continue
            # The player occupies their own published departure slot.
            if not day and stamp == main_key:continue
            if not active and not opposite and not first and abs(offset)<.5:continue
            out.append(dict(name=('次日 ' if day else '')+name,offset=offset,train=table.get('train'),
                            _calls=calls,_passes=passes,_epoch=day*86400-start,**extra))
    return sorted(out,key=lambda r:r['offset'])


def apply_calls(service,world,row):
    """Pin timed calls, infer missing arrivals and interpolate passing points."""
    calls=row.get('_calls')
    if not calls:return
    epoch=row['_epoch']
    schedule=service.schedule
    last=-1
    departure=service.offset
    start=service.start
    for i,(s,_,_,wait,label) in enumerate(schedule):
        uid=world.ids.get(world.game.route.stations[service.first+i]['center'])
        if uid not in calls:continue
        arr,dep=calls[uid]
        if arr is not None:arr+=epoch
        if dep is not None:dep+=epoch
        if arr is None:arr=max(departure+1,dep-min(wait,60))
        if dep is None:
            dep=arr
            if i<len(schedule)-1:
                # Arrival-only published station. Preserve the reported time
                # and allow a short dwell before the next timed call.
                later=[(x or y)+epoch for x,y in calls.values() if (x or y)+epoch>arr]
                if later:dep+=min(wait,45,max(0,min(later)-arr-1))
        if arr<=departure or dep<arr:raise ValueError('地圖站序與平日停靠表不相容')
        for j in range(last+1,i):
            pos,_,_,_,st=schedule[j]
            frac=(pos-start)/(s-start)
            due=(pass_time(departure,arr,frac) if shinkansen(world.game.route.data)
                 else departure+(arr-departure)*frac)
            pass_id=world.ids.get(world.game.route.stations[service.first+j]['center'])
            if pass_id in row.get('_passes',{}):
                measured=row['_passes'][pass_id]+epoch
                if departure<measured<arr:due=measured
            schedule[j]=(pos,False,due,0.,st)
        schedule[i]=(s,True,arr,dep-arr,label)
        start=s
        departure=dep
        last=i
    if last<0:return
    # A user may shorten the line to a non-published terminal.
    for i in range(last+1,len(schedule)):
        s,stop,t,wait,label=schedule[i]
        t=max(t,departure+1)
        schedule[i]=(s,stop,t,wait,label)
        departure=t+wait


def repeat_config(raw,duration,exact=False):
    if not isinstance(raw,dict):raise ValueError('對向持續發車設定無效')
    first=number(raw.get('first',0),-SECONDS,SECONDS,'對向首班秒差')
    interval=number(raw.get('interval',300),1,SECONDS,'對向發車間隔')
    template={k:raw[k] for k in ('train','pattern','dwell','pace','stops','section','finish','hold_seconds') if k in raw}
    # Skip only expired slots, never alter the requested phase.
    span=duration if exact else duration*number(template.get('pace',100),70,160,'AI 運轉時分比例')/100
    return dict(first=first,interval=interval,template=template,
                next=max(0,int((-span-first)//interval)))


def repeat_row(cycle,ordinal):
    return dict(cycle['template'],name='接續 '+str(ordinal+1),
                offset=cycle['first']+ordinal*cycle['interval'])
