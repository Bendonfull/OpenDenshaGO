"""Service-stable random rail choice, door alignment and validated mainline metadata."""
import copy
import unittest
from unittest.mock import patch
from engine import create_game, continue_service
from station_scenery import validate_station_scene
from test_v032 import example
from test_v0321 import layout


def random_layout():
    cfg = layout()
    cfg['active_tracks'] = dict(forward='random', backward='random')
    cfg['mainline_connections'] = dict(enabled=True, start_track='T0', end_track='T1',
                                       branch_tracks=['T1'], transition_m=180)
    return cfg


class StationRail0321a(unittest.TestCase):
    def route(self):
        data = example()
        for st in data['stations'] + [data['start_station']]:
            st['station_scene'] = random_layout()
        return data

    def test_random_picks_each_service_once_with_matching_doors(self):
        data = self.route()
        original = copy.deepcopy(data)
        for direction in ('forward', 'backward'):
            for index in (0, -1):
                with patch('station_scenery.random.choice', side_effect=lambda rows: rows[index]) as choose:
                    game = create_game(data, direction=direction)
                    calls = sum(c.args == (['T0', 'T1'],) for c in choose.call_args_list)
                    for _ in range(12):
                        game.tick(.1)
                        for st in game.state()['service_stations']:
                            self.assertEqual(st['station_scene']['resolved_tracks'][direction], ['T0', 'T1'][index])
                            expected = 'right' if (direction == 'forward') == (index == 0) else 'left'
                            self.assertEqual(st['platform_side'], expected)
                    self.assertEqual(sum(c.args == (['T0', 'T1'],) for c in choose.call_args_list), calls)
                    self.assertEqual(calls, 3)
        self.assertEqual(data, original)

    def test_restart_rerolls_and_single_candidate_is_valid(self):
        data = self.route()
        with patch('station_scenery.random.choice', side_effect=lambda rows: rows[0]):
            a = create_game(data)
        with patch('station_scenery.random.choice', side_effect=lambda rows: rows[-1]):
            b = create_game(data)
        self.assertEqual(a.route.stations[0]['station_scene']['resolved_tracks']['forward'], 'T0')
        self.assertEqual(b.route.stations[0]['station_scene']['resolved_tracks']['forward'], 'T1')
        data['stations'][0]['station_scene']['stopping_tracks']['forward'] = ['T1']
        self.assertEqual(create_game(data).route.stations[0]['station_scene']['resolved_tracks']['forward'], 'T1')

    def test_turnback_rerolls_reverse_direction(self):
        game = create_game(self.route())
        game.done = True
        game.results = [dict(station=game.route.stations[-1]['name'])]
        with patch('station_scenery.random.choice', side_effect=lambda rows: rows[-1]):
            reverse = continue_service(game)
        self.assertEqual(reverse.route.direction, 'backward')
        self.assertEqual(reverse.route.origin['station_scene']['resolved_tracks']['backward'], 'T1')

    def test_metadata_roundtrip_default_connections_and_no_trusted_runtime_choice(self):
        cfg = random_layout()
        cfg['resolved_tracks'] = dict(forward='missing')
        normalized = validate_station_scene(cfg)
        self.assertEqual(normalized['active_tracks']['forward'], 'random')
        self.assertEqual(normalized['mainline_connections'], cfg['mainline_connections'])
        self.assertNotIn('resolved_tracks', normalized)
        del cfg['mainline_connections']
        self.assertTrue(validate_station_scene(cfg)['mainline_connections']['enabled'])

    def test_bad_connections_are_rejected(self):
        changes = [('start_track', 'missing'), ('end_track', []), ('branch_tracks', ['T1','T1']),
                   ('branch_tracks', ['missing']), ('enabled', 1), ('enabled', False),
                   ('transition_m', float('nan')), ('transition_m', 0), ('transition_m', 10001)]
        for key, value in changes:
            cfg = random_layout()
            cfg['mainline_connections'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_station_scene(cfg)


if __name__ == '__main__':
    unittest.main()
