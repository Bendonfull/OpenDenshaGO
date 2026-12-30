"""Editable derived crossovers: persistence, validation and chainage transforms."""
import copy
import unittest
from engine import create_game
from route_objects import remap_objects
from station_scenery import validate_station_scene
import test_v0322a as fixtures


def route():
    data = fixtures.Endpoints0322a().route()
    data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides'] = {
        'start:L1:L2': dict(disabled=False, s=1650, length_m=220, from_track='L1', to_track='L2', double=True),
        'end:L1:L2': dict(disabled=True)}
    return data


class AutomaticCrossovers0322b(unittest.TestCase):
    def test_roundtrip_and_reverse_preserve_canonical_overrides(self):
        data = route();before = copy.deepcopy(data)
        for direction in ('forward', 'backward'):
            game = create_game(data, direction=direction)
            scene = next(st for st in game.state()['service_stations'] if st['name']=='第一站')['station_scene']
            self.assertEqual(scene['mainline_connections']['crossover_overrides'], data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides'])
            self.assertEqual(game.route.data['stations'][0]['station_scene'], data['stations'][0]['station_scene'])
        self.assertEqual(data, before)

    def test_deleted_markers_are_minimal_and_stable(self):
        cfg=route()['stations'][0]['station_scene']
        cfg['mainline_connections']['crossover_overrides']['start:L1:L2']=dict(disabled=True,s=-100,untrusted='ignored')
        normalized=validate_station_scene(cfg)
        self.assertEqual(normalized['mainline_connections']['crossover_overrides']['start:L1:L2'],dict(disabled=True))

    def test_invalid_shapes_and_nonfinite_values_are_rejected(self):
        for override in [[], {'bad':dict(disabled=True)}, {'start:L1:L2':{}}, {'start:L1:L2':dict(disabled=1)}]:
            cfg=route()['stations'][0]['station_scene'];cfg['mainline_connections']['crossover_overrides']=override
            with self.subTest(override=override),self.assertRaises(ValueError):validate_station_scene(cfg)
        for key,value in [('s',float('nan')),('length_m',0),('from_track','L01'),('to_track','L65'),('double','yes')]:
            cfg=route()['stations'][0]['station_scene'];cfg['mainline_connections']['crossover_overrides']['start:L1:L2'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate_station_scene(cfg)

    def test_platform_side_track_existence_and_route_limits(self):
        for updates in [dict(s=2150),dict(s=5900,length_m=200),dict(from_track='L3'),dict(to_track='L1')]:
            data=route();data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']['start:L1:L2'].update(updates)
            with self.subTest(updates=updates),self.assertRaises(ValueError):create_game(data)
        data=route();data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']['end:L1:L2']=dict(disabled=False,s=1600,length_m=200,from_track='L1',to_track='L2',double=False)
        with self.assertRaisesRegex(ValueError,'月台端之外'):create_game(data)

    def test_remap_preserves_deletions_and_maps_both_ends(self):
        data=route();remap_objects(data,lambda s:s*1.1+50)
        rows=data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']
        self.assertAlmostEqual(rows['start:L1:L2']['s'],1865)
        self.assertAlmostEqual(rows['start:L1:L2']['length_m'],242)
        self.assertEqual(rows['end:L1:L2'],dict(disabled=True))

    def test_automatic_platform_clearance_uses_actual_vehicle(self):
        data=route();st=data['stations'][0];st['platform']=None
        st['station_scene']['mainline_connections']['crossover_overrides']['start:L1:L2'].update(s=1900,length_m=200)
        # Default 160 m body is clear, but the selected long train's real deck is not.
        with self.assertRaisesRegex(ValueError,'月台'):create_game(data,train='n700s')


if __name__=='__main__':unittest.main()
