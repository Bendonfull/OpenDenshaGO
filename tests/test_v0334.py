"""Long-service door, weather and signal regressions."""
import unittest
from unittest.mock import patch

from app import advance_physics
from braking import BrakeAdvisor
from engine import create_game
from environment import at_position, spatial_train, WEATHER
from safety_patterns import SafetyPatterns
from station_approach import StationApproaches
from test_v0312 import sheltered
from test_v031 import stop_at


def long_service():
    data = sheltered('clear')
    data['segments'][-1]['length'] = 44000
    data['terrain'] = [[0, 0], [8000, 0], [30000, 120], [50000, 0]]
    data['stations'][-1].update(center=48000, arrival=3000)
    data['environment']['passengers']['mode'] = 'auto'
    data['safety']['aspect_speeds'] = dict(yellow=25, double_yellow=45, yellow_green=65, white=15)
    return data


class Runtime0334(unittest.TestCase):
    def test_late_frame_does_not_cancel_door_state(self):
        g = create_game(long_service())
        stop_at(g)
        g.command('doors')
        start = g.t
        remainder = advance_physics(g, 1.5, .05, 0.)
        self.assertTrue(g.doors and not g.paused)
        self.assertAlmostEqual(g.t-start, .1)
        advance_physics(g, .02, 3.1, remainder)
        self.assertTrue(g.paused)
        advance_physics(g, .02, .01, 0.)
        self.assertTrue(g.paused)

    def test_advisor_keeps_geometry_but_refreshes_brake_force(self):
        g = create_game(long_service())
        g.state()
        advisor = g._brake_advisor
        stop = g.target()['stop']
        first = advisor._plan(g.s, stop)
        with patch.object(advisor, '_sample_geometry', side_effect=AssertionError):
            g.environment.set_weather('heavy_rain')
            second = advisor._plan(g.s, stop)
        self.assertIs(first['xs'], second['xs'])
        self.assertNotEqual(first['full'], second['full'])
        env = g.environment
        full = spatial_train(g.route, g.base_train, env.config, g.train_id,
                             env.weather, [0.], [env.passengers])
        reference = BrakeAdvisor(g.route, full)._plan(g.s, stop)
        for k in ('design','full','envelope'):
            for v,w in zip(reference[k], second[k]):
                self.assertAlmostEqual(v, w, places=7)

    def test_stop_and_weather_never_queue_full_predictions(self):
        data = long_service()
        data['environment']['weather_changes'] = [dict(at=2, weather='fog')]
        g = create_game(data)
        before = [s['scheduled_arrival'] for s in g.route.stations]
        self.assertIsNone(g.environment.preparations)
        g.state()
        grid = g.route._live_grid
        with patch('engine.automatic_schedule', side_effect=AssertionError), \
             patch('runtime_planning._executor.submit', side_effect=AssertionError), \
             patch.object(SafetyPatterns, '_geometry', side_effect=AssertionError):
            stop_at(g)
            g.t += 1800
            g.command('doors')
            self.assertTrue(g.doors)
            g.tick(.01)
            self.assertEqual(g.environment.weather, 'fog')
            self.assertGreater(g.target()['predicted_arrival'], before[-1])
            for weather in WEATHER:
                g.environment.set_weather(weather)
                g.tick(.01)
                state = g.state(False)
                self.assertTrue(state['prediction_lightweight'])
                self.assertFalse(state['paused'] or state['prediction_updating'])
                self.assertIs(g.route._live_grid, grid)
            kinds = [e['type'] for e in g.journal.events]
            self.assertEqual(kinds.count('station.arrived'), 1)
            self.assertEqual(kinds.count('doors.opened'), 1)
            self.assertEqual([s['scheduled_arrival'] for s in g.route.stations], before)
            g.command('pause')
            g.environment.set_weather('clear')
            self.assertTrue(g.paused)

    def test_live_braking_and_signal_stages_match_full_rebuild(self):
        for direction in ('forward', 'backward'):
            g = create_game(long_service(), direction=direction)
            env = g.environment
            self.assertGreater(len(env.live_positions), 2)
            for count, weather in enumerate(WEATHER):
                env.passengers = count * 450
                env.set_weather(weather)
                full = spatial_train(g.route, g.base_train, env.config, g.train_id,
                                     weather, [0.], [env.passengers])
                reference = SafetyPatterns(g.route, full, g.safety.config)
                live = g.safety.patterns
                self.assertEqual(reference.xs, live.xs)
                for x in live.xs[::19]:
                    for key in ('brake', 'accel', 'emergency'):
                        self.assertAlmostEqual(at_position(g.train, x)[key], at_position(full, x)[key])
                    target = dict(s=min(x+1200, g.route.length), speed=0.)
                    self.assertAlmostEqual(reference.allowed(x,target), live.allowed(x,target), places=6)
                targets = [dict(s=x,speed=v) for x,v in ((3000,30),(4200,0),(8000,70),(39900,0))]
                for x in (0, 2915, 3000, 3001, 4199.9, 4200, 4300, 39800, 44500):
                    value, active = live.envelope(x, 120, targets)
                    expected, controlling = reference.envelope(x, 120, targets)
                    self.assertAlmostEqual(value, expected, places=6)
                    self.assertIs(active, controlling)
                original = StationApproaches(g.route, full)
                original.patterns = reference
                for i in range(len(g.route.stations)):
                    expected = original.for_station(i)['stages']
                    actual = g._signal_controller.approaches.for_station(i)['stages']
                    self.assertEqual([s['aspect'] for s in actual], [s['aspect'] for s in expected])
                    for a,b in zip(actual, expected):
                        self.assertAlmostEqual(a['s'], b['s'], places=5)
