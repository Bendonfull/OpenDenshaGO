"""Tolerated height seams must be diagnosable and never become false slopes."""
import copy
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Route, ReverseRoute, create_game, automatic_schedule, TRAINS
from route_objects import inspect_route
from braking import BrakeAdvisor
from safety_patterns import SafetyPatterns
from safety_profiles import resolved_settings

SEAM = 1371.0828000029683
GAP = .002537178363836823


def route(gap=GAP):
    return dict(name='毫米接點回歸', terrain=[[0, 0], [4000, 0]], global_limit=80,
        segments=[dict(id='left', length=SEAM, radius=0, mode='absolute', z_start=1.81, z_end=1.29),
                  dict(id='middle', length=201.6323809308965, radius=0, mode='absolute', z_start=1.29+gap, z_end=1.29+gap),
                  dict(id='right', length=4000-SEAM-201.6323809308965, radius=0, mode='absolute', z_start=1.29, z_end=-1.25)],
        start_station=dict(id='origin', name='起站', center=300),
        stations=[dict(id='terminal', name='終點', center=3500, arrival=300, dwell=20)],
        # Reverse scheduling must put a speed-grid point just 7 mm past the seam.
        objects=[dict(id='grid_signal', kind='signal', type='block', name='測試閉塞',
                      s=SEAM-.007, direction='both', side='left', height=3, control='fixed', aspect='green')],
        safety=dict(system='ATC'))


def joins(result):
    return [i for i in result['issues'] if i.get('code') == 'height_junction_gap']


class HeightJunction0302a(unittest.TestCase):
    def test_millimetre_gaps_have_locatable_diagnostics(self):
        result = inspect_route(route())
        self.assertTrue(result['ok'])
        a, b = joins(result)
        self.assertEqual(a['severity'], 'warning')
        self.assertEqual(a['segment_id'], 'middle')
        self.assertEqual(a['previous_segment_id'], 'left')
        self.assertEqual(a['segment_index'], 1)
        self.assertAlmostEqual(a['s'], SEAM)
        self.assertAlmostEqual(a['height_gap_mm'], GAP*1000)
        self.assertAlmostEqual(b['height_gap_mm'], -GAP*1000)
        self.assertIn('原里程', a['message'])
        self.assertIn('前段終點', a['message'])
        self.assertIn('後段起點', a['message'])

    def test_reverse_short_schedule_grid_no_longer_reports_false_downhill(self):
        for direction in ('forward', 'backward'):
            with self.subTest(direction=direction):
                game = create_game(route(), direction=direction)
                self.assertEqual(len(game.route.stations), 1)
                schedule = automatic_schedule(route(), direction=direction, recompute=True)
                self.assertGreater(schedule['legs'][0]['arrival'], 0)
                json.dumps(game.state(), allow_nan=False)

    def test_tolerance_boundary_and_large_gaps_are_not_silently_accepted(self):
        for gap, accepted in [(.049999, True), (.05, True), (.050001, False), (-.05, True), (-.050001, False)]:
            with self.subTest(gap=gap):
                result = inspect_route(route(gap))
                self.assertEqual(result['ok'], accepted)
                self.assertEqual(joins(result)[0]['severity'], 'warning' if accepted else 'error')
                for direction in ('forward', 'backward'):
                    if accepted:
                        create_game(route(gap), direction=direction)
                    else:
                        with self.assertRaisesRegex(ValueError, '高度不連續'):
                            create_game(route(gap), direction=direction)

    def test_no_data_or_rendered_height_changes(self):
        data = route(); before = copy.deepcopy(data)
        r = Route(data, editing=True)
        inspect_route(data); create_game(data, direction='backward')
        self.assertEqual(data, before)
        self.assertEqual(r.data['segments'], before['segments'])
        self.assertAlmostEqual(r.point(SEAM+.01)['z'], 1.29+GAP)

    def test_micro_intervals_and_boundary_roundoff_preserve_true_grade(self):
        source = Route(route(), editing=True); reverse = ReverseRoute(source)
        for dx in (.007, .000001):
            a, b = SEAM-dx, SEAM+dx
            expected = ((1.29-1.81)/SEAM) / 2
            self.assertAlmostEqual(source.grade_between(a,b), expected, places=6)
            self.assertAlmostEqual(reverse.grade_between(source.length-b,source.length-a), -expected, places=6)
        # Inverse chainage can land one representable float across the boundary.
        x = math.nextafter(SEAM, math.inf)
        self.assertAlmostEqual(source.grade_between(x,x+.007), 0., places=9)

    def test_multiple_tolerated_jumps_do_not_accumulate_into_a_gradient(self):
        d = route();d['segments']=[dict(length=1000,mode='absolute',radius=0,z_start=z,z_end=z) for z in (10,10.04,10.08,10.12)]
        r = Route(d, editing=True)
        self.assertAlmostEqual(r.grade_between(999.999,3000.001),0.,places=12)
        self.assertEqual(len(joins(inspect_route(d))),3)

    def test_real_short_height_spike_inside_segment_is_still_an_error(self):
        d=route(0);d['segments'][1].update(height_points=[[0,1.29],[.5,1.29],[.5001,1.27],[1,1.29]])
        result=inspect_route(d)
        self.assertFalse(result['ok'])
        self.assertTrue(any(i.get('code')=='downhill_brake_capacity' for i in result['issues']))

    def test_real_steep_downhill_and_large_gap_are_reported_together(self):
        d=route(.06);d['segments'][2]['z_end']=-499
        result=inspect_route(d)
        self.assertFalse(result['ok'])
        self.assertTrue(any(i['severity']=='error' for i in joins(result)))
        self.assertTrue(any(i.get('code')=='downhill_brake_capacity' for i in result['issues']))

    def test_braking_and_safety_curves_do_not_include_tolerated_jumps(self):
        gap=Route(route(),editing=True);clean=Route(route(0),editing=True);train=TRAINS['metro']
        for source in (gap,ReverseRoute(gap)):
            baseline=clean if source.direction=='forward' else ReverseRoute(clean)
            conf=resolved_settings(source.data,train)
            a=SafetyPatterns(source,train,conf);b=SafetyPatterns(baseline,train,conf)
            self.assertEqual(a.xs,b.xs)
            for x,y in zip(a.energy,b.energy):self.assertAlmostEqual(x,y,places=8)
            front=source.length-SEAM if source.direction=='backward' else SEAM
            a=BrakeAdvisor(source,train)._plan(front,None)
            b=BrakeAdvisor(baseline,train)._plan(front,None)
            for x,y in zip(a['grades'],b['grades']):self.assertAlmostEqual(x,y,places=8)


if __name__ == '__main__':
    unittest.main()
