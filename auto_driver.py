"""Cab automation. Only the normal handle, confirmation and door controls are used."""
from bisect import bisect_right
from math import sqrt
from environment import brake_acceleration
from braking import effective_deceleration


def toggle(g, enabled, agreed=False):
    if type(enabled) is not bool or g.done:
        raise ValueError('本班次已結束或自動駕駛設定無效')
    if enabled and not g.auto_used and agreed is not True:
        raise ValueError('首次開啟需同意本班不計分')
    if enabled and (g.emergency or g.reverse and g.v>.001):
        raise ValueError('請先停妥並解除手動緊急制動或倒車')
    g.autopilot=enabled
    if enabled:
        g.auto_used=True
        g.reverse=False
        g.paused=False
        g._auto_next=0
        g.auto_status='準備行駛'
        g.message='自動駕駛已開啟，本班不計分'
    else:
        g.auto_status=''
        if g.notch>0:handle(g,0)
        g.message='已交還手動駕駛，請確認目前制動檔位'
    g.emit('autopilot.enabled' if enabled else 'autopilot.disabled')


def handle(g,n):
    if n!=g.notch:
        old=g.notch
        g.notch=n
        g.emit('train.notch_changed',previous=old,notch=n)


def target_speed(g,station,d):
    safety=g.safety
    limit=g.limit()/3.6
    if safety.enabled:
        limit=min(limit,safety.permitted/3.6)
        targets=safety.targets
        # ATS-P beacons are local. Look ahead on the route as well.
        if safety.system=='ATS-P':
            targets=safety.authority.constraints(safety.signals)
    else:
        targets=safety.authority.constraints(g._signal_controller.evaluate(g,all_objects=True))
        limit=min(limit,safety.authority.code_limit()/3.6)
    goal=max(0.,limit-min(.52,limit*.12))
    reason='依限速巡航'
    brake=brake_acceleration(g.train)
    for target in targets:
        distance=target['s']-g.s
        if distance<0:continue
        if distance>max(5000.,(g.train['vmax']/3.6)**2/max(.2,brake)):break
        if station and distance>d+max(60.,g.v*2):break
        end=target['speed']/3.6
        gap=0. if end else max(0.,safety.config.get('stop_margin_m',5.))+1.0
        left=max(0.,distance-gap)
        if end>=goal:continue
        # Retain the real movement authority. Never assume that a leading
        # train will continue moving, even if its timetable says so.
        grade=g.route.grade_between(g.s,target['s']) if distance>0 else 0.
        decel=max(.12,.61*brake+min(0.,9.81*grade))
        cap=sqrt(end*end+2*decel*left)
        if safety.enabled and distance>15:
            cap=min(cap,safety.patterns.allowed(g.s,target)/3.6)
        reserve=min(cap*.16,.35+max(0.,cap-end)*.035)
        cap=max(0.,cap-reserve)
        if cap<goal:
            goal=cap
            reason='等待放行' if cap<.05 else '前車與進路防護' if target['kind']=='traffic' else '號誌與限速預控'
    if station:
        grade=g.route.grade_between(g.s,g.s+d) if d>0 else 0.
        decel=max(.14,min(.78,.64*brake)+min(0.,9.81*grade))
        cap=sqrt(2*decel*max(0.,d))
        if cap<goal:
            goal=cap
            reason='進站制動'
    return goal,reason


def drive(g):
    if g.t+1e-8<getattr(g,'_auto_next',0.):return
    g._auto_next=g.t+.1
    safety=g.safety
    if safety.ack_target and not safety.emergency:safety.confirm()
    if g.emergency or safety.emergency:
        handle(g,-8)
        g.auto_status='緊急制動'
        if g.v==0 and not g.emergency and safety.last_reason!='passed_stop':safety.confirm()
        return
    if g.doors:
        handle(g,-2)
        g.auto_status='停站上下客'
        if g.t>=g.release:
            g.station_action()
            g.auto_status='等候出站' if g.doors else '準備起步'
        return
    if g.dispatch_wait()>0:
        handle(g,-2)
        g.auto_status='始發待發'
        return
    station=next((st for st in g.route.stations[g.index:] if st['stop_enabled']),None)
    d=station['center']+g.train['length']/2-g.s if station else 0.
    if not station or d< -g.route.door_margins[g.mode]-.01:
        handle(g,-8)
        g.auto_status='越過停車線，請手動接管'
        return
    if d<15:g._auto_next=g.t+.02
    if g.v==0 and abs(d)<=min(.55,g.route.door_margins[g.mode]+.01):
        handle(g,-2)
        if not g.nonstop and g.target()['stop_enabled']:
            g.station_action()
        g.auto_status='停站上下客' if g.doors else '終點停妥' if g.nonstop else '確認停車位置'
        return
    goal,reason=target_speed(g,station,d)
    g.auto_status=reason
    if d<=0 or goal<=.015 or g.world.guard>=8:
        handle(g,-8 if g.v>.01 else -2)
        return
    grade=g.route.grade_between(g.s-.5,g.s+.5)
    coast=effective_deceleration(0.,grade,g.v)
    delta=g.v-goal
    # Feed forward the deceleration to the stopping mark, then trim the
    # error using actual adhesion-limited B1..B8 forces on this gradient.
    terminal=reason=='進站制動'
    if terminal:
        required=g.v*g.v/(2*max(.01,d))
        wanted=required+delta*(1.5 if d<15 else .65)
        if d<.09 and g.v>0:wanted=10.
    else:
        wanted=delta*1.45
        if reason!='依限速巡航' and delta>-.7:wanted+=.49*brake_acceleration(g.train)
    if g.v>0 and wanted>coast+.045:
        n=min(range(1,9),key=lambda n:abs(brake_acceleration(g.train,n/8)+coast-wanted))
        handle(g,-n)
    elif (g.v==0 or (delta<(-.12 if terminal or g.notch>0 else -.46) and wanted<coast+.02)):
        gear=min(len(g.traction.limits),1+bisect_right(g.traction.limits,g.v*3.6+.05))
        handle(g,gear)
    else:
        handle(g,0)
