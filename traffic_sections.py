"""Station ranges shared by both directions. Indices refer to route.stations."""
from traffic_calendar import number


def section(route, row):
    """Return [first scheduled call, past last call), plus the actual origin.
    The two physical station IDs stay fixed when the player reverses.
    An empty ID denotes the corresponding end of the available line.
    """
    n=len(route.stations)
    bounds=row.get('section')
    if bounds is None:return 0,n,route.origin
    if not isinstance(bounds,list) or len(bounds)!=2 or not all(isinstance(v,str) for v in bounds):
        raise ValueError('AI 運行區間需指定兩個車站代碼')
    source=route.data
    centers={s.get('id'):float(s['center']) for s in
             ([source['start_station']] if source.get('start_station') else [])+source['stations']}
    if any(uid and uid not in centers for uid in bounds):
        raise ValueError('AI 運行區間含不存在的車站，請重新選擇起訖站')
    lo=centers[bounds[0]] if bounds[0] else -1.
    hi=centers[bounds[1]] if bounds[1] else route.length+1
    if lo>=hi:raise ValueError('AI 起訖站重複或站序錯誤')
    if route.direction=='backward':lo,hi=route.length-hi,route.length-lo
    stops=[route.origin]+route.stations
    usable=[i for i,st in enumerate(stops) if lo-.001<=(st['center'] if st else 0.)<=hi+.001]
    if len(usable)<2:return None
    return usable[0],usable[-1],stops[usable[0]]


def selected(route,rows,notes):
    kept=[]
    for i,row in enumerate(rows):
        match=section(route,row)
        if match is None:
            if row.get('finish')=='turnback':raise ValueError('折返區間超出可行駛的路段')
            notes.append(str(row.get('name',i+1))+' 與本次可用路段無共同行駛區間，未排班')
            continue
        kept.append(row)
    return kept


def terminal(row):
    finish=row.get('finish','clear')
    if finish not in ('clear','turnback','siding'):raise ValueError('AI 終到處理無效')
    extra=0
    if finish!='clear':
        extra=number(row.get('hold_seconds',60 if finish=='turnback' else 180),0,86400,'終到附加秒數')
    return finish,extra


def release_time(service):
    _,_,arrival,wait,_=service.schedule[-1]
    return arrival+wait
