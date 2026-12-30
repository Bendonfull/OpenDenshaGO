"""Game-only connection-length estimate for the renderer's quintic transition."""
import math


def recommend(train, lateral_m=0, vertical_m=0, speed_kmh=None):
    vmax = float(train.get('operating_max_kmh', train.get('vmax', 80)))
    speed = min(vmax, max(5., float(speed_kmh if speed_kmh is not None else vmax)))
    v = speed/3.6
    curve = train.get('curve', {})
    comfort = max(.2, float(curve.get('comfort_lateral_mps2', .65)))
    dx, dz = abs(float(lateral_m)), abs(float(vertical_m))
    # max |q''| = 10/sqrt(3), max |q'''| = 60 for q=10t³-15t⁴+6t⁵.
    acceleration = v*math.sqrt((10/math.sqrt(3))*dx/comfort)
    jerk = v*(60*dx/.35)**(1/3)
    grade = 1.875*dz/(.025 if vmax > 200 else .035)
    vertical = v*math.sqrt((10/math.sqrt(3))*dz/.35)
    length = max(30., float(train.get('length', 140))+20, acceleration, jerk, grade, vertical)
    return dict(length_m=int(math.ceil(length/10)*10), speed_kmh=speed,
                train_length_m=float(train.get('length', 140)), lateral_m=dx, vertical_m=dz)
