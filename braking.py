"""Read-only driving advice using the same SI physics as the train engine.

All positions are service-oriented front-of-train chainage.  No command, score,
speed limit or timetable is changed by this module.
"""
from __future__ import annotations

import bisect
import math
from environment import brake_acceleration,at_position


def resistance(speed=0.):
    return .012 + .000012 * speed * speed


def effective_deceleration(brake, grade, speed=0.):
    """Positive grade is uphill in the direction of travel, SI units."""
    return brake + resistance(speed) + 9.81 * grade


class BrakeAdvisor:
    REACTION_SECONDS = 1.5
    DESIGN_NOTCH = 6

    def __init__(self, route, train):
        self.route, self.train = route, train
        self.events = route.speed_events(train)
        self.event_positions = [e['s'] for e in self.events]
        # Include exact geometry and terrain corners, even for very short grades.
        source = getattr(route, 'source', route)
        corners = set(source.ground_s)
        for seg in source.segments:
            corners.update((seg['s'], seg['end']))
            corners.update(seg['s'] + t * seg['length'] for t, _ in seg.get('height_points', []))
        if route.direction == 'backward':
            corners = {route.length - x for x in corners}
        if route.station_grades:corners.update(route.station_grades.corners)
        if '_dynamics_plan' in train:corners.update(train['_dynamics_plan']['positions'])
        self.corners = sorted(x for x in corners if 0 <= x <= route.length)
        vmax = train['vmax'] / 3.6
        self.horizon = max(5000., min(30000., vmax * vmax / .3 + vmax * 2))
        self.cache_key = None

    def _plan(self, s, stop):
        bucket = math.floor(s / 250)
        key = bucket, stop
        if key == self.cache_key:
            return self.plan
        # The advisor is replaced on a track, stopping-pattern or speed
        # restriction change. Within a bucket, only brake force needs updating.
        if getattr(self, '_geometry_key', None) != key:
            self._geometry = self._sample_geometry(bucket, s, stop)
            self._geometry_key = key
        xs, lengths, grades, distances, caps, constraints, exposures = self._geometry
        design, full = [0.], [0.]
        if exposures is not None:
            views = self.train['_dynamics_plan']['trains']
            raw = views[0]['_dynamics']['brake_raw']
        for i, ds in enumerate(distances):
            if exposures is None:
                brake = at_position(self.train,(xs[i]+xs[i+1])/2)['brake']
            else:
                brake = min(raw, views.cap + views.slope*exposures[i])
            design.append(design[-1] + effective_deceleration(brake * .75, grades[i]) * ds)
            full.append(full[-1] + effective_deceleration(brake, grades[i]) * ds)
        envelope = [v * v for v in caps]
        for i in range(len(xs) - 2, -1, -1):
            envelope[i] = min(envelope[i], max(0., envelope[i + 1] + 2 * (design[i + 1] - design[i])))
        self.plan = dict(xs=xs, lengths=lengths, grades=grades, design=design, full=full,
                         envelope=envelope, caps=caps, constraints=constraints)
        self.cache_key = key
        return self.plan

    def _sample_geometry(self, bucket, s, stop):
        # Keep a rear window so a recently missed brake point remains measurable.
        start = max(0., bucket * 250 - 1000)
        end = min(self.route.length, bucket * 250 + self.horizon + 250)
        if stop is not None and s < stop:
            end = min(end, stop)
        xs = {start, end}
        xs.update(start + i * 5 for i in range(1, math.ceil((end - start) / 5)))
        lo, hi = bisect.bisect_right(self.corners, start), bisect.bisect_left(self.corners, end)
        xs.update(self.corners[lo:hi])
        lo, hi = bisect.bisect_right(self.event_positions, start), bisect.bisect_right(self.event_positions, end)
        events = self.events[lo:hi]
        xs.update(e['s'] for e in events)
        xs = sorted(xs)
        lengths, grades, distances = [0.], [], []
        live = self.train.get('_dynamics_plan', {}).get('live')
        exposures = [] if live else None
        if live:
            views = self.train['_dynamics_plan']['trains']
        for a,b in zip(xs,xs[1:]):
            dx = b-a
            dz = self.route.height_change(a,b)
            ds = math.hypot(dx,dz)
            grades.append(dz/dx)
            distances.append(ds)
            lengths.append(lengths[-1]+ds)
            if live:
                j = bisect.bisect_right(views.positions, (a+b)/2)-1
                exposures.append(views.samples[views.positions[j]])
        caps = [self.route.train_speed_limit(x, self.train) / 3.6 for x in xs]
        stop_in_view = stop is not None and abs(end - stop) < 1e-7
        if stop_in_view:
            caps[-1] = 0.
        constraints = [dict(s=e['s'], speed=e['limit'] / 3.6, kind='speed', name=f"{e['limit']:g} km/h 降速點")
                       for e in events if not e['release']]
        if stop_in_view:
            constraints.append(dict(s=stop, speed=0., kind='station', name='停車線'))
        return xs, lengths, grades, distances, caps, constraints, exposures

    @staticmethod
    def _at(plan, values, x):
        xs = plan['xs']
        i = max(0, min(len(xs) - 2, bisect.bisect_right(xs, x) - 1))
        t = max(0., min(1., (x - xs[i]) / (xs[i + 1] - xs[i])))
        return values[i] + (values[i + 1] - values[i]) * t

    def _brake_point(self, plan, target, speed, energy):
        """Latest crossing when walking backwards from the target, no flat assumption."""
        if speed <= target['speed']:
            return target['s']
        values = plan[energy]
        goal = self._at(plan, values, target['s']) - (speed * speed - target['speed'] ** 2) / 2
        end = bisect.bisect_left(plan['xs'], target['s'])
        for i in range(end - 1, -1, -1):
            if values[i] <= goal <= values[i + 1] and values[i + 1] > values[i]:
                t = (goal - values[i]) / (values[i + 1] - values[i])
                return plan['xs'][i] + (plan['xs'][i + 1] - plan['xs'][i]) * t
        return None

    def _predict_stop(self, s, speed, brake, fraction=None):
        """Space integration of the selected constant B notch; returns front position."""
        if speed <= .001:
            return s
        v2, x = speed * speed, s
        # Predictions may extend beyond the target, so do not use the target-clipped plan.
        end = min(self.route.length, s + self.horizon)
        while x < end - 1e-8:
            nxt = min(end, (math.floor((x + 1e-8) / 5) + 1) * 5)
            corner = bisect.bisect_right(self.corners, x + 1e-8)
            if corner < len(self.corners):
                nxt = min(nxt, self.corners[corner])
            dx = nxt - x
            grade = self.route.grade_between(x, nxt)
            ds = dx * math.sqrt(1 + grade * grade)
            current=brake_acceleration(at_position(self.train,(x+nxt)/2),fraction) if fraction is not None else brake
            decel = effective_deceleration(current, grade, math.sqrt(v2))
            reduction = 2 * decel * ds
            if reduction >= v2 and decel > 0:
                return x + dx * v2 / reduction
            v2 -= reduction
            x = nxt
        return None

    def advice(self, game):
        # Classic mode is also gated in Game.state: no hidden advisory payload.
        if game.mode != 'simple' or game.done:
            return None
        if game.reverse or game.doors or game.emergency:
            return dict(active=False, status='hold', message='緊急制動中；停妥後按 X 解除' if game.emergency else
                        '倒車微調中，請依停車線距離操作' if game.reverse else '車門開啟，請等候發車', curve=[])
        s, speed, limit = game.s, game.v, game.limit()
        upcoming = next((st for st in self.route.stations[game.index:] if st['stop_enabled']), None)
        stop = upcoming['center'] + self.train['length'] / 2 if upcoming else None
        obstruction=game.incidents.obstruction() if hasattr(game,'incidents') else None
        obstruction_target=bool(obstruction and (stop is None or obstruction['s']<stop))
        if obstruction_target:stop=obstruction['s']
        if stop is not None and stop <= s + .001:
            return dict(active=False, status='hold', message='已達或超過停車線，請停妥後確認位置／開門', curve=[])
        plan = self._plan(s, stop)
        constraints = [dict(c) for c in plan['constraints'] if c['s'] > s]
        for c in constraints:
            if c['kind'] == 'station':
                c['name'] = '軌道異物前停車點' if obstruction_target else upcoming['name'] + ' 停車線'
            d = c['s'] - s
            c['reserve'] = speed * self.REACTION_SECONDS + min(5., d * .1)
            future = min(c['s'], s + c['reserve'])
            energy = self._at(plan, plan['design'], c['s']) - self._at(plan, plan['design'], future)
            c['allowed'] = math.sqrt(max(0., c['speed'] ** 2 + 2 * energy))
            point = self._brake_point(plan, c, speed, 'design')
            c['brake_in'] = point - s - c['reserve'] if point is not None else None
        target = min(constraints, key=lambda c: c['allowed']) if constraints else None
        needs_reduction = bool(target and speed > target['speed'] + .15 or speed * 3.6 > limit + .5)
        if target and not needs_reduction:
            target['brake_in'] = None
        allowed = min(limit, target['allowed'] * 3.6 if target else limit)
        needs_brake = speed * 3.6 > allowed + .5
        near = target and speed > target['speed'] + .15 and target['brake_in'] is not None and target['brake_in'] <= max(60., speed * 5)
        recommended, status = 0, 'clear'
        if needs_brake or target and (target['brake_in'] is None or target['brake_in'] <= 0) and speed > target['speed'] + .15:
            status = 'brake'
            d = max(.01, target['s'] - s - target['reserve']) if target else .01
            end = min(plan['xs'][-1], s + d)
            ds = max(.01, self._at(plan, plan['lengths'], end) - self._at(plan, plan['lengths'], s))
            grade = self.route.grade_between(s, end)
            target_speed = target['speed'] if target else limit / 3.6
            required = (speed * speed - target_speed * target_speed) / (2 * ds) - resistance(speed) - 9.81 * grade
            recommended = max(1, min(8, math.ceil(required / self.train['brake'] * 8)))
            # Current overspeed must be addressed even when the controlling future target is far away.
            if speed * 3.6 > limit + .5:
                recommended = max(6, recommended)
        elif near and speed > .2:
            status = 'prepare'
        full_point = self._brake_point(plan, target, speed, 'full') if target else None
        full_margin = full_point - s - target['reserve'] if full_point is not None and needs_reduction else None
        unsafe = bool(target and speed > target['speed'] + .15 and (full_margin is None or full_margin < 0))
        if unsafe:
            status, recommended = 'urgent', 8
        messages = dict(clear='依限速加速；接近限速時惰行', prepare='接近建議制動點，先收牽引／惰行',
                        brake=f'建議使用 B{recommended}，持續觀察速度與停車線', urgent='常用全煞餘量不足，請立即減速')
        if speed * 3.6 >= limit - 2:
            messages['clear'] = '已接近限速，建議 N 檔惰行'
        if speed < .15 and target and target['s'] - s < 10:
            messages['clear'] = '已停妥；確認停車位置後按 Enter 開門'
        prediction_notch = -game.notch if game.notch < 0 else self.DESIGN_NOTCH
        predicted = self._predict_stop(s, speed, brake_acceleration(self.train, prediction_notch / 8),prediction_notch/8)
        # Curve uses the same backward envelope, limited to the existing 5 km ruler.
        curve_end = min(plan['xs'][-1], s + 5000)
        curve_x = {s + (curve_end - s) * i / 40 for i in range(41)}
        curve_x.update(c['s'] for c in constraints if c['s'] <= curve_end)
        curve = [dict(distance=x - s, speed=math.sqrt(max(0., self._at(plan, plan['envelope'], x))) * 3.6)
                 for x in sorted(curve_x)]
        return dict(active=True, status=status, message=messages[status], allowed_speed_kmh=allowed,
                    recommended_notch=recommended, design_notch=self.DESIGN_NOTCH,
                    reaction_seconds=self.REACTION_SECONDS, reserve_m=target['reserve'] if target else 0.,
                    target=dict(name=target['name'], kind=target['kind'], distance=target['s'] - s,
                                speed_kmh=target['speed'] * 3.6) if target else None,
                    brake_in_m=target['brake_in'] if target else None,
                    needs_reduction=needs_reduction,
                    full_brake_margin_m=full_margin, insufficient=unsafe,
                    prediction_notch=prediction_notch, prediction_current=game.notch < 0,
                    predicted_stop_distance_m=predicted - s if predicted is not None else None,
                    stop_station='軌道異物' if obstruction_target else upcoming['name'] if upcoming else None,
                    stop_error_m=predicted - stop if predicted is not None and stop is not None else None,
                    curve=curve, curve_distance_m=curve_end - s)
