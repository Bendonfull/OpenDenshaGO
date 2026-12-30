"""Game following envelope. SI units, measured from the front to the preceding tail."""
from math import sqrt
from statistics import median
from environment import brake_acceleration

MIN_GAP = 12.


def spacing(services, block, include_player=True):
    offsets = sorted([a.offset for a in services]+([0.] if include_player else []))
    gaps = [b-a for a,b in zip(offsets,offsets[1:])]
    interval = median(gaps) if gaps else 90.
    # A single simultaneous start is a queue, not a high frequency service.
    load = max(0.,min(1.,(60.-interval)/45.)) if len(gaps)>=2 else 0.
    # More virtual subdivisions only. Physical signal locations never move.
    return load, max(50.,block/(1+round(3*load)))


def envelope(train, speed, grade, density=0.):
    # Use the current adhesion-limited train, including its actual consist.
    # Headway changes the optional coasting allowance, not braking capacity.
    decel=max(.10,brake_acceleration(train,.70)+min(0.,9.81*grade))
    lag=1.+min(1.2,train['length']/400.)
    coast=(1.-density)*2.5
    margin=MIN_GAP+(1.-density)*min(30.,train['length']*.10)
    run=speed*(lag+coast)+speed*speed/(2*decel)
    return decel,lag+coast,margin,run+margin


def follow_speed(distance, curve):
    brake, reaction, margin, _ = curve
    return max(0.,sqrt((brake*reaction)**2+2*brake*max(0.,distance-margin))-brake*reaction)
