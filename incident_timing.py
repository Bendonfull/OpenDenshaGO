"""Dispatch allowances in service seconds. Forecast ETA never sets the score."""
import math


def adjust(st, seconds):
    if not seconds:return
    base=st['scheduled_arrival']
    shift=st.get('operational_arrival',base)-base+seconds
    st['operational_delay_seconds']=shift
    st['operational_arrival']=base+shift
    st['predicted_arrival']=max(base+shift,st['predicted_arrival']+seconds)


def shift(g,index,seconds):
    for st in g.route.stations[index:]:adjust(st,seconds)
    g.incidents._remember_stations()


def freeze_leg(g,index):
    # Preserve running times before altering the preceding dwell or stop flag.
    stations=g.route.stations
    for j in range(index,min(len(stations),index+2)):
        st=stations[j]
        prev=stations[j-1] if j else None
        departure=0 if not prev else prev['arrival']+(prev['dwell'] if prev['stop_enabled'] else 0)
        st.setdefault('prediction_leg_seconds',max(1,st['arrival']-departure))
    st=stations[index]
    st.setdefault('original_dwell',st['dwell'] if st['stop_enabled'] else 0)


def stop_change(g,index,sign,dwell):
    """Braking and restarting relative to the same train passing at line speed.
    Limit the estimate to what fits between its adjacent timing points."""
    stations=g.route.stations
    st=stations[index]
    prev=stations[index-1] if index else g.route.origin
    start=prev['center'] if prev else 0
    x=st['center']
    train=g.train
    v=g.route.permanent_train_speed_limit(x+train['length']/2,train)/3.6
    brake=max(.25,train['brake']*.75)
    accel=max(.2,train['accel']*.8)
    v=min(v,math.sqrt(2*brake*max(0,x-max(start,g.s-train['length']/2))),
          math.sqrt(2*accel*max(0,stations[index+1]['center']-x)))
    slowing=round(v/(2*brake))
    restart=round(v/(2*accel))
    if sign<0:
        # A late skip notification cannot advance a time into a previous leg.
        last=(prev.get('operational_arrival',prev.get('arrival')) or 0) if prev else 0
        if index and prev['stop_enabled']:last+=prev['dwell']
        slowing=min(slowing,max(0,st.get('operational_arrival',st['arrival'])-last-1))
        nxt=stations[index+1]
        restart=min(restart,max(0,nxt.get('operational_arrival',nxt['arrival'])-
                                st.get('operational_arrival',st['arrival'])-dwell-1))
    adjust(st,sign*slowing)
    st['planned_dwell']=st['dwell'] if sign>0 else 0
    for j,cost in ((index,slowing),(index+1,restart)):
        leg=stations[j]
        if 'prediction_leg_seconds' in leg:
            leg['prediction_leg_seconds']=max(1,leg['prediction_leg_seconds']+sign*cost)
    shift(g,index+1,sign*(slowing+dwell+restart))


def preview_speed(g,e,exclude=()):
    """Immediate differential for long lines and for stations reached before
    the async plan completes. Only the marginal restriction counts."""
    length=g.train['length']
    start=max(g.s,e['start_s'])
    end=e['end_s']+length
    others=[r for r in g.incidents.speed_limits() if r is not e and r not in exclude]
    cuts={start,end}
    for item in others:
        cuts.update(x for x in (item['start_s'],item['end_s']+length) if start<x<end)
    cuts.update(row['s'] for row in g.route.permanent_speed_events(g.train) if start<row['s']<end)
    cuts=iter(sorted(cuts))
    x=next(cuts)
    right=next(cuts,end)
    loss=0.
    booked={}
    free=max(g.t,g.release if g.doors else 0)
    prev=g.s
    for i,st in enumerate(g.route.stations[g.index:],g.index):
        stop=st['center']+length/2
        while x<min(stop,end):
            y=min(stop,right)
            limit=g.route.permanent_train_speed_limit((x+y)/2,g.train)
            for r in others:
                if r['start_s']<=x<r['end_s']+length:limit=min(limit,r['speed_kmh'])
            loss+=(y-x)*3.6*max(0,1/e['speed_kmh']-1/max(1,limit))
            x=y
            if x>=right:right=next(cuts,end)
        # Allow slack, without shifting the timetable to the player's clock.
        free+=max(0,stop-prev)*3.6/g.train['vmax']
        slack=max(0,st.get('operational_arrival',st['arrival'])-free)
        allowance=max(0,math.ceil(loss-slack))
        booked[str(i)]=allowance
        adjust(st,allowance)
        if st['stop_enabled']:free+=st['dwell']
        prev=stop
    e['speed_preview']=booked
    g.incidents._remember_stations()


def withdraw(g,e):
    for key,seconds in e.pop('speed_preview',{}).items():
        if int(key)>=g.index:adjust(g.route.stations[int(key)],-seconds)
    g.incidents._remember_stations()
