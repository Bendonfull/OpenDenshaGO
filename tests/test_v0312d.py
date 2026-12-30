"""Deferred weather prediction and precomputed immediate protection variants."""
import copy
import unittest
from unittest.mock import patch
from engine import create_game,TRAINS
from environment import WEATHER,effective_dynamics,spatial_train,at_position
from safety_patterns import SafetyPatterns
from test_v031 import route
from test_v0312c import long_route,Queue
from test_v0312 import sheltered


class Weather0312d(unittest.TestCase):
    def test_weather_reply_precedes_delayed_prediction_and_safety_is_current(self):
        g=create_game(long_route());q=Queue();clock=[100.]
        original=[s['scheduled_arrival'] for s in g.route.stations]
        with patch('runtime_planning.time.monotonic',side_effect=lambda:clock[0]),patch('runtime_planning._executor',q):
            g.environment.set_weather('heavy_rain');s=g.state()
            self.assertEqual(s['environment']['weather'],'heavy_rain');self.assertTrue(s['prediction_updating'])
            self.assertEqual(len(q.jobs),0)
            expected=effective_dynamics(g.base_train,g.environment.config,g.environment.passengers,'heavy_rain',g.train_id)
            self.assertAlmostEqual(g.train['brake'],expected['brake'])
            self.assertEqual(g.safety.patterns.train,g.train)
            clock[0]=100.99;g.state();self.assertEqual(len(q.jobs),0)
            clock[0]=101.01;g.state();self.assertEqual(len(q.jobs),1)
            q.finish();g.state()
        self.assertFalse(g.prediction_planner.busy)
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],original)

    def test_short_route_weather_also_never_runs_schedule_in_the_request(self):
        g=create_game(route());q=Queue()
        with patch('runtime_planning._executor',q),patch('engine.automatic_schedule',side_effect=AssertionError('synchronous schedule')):
            g.environment.set_weather('heavy_rain');g.state()
            self.assertTrue(g.prediction_planner.busy);self.assertEqual(len(q.jobs),0)

    def test_rapid_weather_changes_debounce_to_latest_request(self):
        g=create_game(long_route());q=Queue();clock=[100.]
        with patch('runtime_planning.time.monotonic',side_effect=lambda:clock[0]),patch('runtime_planning._executor',q):
            for weather in ('heavy_rain','fog','clear'):
                g.environment.set_weather(weather);clock[0]+=.2;g.state()
            self.assertEqual(len(q.jobs),0)
            clock[0]=101.5;g.state();self.assertEqual(len(q.jobs),1)
            self.assertEqual(q.jobs[0][2]['environment']['weather'],'clear')
            q.finish();g.state()
        self.assertFalse(g.prediction_planner.busy)

    def test_prepared_weather_avoids_pattern_spatial_and_approach_rebuild(self):
        g=create_game(long_route());saved=copy.deepcopy(g.route.data)
        self.assertEqual(len(g.environment.preparations.cache),5)
        rng=g.environment.passenger_rng.getstate();weather_rng=g.environment.weather_rng.getstate()
        with patch('safety_patterns.SafetyPatterns',side_effect=AssertionError('new patterns')),patch('station_approach.StationApproaches',side_effect=AssertionError('new approaches')),patch('environment.spatial_train',side_effect=AssertionError('new spatial train')):
            for weather in WEATHER:g.environment.set_weather(weather);g.state()
        self.assertEqual(g.environment.passenger_rng.getstate(),rng)
        self.assertEqual(g.environment.weather_rng.getstate(),weather_rng)
        self.assertEqual(g.route.data,saved)

    def test_prepared_physics_matches_actual_exposure_in_both_directions(self):
        d=sheltered();d['segments'][-1]['length']+=25000
        d['terrain'][-1][0]=33000
        for direction in ('forward','backward'):
            g=create_game(d,direction=direction)
            for weather in WEATHER:
                g.environment.set_weather(weather)
                fresh=spatial_train(g.route,g.base_train,g.environment.config,g.train_id,weather,[0.],[g.environment.passengers])
                for s in (1500,2200,4000,g.route.length-2200):
                    g.s=s;g.environment.apply_position()
                    expected=at_position(fresh,s)
                    for key in ('accel','brake','emergency'):self.assertAlmostEqual(g.train[key],expected[key],places=9)

    def test_prepared_patterns_match_fresh_for_all_weather(self):
        g=create_game(long_route());positions=(100,500,1000,2000,2900,6000)
        for weather in WEATHER:
            g.environment.set_weather(weather)
            fresh=SafetyPatterns(g.route,g.train,g.safety.config)
            for s in positions:self.assertAlmostEqual(g.safety.patterns.allowed(s,dict(s=7000,speed=0)),fresh.allowed(s,dict(s=7000,speed=0)),places=9)

    def test_new_load_preparation_is_delayed_isolated_and_old_load_is_discarded(self):
        d=long_route();d['environment']['passengers']['mode']='manual'
        g=create_game(d);q=Queue();clock=[100.]
        with patch('runtime_planning.time.monotonic',side_effect=lambda:clock[0]),patch('runtime_planning._executor',q):
            g.environment.set_passengers(321);self.assertEqual(len(q.jobs),0)
            prep=g.environment.preparations;clock[0]=101.3;prep.poll();self.assertEqual(len(q.jobs),1)
            self.assertIsNot(q.jobs[0][2]['route'].stations[0],g.route.stations[0])
            g.environment.set_passengers(456);q.finish();prep.poll()
            self.assertFalse(any(k[1]==321 for k in prep.cache))
            clock[0]=103.;prep.poll();q.finish(1);prep.poll()
            self.assertTrue(any(k[1]==456 for k in prep.cache));self.assertLessEqual(len(prep.cache),10)
        self.assertEqual(g.environment.passengers,456)

    def test_completed_service_discards_deferred_forecast(self):
        g=create_game(long_route());q=Queue()
        with patch('runtime_planning._executor',q):
            g.environment.set_weather('heavy_rain');g.done=True;g.state()
            self.assertFalse(g.prediction_planner.busy);self.assertEqual(len(q.jobs),0)

    def test_stop_pattern_change_never_reuses_old_weather_approach(self):
        g=create_game(long_route());old=g._signal_controller.approaches
        g.route.stations[0]['stop_enabled']=False;g.environment.set_weather('heavy_rain')
        self.assertIsNot(g._signal_controller.approaches,old)
        self.assertIsNone(g._signal_controller.approaches.for_station(0))


if __name__=='__main__':unittest.main()
