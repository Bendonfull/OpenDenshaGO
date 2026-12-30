"""Station rail identities, direction-specific doors and route compatibility."""
import copy
import json
import unittest
from test_v032 import example
from engine import create_game
from station_scenery import validate_station_scene, stopping_side


def layout():
    return dict(type='island', style='canopy',
                platforms=[dict(id='P1', offset_m=5.4, width_m=5.4)],
                tracks=[dict(id='T1', offset_m=10.8, level_m=0)],
                main_track=dict(offset_m=0, level_m=0),
                stopping_tracks=dict(forward=['T0', 'T1'], backward=['T0', 'T1']),
                active_tracks=dict(forward='T0', backward='T1'))


class StationRail0321(unittest.TestCase):
    def test_directional_adjacency_and_multi_select_roundtrip(self):
        cfg=validate_station_scene(json.loads(json.dumps(layout())))
        self.assertEqual(cfg['stopping_tracks']['forward'], ['T0','T1'])
        self.assertEqual(stopping_side(cfg, 'forward'), 'right')
        self.assertEqual(stopping_side(cfg, 'backward'), 'right')
        cfg['active_tracks']['backward']='T0'
        self.assertEqual(stopping_side(cfg, 'backward'), 'left')

    def test_doors_use_selected_rail_in_forward_reverse_and_origin(self):
        data=example()
        for st in data['stations']+[data['start_station']]:
            st['station_scene']=layout()
            st['platform_side_forward']='left'  # Stale legacy value is reconciled.
        for direction in ['forward','backward']:
            g=create_game(data, direction=direction)
            for st in g.state()['service_stations']:
                self.assertEqual(st['platform_side'], 'right')
                self.assertEqual(st['station_scene']['active_tracks']['backward'], 'T1')

    def test_both_sides(self):
        cfg=layout()
        cfg['platforms'].append(dict(id='P2',offset_m=-5.4,width_m=5.4))
        self.assertEqual(stopping_side(validate_station_scene(cfg),'forward'),'both')

    def test_upper_floor_selection(self):
        cfg=layout();cfg['platforms']=[dict(id='P1',offset_m=5.4,width_m=5.4,level_m=6)]
        cfg['tracks']=[dict(id='T1',offset_m=0,level_m=6)]
        cfg['active_tracks']['forward']='T1'
        normalized=validate_station_scene(cfg)
        self.assertEqual(stopping_side(normalized,'forward'),'right')
        normalized['active_tracks']['forward']='T0'
        self.assertIsNone(stopping_side(normalized,'forward'))

    def test_invalid_identity_selections_and_geometry_rejected(self):
        mutations=[lambda c:c['tracks'][0].update(id='T0'),
                   lambda c:c['stopping_tracks'].update(forward=[]),
                   lambda c:c['stopping_tracks'].update(forward=['T9']),
                   lambda c:c['stopping_tracks'].update(forward=['T0','T0']),
                   lambda c:c['active_tracks'].update(forward='T9'),
                   lambda c:c['active_tracks'].update(forward=[]),
                   lambda c:c['tracks'][0].update(offset_m=5.4),
                   lambda c:c['main_track'].update(offset_m=float('nan'))]
        for fn in mutations:
            with self.subTest(fn=fn):
                cfg=layout();fn(cfg)
                with self.assertRaises(ValueError):validate_station_scene(cfg)

    def test_main_track_moved_with_platform(self):
        cfg=layout();cfg['main_track']['offset_m']=-10
        cfg['platforms'][0]['offset_m']=-4.6;cfg['tracks'][0]['offset_m']=.8
        self.assertEqual(stopping_side(validate_station_scene(cfg),'forward'),'right')

    def test_no_neighbour_keeps_manual_side(self):
        cfg=layout();cfg['platforms'][0]['offset_m']=30
        data=example();data['stations'][0].update(station_scene=cfg,platform_side_forward='both')
        self.assertEqual(create_game(data).route.stations[0]['platform_side'],'both')

    def test_paused_link_retains_candidates_and_manual_door_side(self):
        cfg=layout();cfg['link_sides']=False
        data=example();data['stations'][0].update(station_scene=cfg,platform_side_forward='both')
        station=create_game(data).route.stations[0]
        self.assertEqual(station['platform_side'],'both')
        self.assertEqual(station['station_scene']['stopping_tracks']['forward'],['T0','T1'])

    def test_driving_physics_and_stop_chainage_unchanged(self):
        plain=example();decorated=copy.deepcopy(plain);decorated['stations'][0]['station_scene']=layout()
        a,b=create_game(plain),create_game(decorated)
        for g in (a,b):g.paused=False;g.notch=5
        for _ in range(100):a.tick(.01);b.tick(.01)
        self.assertEqual(a.s,b.s);self.assertEqual(a.v,b.v)
        self.assertEqual(a.route.stations[0]['center'],b.route.stations[0]['center'])

if __name__=='__main__':unittest.main()
