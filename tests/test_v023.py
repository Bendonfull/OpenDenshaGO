"""Targeted checks for advice, mode isolation, grade physics and service results."""
import copy
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from braking import effective_deceleration
from engine import create_game, continue_service, TRAINS, Game, service_route


def data(grade=0.):
    return dict(name='煞車驗證線', global_limit=80, start_time=28800,
                terrain=[[0, 100], [10000, 100 + grade * 10000]],
                segments=[dict(length=10000, radius=0, mode='ground', offset=0)],
                start_station=dict(name='起站', center=300),
                stations=[dict(name='終站', center=4000, arrival=400, dwell=20)])


class BrakingTests(unittest.TestCase):
    def moving(self, route=None, s=3500, speed=60, train='metro', direction='forward'):
        g = create_game(route or data(), train, direction=direction)
        g.s, g.v = s, speed / 3.6
        return g

    def test_flat_brake_point_matches_energy_formula(self):
        g = self.moving()
        a = g.state()['assistance']
        d = g.target()['stop'] - g.s
        expected = d - g.v**2 / (2 * effective_deceleration(g.train['brake'] * .75, 0)) - a['reserve_m']
        self.assertAlmostEqual(a['brake_in_m'], expected, places=6)
        self.assertEqual(a['target']['name'], '終站 停車線')

    def test_downhill_brakes_earlier_uphill_later(self):
        advice = [self.moving(data(grade)).state()['assistance'] for grade in (-.025, 0, .025)]
        self.assertLess(advice[0]['brake_in_m'], advice[1]['brake_in_m'])
        self.assertLess(advice[1]['brake_in_m'], advice[2]['brake_in_m'])

    def test_future_grade_not_just_current_grade(self):
        flat = data()
        downhill = data()
        downhill['terrain'] = [[0,100], [3600,100], [10000,-60]]
        a = self.moving(flat).state()['assistance']
        b = self.moving(downhill).state()['assistance']
        self.assertLess(b['brake_in_m'], a['brake_in_m'])
        self.assertLess(b['full_brake_margin_m'], a['full_brake_margin_m'])

    def test_reverse_uses_opposite_grade(self):
        route = data(.025)
        f = self.moving(route, s=1500).state()['assistance']
        # Mirror the front position to obtain the same distance to the reversed stop.
        g = create_game(route, direction='backward')
        g.s = g.target()['stop'] - (f['target']['distance'])
        g.v = 60 / 3.6
        b = g.state()['assistance']
        self.assertLess(b['brake_in_m'], f['brake_in_m'])

    def test_pass_station_is_not_a_stop_target(self):
        route = data()
        route['stations'].insert(0, dict(name='過站', center=2000, arrival=100, stop_enabled=False))
        a = self.moving(route, s=1500).state()['assistance']
        self.assertEqual(a['stop_station'], '終站')
        self.assertGreater(a['target']['distance'], 2000)

    def test_restriction_can_control_before_station(self):
        route = data()
        route['segments'] = [dict(length=2000,radius=0),dict(length=2000,radius=0,limit=40),dict(length=6000,radius=0)]
        a = self.moving(route, s=1930).state()['assistance']
        self.assertEqual(a['target']['kind'], 'speed')
        self.assertEqual(a['target']['speed_kmh'], 40)
        self.assertEqual(a['target']['distance'], 70)
        self.assertGreaterEqual(a['recommended_notch'], 1)

    def test_limits_and_release_points_shared_without_extra_train_length(self):
        route = data()
        route['segments'] = [dict(length=2000,radius=0,limit=40),dict(length=8000,radius=0)]
        g = self.moving(route, s=2020, speed=35)
        state = g.state()
        release = next(e for e in state['restrictions'] if e['release'])
        self.assertAlmostEqual(release['distance'], 2000 + g.train['length'] - g.s)
        self.assertLessEqual(state['assistance']['allowed_speed_kmh'], 40)

    def test_current_B_prediction_matches_actual_stop_on_grade(self):
        g = self.moving(data(-.02), s=3500, speed=50)
        g.notch, g.paused = -5, False
        a = g.state()['assistance']
        self.assertEqual(a['prediction_notch'], 5)
        self.assertTrue(a['prediction_current'])
        predicted = g.s + a['predicted_stop_distance_m']
        for _ in range(20000):
            if g.v <= .001: break
            g.tick(.01)
        self.assertEqual(g.v, 0)
        self.assertAlmostEqual(g.s, predicted, delta=.3)

    def test_coasting_prediction_is_explicitly_hypothetical_B6(self):
        g = self.moving()
        a = g.state()['assistance']
        self.assertFalse(a['prediction_current'])
        self.assertEqual(a['prediction_notch'], 6)
        g.v=0
        a=g.state()['assistance']
        self.assertFalse(a['needs_reduction'])
        self.assertIsNone(a['brake_in_m'])

    def test_insufficient_brake_warning_is_finite(self):
        g = self.moving(s=4000, speed=80)
        a = g.state()['assistance']
        self.assertTrue(a['insufficient'])
        self.assertEqual(a['status'], 'urgent')
        self.assertEqual(a['recommended_notch'], 8)
        json.dumps(a, allow_nan=False)

    def test_steep_downhill_does_not_invent_a_stop(self):
        route = data(-.15)
        route['terrain'] = [[0,2000],[10000,500]]
        # Intentionally bypass route admission to retain the advisor's internal
        # impossible-grade test. Normal loads now reject this route in 0.3.0.2.
        g = Game(service_route(route))
        g.s, g.v = 3900, 40 / 3.6
        a = g.state()['assistance']
        self.assertTrue(a['insufficient'])
        self.assertIsNone(a['predicted_stop_distance_m'])
        json.dumps(a, allow_nan=False)

    def test_classic_never_creates_or_returns_advisor(self):
        g = create_game(data(), mode='classic')
        self.assertIsNone(g.state()['assistance'])
        self.assertFalse(hasattr(g, '_brake_advisor'))
        g.mode = 'simple'
        self.assertIsNotNone(g.state()['assistance'])
        g.mode = 'classic'
        self.assertIsNone(g.state(False)['assistance'])

    def test_advice_does_not_mutate_simulation(self):
        g = self.moving(s=3900)
        before = (g.s,g.v,g.notch,g.t,copy.deepcopy(g.results),g.limit())
        for _ in range(3): g.state()
        self.assertEqual((g.s,g.v,g.notch,g.t,g.results,g.limit()), before)

    def test_doors_reverse_emergency_done_and_stop_line(self):
        g = self.moving()
        for flag in ['doors','reverse','emergency']:
            setattr(g,flag,True)
            self.assertFalse(g.state()['assistance']['active'])
            setattr(g,flag,False)
        g.s = g.target()['stop']
        self.assertFalse(g.state()['assistance']['active'])
        g.done = True
        self.assertIsNone(g.state()['assistance'])

    def test_all_train_types_give_finite_curves(self):
        for train in TRAINS:
            with self.subTest(train=train):
                g = self.moving(train=train, speed=min(60,TRAINS[train]['vmax']))
                a = g.state()['assistance']
                self.assertTrue(a['curve'])
                self.assertLessEqual(a['allowed_speed_kmh'], g.limit())
                self.assertTrue(0 <= a['recommended_notch'] <= 8)
                json.dumps(a, allow_nan=False)

    def test_turnback_keeps_total_but_starts_fresh_result_rows(self):
        g = self.moving()
        g.s, g.v, g.paused = g.target()['stop'], 0, False
        g.command('doors')
        new = continue_service(g)
        s = new.state()
        self.assertEqual(len(s['results']),1)
        self.assertEqual(s['service_result_offset'],1)
        self.assertEqual(s['service_index'],0)
        self.assertEqual(s['service_stations'][0]['arrival'],None)
        self.assertEqual(new.mode,'simple')


if __name__ == '__main__':
    unittest.main()
