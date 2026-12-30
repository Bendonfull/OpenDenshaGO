"""Per-run special services. All coordinates are ordinals in the driving direction."""
from traffic_calendar import clock
from math import ceil

NAMES = {'extra':'臨時加班車', 'night':'夜行列車', 'transfer':'營運前調度列車', 'test':'夜間無速限測試'}
# Curated simulation profiles, not published train services. The first group
# is for longer exchanges, the second for shorter calls. Middle section runs through.
NIGHT = {
    'n700s': (160,'静岡 岡山 広島','新横浜 熱海 浜松 姫路 小倉'),
    'e5_10': (160,'仙台 新青森','大宮 宇都宮 盛岡 木古内'),
    'hsr': (160,'台北 台中','板橋 台南'),
    'jr223_2000': (95,'京都 近江今津','高槻 山科 堅田'),
    'e353': (95,'八王子 大月','立川 富士山'),
    'keisei_ae': (105,'青砥 新鎌ヶ谷','日暮里 空港第２ビル'),
    'e233_1000': (75,'赤羽 東京 横浜','浦和 上野 品川 川崎 桜木町'),
    'e235': (65,'品川 新宿 池袋 上野','新橋 涉谷 秋葉原'),
    'jr323': (70,'天王寺 京橋','鶴橋 西九条'),
    'metro': (60,'北投 台北車站','關渡 士林 中正紀念堂 大安'),
    'c341': (60,'板橋 台北車站','亞東醫院 西門 忠孝復興 市政府 南港'),
    'krtc': (60,'美麗島 左營','高雄國際機場 高雄車站 橋頭火車站'),
    'osaka30000': (55,'梅田 なんば','新大阪 本町 天王寺'),
    'toei5500': (55,'新橋 日本橋','五反田 泉岳寺 浅草'),
    'marunouchi2000': (55,'新宿 東京','中野坂上 赤坂見附 銀座 後楽園'),
    'ginza1000': (50,'上野 銀座','日本橋 新橋 赤坂見附 表参道')
}


def profile(data):
    speed, hubs, calls = NIGHT.get(data.get('recommended_train'), (65,'',''))
    long = speed >= 90
    dwell = {s:120 if long else 75 for s in hubs.split()}
    dwell.update({s:60 if long else 45 for s in calls.split()})
    return dict(speed=speed, dwell=dwell)


def first_train(table):
    morning = [t for side in ('forward','backward') for row in table.get(side, [])
               if 4*3600 <= (t:=clock(row[0] if isinstance(row,list) else row)) < 12*3600]
    return min(morning, default=6*3600)


def prepare(data, choice, train):
    from player_trip import prepare as published
    kind, side = choice['special'], choice.get('direction')
    if not isinstance(kind,str) or kind not in NAMES or side not in ('forward','backward'):
        raise ValueError('特別運行種類或方向無效')
    if not data.get('start_station'):
        raise ValueError('特別運行需要起始站')
    table = data.get('traffic',{}).get('weekday') or {}
    day = table.get('day','平日')
    if choice.get('day',day) != day:
        raise ValueError('班表已變更，請重新選擇')
    dep = choice.get('departure')
    if type(dep) is not int or not 0 <= dep < 86400:
        raise ValueError('請選擇發車時間')
    if kind in ('night','test') and 5*3600 <= dep < 20*3600:
        raise ValueError('請選擇 20:00 至翌日 04:59 發車')
    pts = sorted(enumerate([data['start_station'],*data['stations']],-1),
                 key=lambda p:float(p[1]['center']),reverse=side=='backward')
    start, end = choice.get('start',0), choice.get('end',len(pts)-1)
    info = dict(special=kind, direction=side, day=day, name=NAMES[kind], departure=dep,
                timed=False, stamp=f'{dep//3600:02}:{dep//60%60:02}')
    stops = set()
    # Untimed AI services must inherit the normal line, never the player's calls.
    data['_regular_calls']={st['id']:[st.get('stop_enabled',True),float(st.get('dwell',20))] for _,st in pts}

    if kind=='extra' and choice.get('template') is not None:
        # Reuse exactly the regular service's section, edits and stopping logic.
        draft = dict(data,stations=[dict(x) for x in data['stations']],start_station=dict(data['start_station']))
        _,a,b,_,_ = published(draft,dict(key=choice['template'],direction=side,day=day))
        order = {idx:i for i,(idx,_) in enumerate(pts)}
        start,end = order[a],order[b]
        stops = {i for i,(idx,_) in enumerate(pts) if start<i<end and
                 (draft['stations'][idx] if idx!=-1 else draft['start_station'])['stop_enabled']}
        info.update(template=choice['template'],reference=draft['_active_trip']['name'])
    if type(start) is not int or type(end) is not int or not 0<=start<end<len(pts):
        raise ValueError('請依行駛方向選擇不同的起訖站')
    if kind=='extra' and 'template' not in info:
        requested = choice.get('stops',[])
        if not isinstance(requested,list) or any(type(i) is not int or not start<i<end for i in requested):
            raise ValueError('停靠站必須位於行駛區間內')
        stops=set(requested)
        info['stops']=sorted(stops)
    if kind=='night':
        p=profile(data)
        stops={i for i in range(start+1,end) if pts[i][1]['name'] in p['dwell']}
        if not stops and end-start>=3:stops.add((start+end)//2)
        for i in stops:
            st=pts[i][1]
            st['dwell']=p['dwell'].get(st['name'],60)
        info['regular_limit']=float(data.get('global_limit') or 400)
        cap=min(info['regular_limit'],p['speed'],train['vmax'])
        data['global_limit']=info['night_speed']=cap
    if kind in ('test','transfer'):
        # Exclusive possession. Keep signals, points and train protection active.
        data['traffic']=dict(data.get('traffic',{}),enabled=False)
        env=data.get('environment',{})
        data['environment']=dict(env,enabled=True,passengers=dict(env.get('passengers',{}),enabled=False))
        data.update(operational_events=dict(data.get('operational_events',{}),random_enabled=False),event_definitions=[])
        if kind=='transfer':
            info['deadline']=first_train(table)
            if dep>=info['deadline']:
                raise ValueError('調度列車需在午夜後、首班車前發車')
        else:
            data['global_limit']=None
            data['segments']=[dict(seg,limit=None) for seg in data['segments']]
            data['objects']=[o for o in data['objects'] if not (o['kind']=='sign' and
                             o['type'] in ('speed_limit','speed_warning','speed_release'))]
    info.update(start=start,end=end,origin=pts[start][1]['name'],destination=pts[end][1]['name'])
    for i in range(start,end+1):
        st=pts[i][1]
        st.update(stop_enabled=i in (start,end) or i in stops,arrival=None)
        if i==end or not st['stop_enabled']:st['dwell']=0
        if not st['stop_enabled']:
            allow_through_platform(st.get('station_scene'),side)
    data.update(start_time=dep,_active_trip=info)
    return side,pts[start][0],pts[end][0],{},dep


def allow_through_platform(scene,side):
    # An all-stop metro can have only continuous platform tracks. Permit a
    # non-stop move on one of those tracks for this run, never on a buffer.
    if not scene or 'stopping_tracks' not in scene:return
    rails={'T0':scene.get('main_track',{})}
    rails.update({t['id']:t for t in scene.get('tracks',[])})
    links=scene.get('mainline_connections',{}).get('track_links',{})
    through=[tid for tid in scene['stopping_tracks'][side] if tid in rails and
             all(links.get(tid,{}).get(edge)!='none' for edge in ('start','end'))]
    if through and all(rails[tid].get('usage')=='platform' for tid in through):
        for tid in through:rails[tid]['usage']='both'


def configure(route):
    info=route.data['_active_trip']
    minimum=sum(st['prediction_leg_seconds'] for st in route.stations)
    info['reference_seconds']=round(minimum,1)
    if info['special']=='transfer':
        latest=ceil(info['deadline']-minimum)-1
        if info['departure']>latest:
            if latest<0:raise ValueError('本區間無法在首班前完成，請縮短區間或更換車型')
            raise ValueError(f'預估趕不上首班車，請在 {latest//3600:02}:{latest//60%60:02}:{latest%60:02} 以前發車並預留餘裕')
    return dict(id='special-'+info['special'],name=info['name'],special=info['special'])


def outcome(game,report):
    info=game.route.data['_active_trip']
    kind=info['special']
    result=dict(game.mission,status='running',rules=game.mission)
    if not game.done:return result
    m=report['metrics']
    complete=not game.failure and not m['missed'] and not m['collisions'] and bool(game.results)
    checks=[dict(name='全程完成且無漏停',passed=complete)]
    if complete and kind in ('transfer','test'):
        t=game.results[-1]['arrival']
        result['elapsed_seconds']=t
        if kind=='transfer':
            spare=round(info['deadline']-info['departure']-t,2)
            checks.append(dict(name='首班發車前抵達',passed=spare>0,actual=f'餘裕 {spare:g} 秒'))
        else:
            checks.append(dict(name='計時完賽，時間越短越好',passed=True,actual=f'{t:.2f} 秒'))
    result.update(checks=checks,status='passed' if all(c['passed'] for c in checks) else 'failed',grade=report['grade'])
    return result
