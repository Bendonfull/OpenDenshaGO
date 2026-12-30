"""Independent per-service driving metrics calculated from the simulation."""
from math import sqrt

WEIGHTS = dict(stops=.35, safety=.30, comfort=.20, energy=.15)
GRADES = {'S': 95, 'A': 85, 'B': 75, 'C': 60, 'D': 0}
MAX_SAMPLES = 200_000


def bounded(value):
    return max(0., min(100., value))


def grade(score):
    return next(name for name, threshold in GRADES.items() if score >= threshold)


class DrivingResults:
    def __init__(self):
        self.distance = self.moving = self.coasting = self.overspeed_seconds = 0.
        self.overspeed_distance = self.overspeed_severity = self.peak_excess = 0.
        self.traction_kwh = self.regen_kwh = self.reference_kwh = self.passenger_km = 0.
        self.jerk_sq = self.jerk_peak = self.harsh = 0.
        self.accel = None
        self.service_brakes = self.emergency_brakes = self.signal_violations = self.collisions = 0
        self.detail = False
        self.samples = []
        self.weather_history = []
        self.next_sample = 1
        self.truncated = False

    def event(self, game, event):
        kind = event['type']
        if kind == 'weather.changed':
            self.weather_history.append(dict(seconds=event['elapsed'], weather=event['weather']))
        if kind == 'safety.service_brake':
            self.service_brakes += 1
        elif kind == 'safety.emergency':
            self.emergency_brakes += 1
        elif kind == 'safety.signal_violation':
            self.signal_violations += 1
        elif kind == 'service.failed':
            self.collisions += 1
        if kind.startswith(('station.', 'safety.', 'incident.', 'service.')) or kind in (
                'train.departed', 'train.emergency_brake', 'weather.changed', 'passengers.exchanged',
                'doors.opened', 'doors.closed'):
            self.sample(game, kind, message=event.get('message', ''), station=event.get('station', ''))

    def sample(self, game, event='', **fields):
        if not self.detail:
            return
        if len(self.samples) >= MAX_SAMPLES:
            self.truncated = True
            return
        self.samples.append(dict(seconds=round(game.t, 3), position_m=round(game.s, 2),
                                 speed_kmh=round(game.v * 3.6, 2), limit_kmh=game.limit(),
                                 notch=game.notch, event=event, **fields))

    def periodic(self, game):
        if self.detail and game.t + 1e-8 >= self.next_sample:
            self.sample(game)
            self.next_sample = int(game.t + 1e-8) + 1

    def motion(self, game, dt, moving_dt, old, new, distance, traction, brake, power,
               brake_level, emergency, excess):
        if not distance:
            self.accel = 0.
            return
        self.moving += moving_dt
        self.distance += distance
        if not power and not brake_level:
            self.coasting += moving_dt
        if excess > 1.:
            self.overspeed_seconds += dt
            self.overspeed_distance += distance
            self.overspeed_severity += excess * dt
            self.peak_excess = max(self.peak_excess, excess)
        acceleration = (new - old) / max(moving_dt, 1e-9)
        if self.accel is not None:
            jerk = (acceleration - self.accel) / max(dt, 1e-9)
            self.jerk_sq += jerk * jerk * moving_dt
            self.jerk_peak = max(self.jerk_peak, abs(jerk))
        self.accel = acceleration
        if acceleration > 1.15 or acceleration < -1.3:
            self.harsh += moving_dt
        mass_kg = game.train.get('_dynamics', {}).get('mass_t', game.base_train.get('reference_mass_t', 0)) * 1000
        work_factor = mass_kg * distance / 3_600_000
        self.traction_kwh += traction * work_factor / .88
        if not emergency:
            self.regen_kwh += .30 * brake * work_factor
        speed = (old + new) / 2
        # Reference demand covers rolling/air resistance and positive kinetic work.
        self.reference_kwh += (.012 + .000012 * speed ** 2 + max(0., acceleration)) * work_factor / .88
        self.passenger_km += game.environment.passengers * distance / 1000

    def report(self, game):
        offset = getattr(game, 'service_result_offset', 0)
        rows = game.results[offset:]
        expected = max(1, len(game.route.stations))
        position = timing = position_count = 0
        for row in rows:
            if row.get('missed'):
                position_count += 1
                continue
            delta = row.get('time_delta')
            if delta is not None:
                tolerance = game.route.early if delta < 0 else game.route.late
                timing += bounded(100 - 2 * max(0., abs(delta) - tolerance))
            if not row.get('passed'):
                if row.get('error_cm') is not None:
                    position += bounded(100 - .2 * abs(row['error_cm']))
                position_count += 1
        missing = max(0, expected - len(rows))
        stop_score = .5 * (timing / expected + position / max(1, position_count + missing))
        special=getattr(game,'trip',{}).get('special')
        if special in ('transfer','test'):
            stop_score=position if not missing and not game.failure else 0.
        driver_emergencies = game.emergencies - getattr(game, 'prior_emergencies', 0)
        overspeed_penalty = self.overspeed_seconds * .2 + self.overspeed_severity * .08 + self.overspeed_distance / 250
        safety = 100 - overspeed_penalty - self.service_brakes * 4 - self.emergency_brakes * 12
        safety -= self.signal_violations * 25 + self.collisions * 50 + driver_emergencies * 5
        jerk_rms = sqrt(self.jerk_sq / max(self.moving, 1.))
        comfort = 100 - 8 * jerk_rms - 100 * self.harsh / max(self.moving, 1.)
        net = max(0., self.traction_kwh - self.regen_kwh)
        coast = self.coasting / max(self.moving, 1e-9)
        energy = 0.
        if self.reference_kwh > 0:
            energy = 85 * min(1., max(0., 1.25 - net / self.reference_kwh * .5)) + 15 * min(1., coast / .2)
        subscores = {key: round(bounded(value), 1) for key, value in zip(
            WEIGHTS, (stop_score, safety, comfort, energy))}
        total = round(sum(subscores[key] * weight for key, weight in WEIGHTS.items()), 1)
        if special=='test':
            # Elapsed time is the ranking criterion. Do not penalize early running.
            ratio=game.trip['reference_seconds']/max(game.t,.01)
            total=round(bounded(100*ratio - (100-bounded(safety))*.25),1) if not missing else 0.
        impact=game.world.impact()
        total=round(max(0,total-impact['penalty']),1)
        if game.failure:
            total = min(total, 59.9)
        distance_km = self.distance / 1000
        unscored=getattr(game,'auto_used',False)
        if unscored:subscores=dict.fromkeys(subscores)
        return dict(score=None if unscored else total,grade=None if unscored else grade(total),subscores=subscores, metrics=dict(traffic=impact,passes=game.world.passes,ai_passes=game.world.ai_passes,
            distance_km=round(distance_km, 3), on_time=sum(bool(r.get('ontime')) for r in rows), scheduled_stations=expected,
            missed=sum(bool(r.get('missed')) for r in rows) + missing,
            max_stop_error_cm=max((abs(r['error_cm']) for r in rows if r.get('error_cm') is not None), default=None),
            overspeed_seconds=round(self.overspeed_seconds, 2), overspeed_distance_m=round(self.overspeed_distance, 1),
            peak_excess_kmh=round(self.peak_excess, 2), safety_service=self.service_brakes,
            safety_emergency=self.emergency_brakes, signal_violations=self.signal_violations,
            driver_emergencies=driver_emergencies, collisions=self.collisions,
            jerk_rms_mps3=round(jerk_rms, 3), jerk_peak_mps3=round(self.jerk_peak, 3), harsh_seconds=round(self.harsh, 2),
            traction_kwh=round(self.traction_kwh, 3), regen_kwh=round(self.regen_kwh, 3), net_kwh=round(net, 3),
            coast_percent=round(coast * 100, 1), passenger_km=round(self.passenger_km, 2),
            kwh_per_km=round(net / distance_km, 4) if distance_km else None,
            kwh_per_passenger_km=round(net / self.passenger_km, 6) if self.passenger_km else None))
