import copy
import json
from pathlib import Path
import unittest

from engine import create_game
from station_scenery import validate_station_scene


class StationGradeTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'routes' / 'example/station_structures_demo.json'
        self.data = json.loads(path.read_text(encoding='utf8'))
        self.station = self.data['stations'][1]
        # Flat base alignment isolates the station's physical contribution.
        self.data['segments'] = [dict(length=3600, mode='ground')]

    def test_unpowered_train_loses_speed_uphill_and_gains_downhill(self):
        flat = copy.deepcopy(self.data)
        flat['stations'][1]['station_scene']['main_track']['level_m'] = 0
        for direction in ('forward','backward'):
            game = create_game(self.data,'metro','classic',direction)
            control = create_game(flat,'metro','classic',direction)
            profile = game.route.station_grades
            center = self.station['center'] if direction=='forward' else game.route.length-self.station['center']
            for s,sign in [(center-150,1),(center+240,-1)]:
                self.assertGreater(sign*game.route.grade_between(s-.5,s+.5),0)
                for g in (game,control):
                    g.s,g.v,g.paused,g.notch = s,12,False,0
                    g.tick(.01)
                self.assertLess(sign*(game.v-control.v),0)
            self.assertEqual(profile.level(center),3)
            self.assertAlmostEqual(game.state()['point']['rail_z'],profile.level(game.s))
        self.assertNotIn('resolved_tracks', self.station['station_scene'])

    def test_both_lengths_are_optional_and_validation_rejects_bad_values(self):
        cfg = self.station['station_scene']
        for key in ('start_transition_m','end_transition_m'):
            bad = copy.deepcopy(cfg)
            bad['mainline_connections'][key] = -2
            with self.assertRaises(ValueError):
                validate_station_scene(bad)
        old=copy.deepcopy(cfg)
        old['mainline_connections']={'enabled':True,'transition_m':300}
        links=validate_station_scene(old)['mainline_connections']
        self.assertNotIn('end_transition_m',links)
        self.assertEqual(links['transition_m'],300)
