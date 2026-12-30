"""Power caps, slip, thermal recovery and legacy release boards."""
import json
import unittest
from unittest.mock import patch

from engine import Game, Route, TRAINS, automatic_schedule, continue_service, create_game, load_trains
from wayside_generator import generate_objects


def straight_route(length=100_000):
    segments = [dict(length=min(100_000, length-start)) for start in range(0, length, 100_000)]
    return dict(segments=segments, terrain=[[0, 0], [length, 0]],
                start_station=dict(name='起點', center=500, platform=450),
                stations=[dict(name='終點', center=length-600, platform=450, arrival=2000, dwell=20)])


def drive(game, seconds):
    for _ in range(round(seconds / .2)):
        game.tick(.2)


class TractionTests(unittest.TestCase):
    def test_all_models_reach_their_own_caps_and_keep_eight_brake_notches(self):
        self.assertEqual(len({len(train['power_notch_limits_kmh']) for train in TRAINS.values()}), 6)
        for model, train in TRAINS.items():
            with self.subTest(model=model):
                game = Game(Route(straight_route(320_000)), model, 'classic')
                game.command('pause')
                limits = train['power_notch_limits_kmh']
                self.assertEqual(limits[-1], train['theoretical_max_kmh'])
                self.assertEqual(game.limit(), train['operating_max_kmh'])
                for notch, limit in enumerate(limits, 1):
                    game.command('power')
                    self.assertEqual(game.notch, notch)
                    for _ in range(12500):
                        game.tick(.2)
                        if game.v * 3.6 >= limit - 1e-7:
                            break
                    self.assertAlmostEqual(game.v * 3.6, limit, places=6)
                    drive(game, 2)
                    self.assertAlmostEqual(game.v * 3.6, limit, places=6)
                    self.assertEqual(game.state()['traction']['shift_up'], notch < len(limits))
                self.assertEqual(game.limit(), train['operating_max_kmh'])
                self.assertEqual(game.state()['traction']['power_notch_max_kmh'], train['theoretical_max_kmh'])
                if limits[-1] > train['operating_max_kmh'] + 1:
                    self.assertGreater(game.driving_results.overspeed_seconds, 0)
                else:
                    self.assertEqual(game.driving_results.overspeed_seconds, 0)
                game.command('power')
                self.assertEqual(game.notch, len(limits))
                game.command('coast')
                for _ in range(10):
                    game.command('brake')
                self.assertEqual(game.notch, -8)

    def test_timetable_still_plans_to_operating_speed(self):
        route = straight_route(120_000)
        route['global_limit'] = 400
        route['stations'].insert(0, dict(name='通過站', center=60_000, stop_enabled=False))
        result = automatic_schedule(route, 'n700s', recompute=True)
        self.assertEqual(result['legs'][0]['pass_speed_kmh'], 300)

    def test_legacy_and_invalid_train_configurations(self):
        original = dict(TRAINS['metro'])
        old = {key: value for key, value in original.items() if key != 'theoretical_max_kmh'}
        old['power_notch_limits_kmh'] = [18, 34, 50, 65, 80]
        with patch('train_catalog.Path.read_text', return_value=json.dumps(old)):
            self.assertEqual(load_trains()['metro']['theoretical_max_kmh'], 80)
        for maximum in (70, 95, float('inf'), True):
            with self.subTest(maximum=maximum):
                invalid = dict(original, theoretical_max_kmh=maximum)
                with patch('train_catalog.Path.read_text', return_value=json.dumps(invalid)):
                    with self.assertRaises(ValueError):
                        load_trains()

    def test_above_current_gear_coasts_instead_of_braking_to_the_cap(self):
        game = Game(Route(straight_route()), 'metro', 'classic')
        game.paused = False
        game.v = 10.
        game.command('power')
        game.tick(.01)
        self.assertLess(game.v, 10.)
        self.assertGreater(game.v * 3.6, game.traction.limits[0])

    def test_high_notch_slip_heats_derates_and_coasting_restores_power(self):
        game = Game(Route(straight_route()), 'shinkansen', 'classic')
        game.command('pause')
        for _ in range(8):
            game.command('power')
        status = game.state()['traction']
        self.assertTrue(status['gear_slip'])
        self.assertFalse(status['wheel_slip'])
        drive(game, 65)
        hot = game.state()['traction']
        self.assertTrue(hot['overheating'])
        self.assertLess(hot['efficiency'], 1.)
        hot_acceleration = game.traction.output(game.train, 1, 0.)[0]
        game.command('pause')
        drive(game, 15)
        self.assertEqual(game.state()['traction']['temperature_c'], hot['temperature_c'])
        game.command('pause')
        game.command('coast')
        drive(game, 100)
        self.assertEqual(game.state()['traction']['efficiency'], 1.)
        self.assertGreater(game.traction.output(game.train, 1, 0.)[0], hot_acceleration)

    def test_low_adhesion_can_overheat_in_an_appropriate_notch(self):
        data = straight_route()
        data['environment'] = dict(enabled=True, weather='heavy_rain', adhesion='low')
        game = Game(Route(data), 'metro', 'classic')
        game.command('pause')
        game.command('power')
        cold = game.state()['traction']
        self.assertFalse(cold['gear_slip'])
        self.assertTrue(cold['wheel_slip'])
        drive(game, 32)
        hot = game.state()['traction']
        self.assertTrue(hot['overheating'])
        self.assertFalse(hot['gear_slip'])

    def test_turnback_counts_station_cooling_for_same_train(self):
        game = create_game(straight_route(4000))
        game.t = game.route.stations[0]['arrival']
        game.s = game.target()['stop']
        game.command('pause')
        game.traction.temperature = 105
        game.command('doors')
        self.assertTrue(game.done)
        new = continue_service(game)
        self.assertGreater(new.traction.temperature, 25)
        self.assertLess(new.traction.temperature, game.traction.temperature)

    def test_release_sign_value_survives_and_old_blank_uses_entering_segment(self):
        data = straight_route(5000)
        data['segments'] = [dict(length=2300, limit=40), dict(length=2700, limit=75)]
        data['objects'] = [
            dict(id='blank', s=2300, kind='sign', type='speed_release', direction='both'),
            dict(id='posted', s=2250, kind='sign', type='speed_release', direction='both', value=65),
        ]
        for direction, expected in [('forward', 75), ('backward', 40)]:
            with self.subTest(direction=direction):
                game = create_game(data, direction=direction)
                boards = {o['id']: o['value'] for o in game.state()['wayside']}
                self.assertEqual(boards, {'blank': expected, 'posted': 65})
        data['objects'] = []
        generated = generate_objects(data, options={'signals': False, 'station_signs': False})['route']
        releases = [o for o in generated['objects'] if o['type'] == 'speed_release']
        self.assertEqual([(o['s'], o['value']) for o in releases], [(2300 + TRAINS['metro']['length'], 75)])


if __name__ == '__main__':
    unittest.main()
