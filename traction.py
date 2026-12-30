"""Simulation of power notches, traction slip and motor temperature."""
import bisect
import math

from environment import traction_demand


AMBIENT_C = 25.
WARNING_C = 80.
DERATE_C = 95.
MAX_TEMP_C = 140.
MAX_BRAKE_TEMP_C = 400.


def thermal_step(temp, dt, heat, cooling, maximum):
    equilibrium = AMBIENT_C + heat / cooling
    return min(maximum, equilibrium + (temp - equilibrium) * math.exp(-cooling * dt))


def validate_power_notches(train):
    maximum = train['theoretical_max_kmh']
    if type(maximum) not in (int, float) or not math.isfinite(maximum) or maximum < train['operating_max_kmh']:
        raise ValueError('理論最高速度必須為有限數，且不得低於營運最高速度')
    limits = train.get('power_notch_limits_kmh')
    if (not isinstance(limits, list) or not 1 <= len(limits) <= 8
            or any(type(limit) not in (int, float) or not math.isfinite(limit) or limit <= 0 for limit in limits)
            or any(a >= b for a, b in zip(limits, limits[1:]))
            or limits[-1] != maximum):
        raise ValueError('車型 P 檔上限須為 1～8 個遞增的正有限數，末檔須等於理論最高速度')


def power_fraction(notch, count):
    return .72 + .28 * (notch - 1) / (count - 1) if count > 1 else 1.


def matching_power_fraction(train, speed):
    """Assume timely shifts and a healthy motor when planning the timetable."""
    limits = train['power_notch_limits_kmh']
    notch = min(len(limits), bisect.bisect_right(limits, speed * 3.6) + 1)
    return power_fraction(notch, len(limits))


class TractionDrive:
    def __init__(self, train):
        self.limits = tuple(train['power_notch_limits_kmh'])
        self.temperature = AMBIENT_C
        self.brake_temperature = AMBIENT_C
        self.reference_speed = train['operating_max_kmh'] / 3.6
        self.electric_brake_fraction = 0.

    @property
    def efficiency(self):
        return max(.4, 1 - .6 * max(0., self.temperature - DERATE_C) / 35)

    def output(self, train, power, speed, natural_acceleration=0., dt=None):
        """Return usable acceleration, low-speed slip, and adhesion slip ratios."""
        if not power:
            return 0., 0., 0.
        headroom = self.limits[power - 1] / 3.6 - speed
        if headroom < -1e-8:
            return 0., 0., 0.
        # Limit only motor-driven acceleration. Braking and downhill coasting
        # have their own physics, even above a notch's speed.
        if dt is not None:
            demand_limit = max(0., headroom / dt - natural_acceleration)
        else:
            demand_limit = max(0., -natural_acceleration) if headroom <= 1e-8 else math.inf
        minimum = self.limits[power - 2] if power > 1 else 0.
        gear_slip = max(0., (minimum - speed * 3.6) / max(8., minimum))
        demand = traction_demand(train, speed, power_fraction(power, len(self.limits)))
        demand = min(demand_limit, demand * (1 - .32 * gear_slip) * self.efficiency)
        if not demand:
            return 0., 0., 0.
        dynamics = train.get('_dynamics')
        delivered = min(demand, dynamics['traction_cap']) if dynamics else demand
        wheel_slip = 1 - delivered / demand
        return delivered, gear_slip, wheel_slip

    def step(self, dt, speed, acceleration, gear_slip=0., wheel_slip=0., *, brake=0., emergency=False):
        load = min(1.5, acceleration)
        airflow = min(1.4, speed / self.reference_speed)
        # Resistive losses grow with current. Low-speed operation in a high
        # notch and adhesion-control cycling add heat only while driving.
        motor_heat = .17 * load ** 2 + .32 * load * airflow + .10 * airflow ** 2
        motor_heat += (2.8 * gear_slip + 4.0 * wheel_slip) if load else 0.
        brake_work = brake * airflow
        # Electrical braking fades at low speed; friction supplies the
        # remainder and all emergency braking in this model.
        electric = min(.44, brake_work * .72 * min(1., speed / 6.) * self.efficiency)
        self.electric_brake_fraction = electric / brake_work if brake_work else 0.
        if emergency:
            electric = self.electric_brake_fraction = 0.
        motor_heat += .85 * electric
        friction_heat = 15. * (brake_work - electric)
        cooling = .011 + .009 * airflow
        self.temperature = thermal_step(self.temperature, dt, motor_heat, cooling, MAX_TEMP_C)
        self.brake_temperature = thermal_step(self.brake_temperature, dt, friction_heat,
                                              .004 + .007 * airflow, MAX_BRAKE_TEMP_C)

    def state(self, power, speed, gear_slip, wheel_slip):
        maximum = self.limits[power - 1] if power else None
        at_limit = maximum is not None and speed * 3.6 >= maximum - .05
        return dict(temperature_c=round(self.temperature, 1), efficiency=round(self.efficiency, 3),
                    brake_temperature_c=round(self.brake_temperature, 1),
                    electric_brake_fraction=round(self.electric_brake_fraction, 3),
                    warning_c=WARNING_C, derate_c=DERATE_C, min_c=AMBIENT_C, max_c=MAX_TEMP_C,
                    overheating=self.temperature >= DERATE_C,
                    gear_slip=gear_slip > .05, wheel_slip=wheel_slip > 1e-9,
                    power_at_limit=at_limit, shift_up=at_limit and power < len(self.limits),
                    power_notch_max_kmh=maximum)
