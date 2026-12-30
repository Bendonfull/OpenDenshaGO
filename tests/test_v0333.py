"""Thermal model and dense-fog lifecycle regressions."""
import unittest
from unittest.mock import patch

from engine import create_game
from operational_events import KINDS
from runtime_planning import calculate
from test_traction0327 import drive, straight_route
from test_v026 import event, route, Rng
from visibility import DENSE_FOG_VISIBILITY_M


def fog_route():
    data = route()
    data['event_definitions'] = [event(kind='dense_fog', name='特濃霧', speed_kmh=25)]
    return data


class Thermal0333(unittest.TestCase):
    def test_high_speed_low_notch_cuts_current_and_cools(self):
        game = create_game(straight_route(), 'metro', 'classic')
        game.paused = False
        game.notch = 1
        game.v = 70 / 3.6
        game.traction.temperature = 98.
        game.traction.brake_temperature = 80.
        self.assertEqual(game.traction.output(game.train, 1, game.v)[0], 0)
        drive(game, 10)
        self.assertGreater(game.v * 3.6, game.traction.limits[0])
        self.assertLess(game.traction.temperature, 98.)
        self.assertLess(game.traction.brake_temperature, 80.)

    def test_service_brake_heats_motor_and_friction_emergency_heats_friction(self):
        service = create_game(straight_route(), 'n700s', 'classic')
        emergency = create_game(straight_route(), 'n700s', 'classic')
        for game in (service, emergency):
            game.paused = False
            game.v = 270 / 3.6
            game.notch = -6
        emergency.command('emergency')
        for game in (service, emergency):
            drive(game, 8)
        self.assertGreater(service.traction.temperature, emergency.traction.temperature)
        self.assertGreater(emergency.traction.brake_temperature, service.traction.brake_temperature)
        self.assertGreater(service.traction.electric_brake_fraction, 0)
        self.assertEqual(emergency.traction.electric_brake_fraction, 0)
        self.assertGreater(service.traction.brake_temperature, 25.)

    def test_brake_heat_dissipates_while_holding_train_stopped(self):
        game = create_game(straight_route(), 'metro', 'classic')
        game.traction.brake_temperature = 100.
        game.paused = False
        game.notch = -8
        drive(game, 10)
        self.assertEqual(game.v, 0.)
        self.assertEqual(game.traction.electric_brake_fraction, 0.)
        self.assertLess(game.traction.brake_temperature, 100.)


class DenseFog0333(unittest.TestCase):
    def test_publish_restrict_and_clear_in_both_service_directions(self):
        for direction in ('forward', 'backward'):
            with self.subTest(direction=direction):
                game = create_game(fog_route(), direction=direction)
                fog = game.incidents.records[0]
                self.assertEqual(game.incidents.state()['active'], [])
                self.assertFalse(game.state()['environment']['dense_fog'])
                game.t = 1.
                game.s = fog['start_s'] - 300
                game.incidents.update()
                self.assertEqual(fog['status'], 'active')
                self.assertIn('室外能見度 50 m', game.message)
                self.assertFalse(game.state()['environment']['dense_fog'])
                self.assertTrue(any(r['limit'] == 25 and r['temporary'] for r in game.state()['restrictions']))
                boundaries = game.route.speed_events(game.train)
                self.assertIs(game.route.speed_events(game.train), boundaries)
                game.s = fog['start_s']
                view = game.state()['environment']
                self.assertFalse(view['enabled'])
                self.assertTrue(view['dense_fog'])
                self.assertEqual(view['visibility_m'], DENSE_FOG_VISIBILITY_M)
                self.assertEqual(game.limit(), 25)
                game.s = fog['end_s']
                self.assertFalse(game.state()['environment']['dense_fog'])
                self.assertEqual(game.limit(), 25)
                game.s += game.train['length']
                game.incidents.update()
                self.assertEqual(game.limit(), 80)
                self.assertEqual(fog['status'], 'completed')
                self.assertFalse(any(row.get('temporary') for row in game.route.speed_events(game.train)))

    def test_timetable_only_books_delay_beyond_existing_slack(self):
        for has_slack in (False, True):
            with self.subTest(has_slack=has_slack):
                data = fog_route()
                # A late notification close to the first station's independently
                # feasible schedule consumes the margin with or without fog.
                if has_slack:
                    for i, station in enumerate(data['stations']):
                        station['arrival'] = 2000+200*i
                game = create_game(data)
                game.t, game.s = 140., 700.
                game.incidents.update()
                job = game.prediction_planner.pending
                self.assertEqual(job['speed_ids'], ['event1'])
                result = calculate(job)
                game.apply_speed_schedule(result, job['speed_ids'])
                station = game.route.stations[0]
                delay = station['operational_arrival'] - station['scheduled_arrival']
                self.assertEqual(delay>0, not has_slack)
                game.apply_speed_schedule(result, job['speed_ids'])
                self.assertEqual(station['operational_arrival']-station['scheduled_arrival'], delay)

    def test_random_fog_is_opt_in_and_wrong_speed_is_rejected(self):
        data = route()
        types = {kind:dict(enabled=False) for kind in KINDS if kind != 'dense_fog'}
        data['operational_events'] = dict(random_enabled=True, probability_percent=100, types=types)
        with patch('operational_events.random.Random', return_value=Rng()):
            self.assertEqual(create_game(data).incidents.records, [])
            types['dense_fog'] = dict(enabled=True)
            fog = create_game(data).incidents.records[0]
        self.assertEqual((fog['kind'], fog['speed_kmh']), ('dense_fog', 25.))
        invalid = fog_route()
        invalid['event_definitions'][0]['speed_kmh'] = 31
        with self.assertRaises(ValueError):
            create_game(invalid)

    def test_ordinary_fog_migrates_legacy_value_and_live_rejects_lower_than_event(self):
        data = route()
        visibility = dict(enabled=True, mode='custom', ranges={'fog':dict(min_m=10,max_m=40)})
        data['environment'] = dict(enabled=True, weather='fog', visibility=visibility)
        game = create_game(data)
        self.assertEqual(game.state()['environment']['visibility_m'], DENSE_FOG_VISIBILITY_M)
        with self.assertRaisesRegex(ValueError, '濃霧最低能見度'):
            game.environment.set_visibility(visibility)
        self.assertEqual(game.environment.visibility_config['ranges']['fog']['min_m'], DENSE_FOG_VISIBILITY_M)
