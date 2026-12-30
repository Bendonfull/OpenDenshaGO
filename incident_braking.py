"""Conservative event placement using the game's current spatial dynamics.

This is notice planning, never a brake command. Full power is assumed during human
reaction plus delivery allowance; the remaining distance uses a slower design
brake than B7 and the protection curve, without crediting uphill or resistance.
"""
import math
from environment import at_position,traction_acceleration,brake_acceleration
from braking import effective_deceleration

MIN_REACTION_SECONDS=3.
DELIVERY_SECONDS=.5
DESIGN_RATIO=.65


def reaction_seconds(requested):
    return max(MIN_REACTION_SECONDS,requested)+DELIVERY_SECONDS


def response_state(route,train,start,speed,reaction,end):
    position,v,t=start,speed,0.
    while t<reaction-1e-9:
        dt=min(.1,reaction-t)
        grade=route.grade_between(max(0,position-.5),min(route.length,position+.5))
        local=at_position(train,position)
        a=traction_acceleration(local,v)-effective_deceleration(0,grade,v)
        new=max(0,v+a*dt)
        moving=min(dt,v/-a) if a<0 and new==0 and v>0 else dt
        position+=(v+new)*.5*moving/math.sqrt(1+grade*grade);v=new;t+=dt
        if position>=end:return None
    return position,v


def notice_plan(route,train,start,speed,target_kmh,reaction,end):
    total=reaction_seconds(reaction)
    response=response_state(route,train,start,speed,total,end)
    if response is None:return None
    position,v=response;goal=target_kmh/3.6
    for _ in range(180000):
        if v<=goal+1e-8:break
        dt=.05
        grade=route.grade_between(max(0,position-.5),min(route.length,position+.5))
        local=at_position(train,position)
        decel=min(local['brake']*DESIGN_RATIO,brake_acceleration(local,7/8))+min(0,9.81*grade)
        new=max(goal,v-decel*dt)
        moving=min(dt,(v-goal)/decel) if decel>0 and new==goal else dt
        position+=(v+new)*.5*moving/math.sqrt(1+grade*grade);v=new
        if position>=end:return None
    else:return None
    margin=max(25.,speed*1.5)
    target=position+margin
    if target>=end:return None
    return dict(target_s=target,required_distance_m=target-start,
                reaction_seconds=max(MIN_REACTION_SECONDS,reaction),delivery_seconds=DELIVERY_SECONDS,
                response_end_s=response[0],response_speed_kmh=response[1]*3.6,
                target_speed_kmh=target_kmh,design_brake_ratio=DESIGN_RATIO,margin_m=margin)
