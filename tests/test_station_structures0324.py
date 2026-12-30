"""Check scenic metadata and the authoritative station identity for platform doors."""

import copy
import json
from pathlib import Path
import unittest

from engine import create_game
from route_objects import migrate
from station_scenery import validate_station_scene

ROUTE = Path(__file__).resolve().parents[1] / 'routes' / 'example/station_structures_demo.json'


class StationStructureTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(ROUTE.read_text(encoding='utf-8'))

    def test_routes_keep_structures_in_both_directions(self):
        route = migrate(self.data)
        self.assertEqual(route['version'], '0.4.2.1')
        self.assertEqual(route['schema_version'], 2)
        reloaded = json.loads(json.dumps(route))
        for direction in ('forward', 'backward'):
            state = create_game(reloaded, direction=direction).state()
            by_id = {station['station_id']: station for station in state['service_stations']}
            self.assertEqual(by_id[-1]['station_scene']['structure']['type'], 'auto')
            self.assertEqual(by_id[0]['station_scene']['structure']['access'], 'both')
            self.assertEqual(by_id[1]['station_scene']['structure']['access'], 'stairs')
            self.assertEqual(by_id[2]['station_scene']['structure']['access'], 'escalator')

    def test_decor_round_trips_for_both_service_directions(self):
        route = json.loads(json.dumps(migrate(self.data)))
        authored = route['stations'][0]['station_scene']
        for direction in ('forward', 'backward'):
            state = create_game(route, direction=direction).state()
            actual = next(s['station_scene'] for s in state['service_stations'] if s['station_id'] == 0)
            self.assertEqual(actual['objects'], authored['objects'])
            self.assertEqual(actual['platforms'][0]['appearance'], authored['platforms'][0]['appearance'])
        self.assertEqual(route['schema_version'], 2)

    def test_invalid_decor_is_rejected(self):
        for key, invalid in [('platform_id', 'missing'), ('rotation_deg', 181), ('kind', 'missing'),
                             ('offset_m', True), ('position_m', float('nan')), ('id', 'O2'), ('text', 'a\nb')]:
            with self.subTest(key=key):
                scene = copy.deepcopy(self.data['stations'][0]['station_scene'])
                scene['objects'][0][key] = invalid
                with self.assertRaises(ValueError):
                    validate_station_scene(scene)
        scene = self.data['stations'][0]['station_scene']
        scene['platforms'][0]['appearance']['door_type'] = 'unknown'
        with self.assertRaises(ValueError):
            validate_station_scene(scene)

    def test_optional_structure_and_validation(self):
        source = self.data['stations'][0]['station_scene']
        original = copy.deepcopy(source)
        del source['structure']
        self.assertNotIn('structure', validate_station_scene(source))
        source['structure'] = {}
        self.assertEqual(validate_station_scene(source)['structure'],
                         dict(type='none', access='none', lighting='off', platform_doors=False))
        for key, value in [('type', 'bridge'), ('access', True), ('lighting', 1), ('platform_doors', 'true')]:
            with self.subTest(key=key):
                source['structure'] = {**original['structure'], key: value}
                with self.assertRaises(ValueError):
                    validate_station_scene(source)
        source['structure'] = None
        with self.assertRaises(ValueError):
            validate_station_scene(source)

    def test_opening_reports_current_platform_after_target_advances(self):
        for st in self.data['stations']:
            st['name'] = '同名站'
        for direction, expected_id, side in [('forward', 0, 'both'), ('backward', 1, 'left')]:
            with self.subTest(direction=direction):
                game = create_game(self.data, direction=direction)
                self.assertIsNone(game.state()['door_station_id'])
                current = game.target()
                game.s = current['stop']
                game.t = current['arrival']
                game.command('pause')
                game.command('doors')
                opened = game.state()
                self.assertTrue(opened['doors'])
                self.assertEqual(opened['door_station_id'], expected_id)
                self.assertEqual(opened['door_side'], side)
                self.assertNotEqual(opened['target']['station_id'], expected_id)
                game.t = game.release
                game.command('doors')
                self.assertFalse(game.state()['doors'])
                self.assertIsNone(game.state()['door_station_id'])

    def test_terminal_open_keeps_last_station_identity(self):
        game = create_game(self.data)
        game.index = len(game.route.stations) - 1
        game.s = game.target()['stop']
        game.t = game.target()['arrival']
        game.command('pause')
        game.command('doors')
        terminal = game.state()
        self.assertTrue(terminal['done'])
        self.assertEqual(terminal['door_station_id'], 2)
        self.assertIsNone(terminal['target'])
