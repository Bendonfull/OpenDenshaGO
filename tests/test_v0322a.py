"""Per-platform-rail endpoints, shared origin and vehicle recommendation contracts."""
import copy
import unittest
from engine import create_game, TRAINS
from station_scenery import validate_station_scene
from connection_guidance import recommend
from track_layout import TrackNetwork
from test_v032 import example


def centered_layout():
    return dict(type='island', style='canopy', main_track=dict(offset_m=-5.4, level_m=0),
                platforms=[dict(id='P1', offset_m=0, width_m=5.4)],
                tracks=[dict(id='T1', offset_m=5.4, level_m=0)],
                stopping_tracks=dict(forward=['T0'], backward=['T1']),
                active_tracks=dict(forward='T0', backward='T1'),
                mainline_connections=dict(enabled=True, transition_m=300, start_track='T0', end_track='T0',
                    branch_tracks=[], track_links=dict(T0=dict(start='L1', end='L2'), T1=dict(start='L2', end='L1'))))


class Endpoints0322a(unittest.TestCase):
    def route(self):
        data = example();data['track_layout'] = dict(count=2, forward_track='L1', backward_track='L2')
        data['stations'][0]['station_scene'] = centered_layout()
        return data

    def test_each_track_keeps_independent_ends_in_both_directions(self):
        data = self.route();before = copy.deepcopy(data)
        for direction in ['forward', 'backward']:
            game = create_game(data, direction=direction)
            st = next(s for s in game.state()['service_stations'] if s['name'] == '第一站')
            links = st['station_scene']['mainline_connections']['track_links']
            self.assertEqual(links['T0'], dict(start='L1', end='L2'))
            self.assertEqual(links['T1'], dict(start='L2', end='L1'))
        self.assertEqual(data, before)

    def test_empty_mapping_enables_auto_links_on_legacy_single_track(self):
        data=self.route();del data['track_layout']
        data['stations'][0]['station_scene']['mainline_connections']['track_links']={}
        game=create_game(data)
        self.assertTrue(game.state()['mainline']['enabled'])
        self.assertEqual(game.route.stations[0]['station_scene']['mainline_connections']['track_links']['T0']['start'],'auto')

    def test_missing_rows_default_to_auto(self):
        cfg = centered_layout();del cfg['mainline_connections']['track_links']['T1']
        self.assertEqual(validate_station_scene(cfg)['mainline_connections']['track_links']['T1'], dict(start='auto', end='auto'))

    def test_bad_platform_or_mainline_references_are_rejected(self):
        for track, value in [('missing', dict(start='L1', end='L2')), ('T0', []),
                             ('T0', dict(start='T1')), ('T0', dict(start='L0')),
                             ('T0', dict(start='L65')), ('T0', dict(start='L01'))]:
            cfg = centered_layout();cfg['mainline_connections']['track_links'][track] = value
            with self.subTest(track=track, value=value), self.assertRaises(ValueError):validate_station_scene(cfg)
        data = self.route();data['stations'][0]['station_scene']['mainline_connections']['track_links']['T1']['end'] = 'L3'
        with self.assertRaisesRegex(ValueError, '不存在'):create_game(data)

    def test_reference_vehicle_and_speed_validation(self):
        for cfg in [[], dict(train_id='missing'), dict(train_id=[]), dict(speed_kmh=0), dict(speed_kmh=float('nan'))]:
            data = self.route();data['connection_guidance'] = cfg
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):create_game(data)
        data = self.route();data['connection_guidance'] = dict(train_id='n700s', speed_kmh=80)
        self.assertEqual(create_game(data).route.data['connection_guidance'], data['connection_guidance'])

    def test_vehicle_length_and_speed_change_recommendation(self):
        self.assertEqual(recommend(TRAINS['metro'], 4.5, 0, 80)['length_m'], 210)
        self.assertEqual(recommend(TRAINS['n700s'], 4.5, 0, 80)['length_m'], 430)
        self.assertGreater(recommend(TRAINS['n700s'], 4.5, 0, 300)['length_m'], 430)
        self.assertGreater(recommend(TRAINS['metro'], 4.5, 6, 80)['length_m'], 210)
        self.assertEqual(recommend(TRAINS['metro'], 4.5, 0, 200)['speed_kmh'], 80)

    def test_extended_lengths_accept_recommendations_over_2000_meters(self):
        cfg = centered_layout();cfg['mainline_connections']['transition_m'] = 3000
        self.assertEqual(validate_station_scene(cfg)['mainline_connections']['transition_m'], 3000)
        cfg['mainline_connections']['transition_m'] = 10001
        with self.assertRaises(ValueError):validate_station_scene(cfg)
        data=dict(segments=[dict(length=20000)], track_layout=dict(count=2), stations=[],
                  track_crossovers=[dict(id='X',s=7000,length_m=3000,from_track='L1',to_track='L2')])
        self.assertEqual(TrackNetwork(data).crossovers[0]['length_m'],3000)
        data['track_crossovers'][0]['length_m']=10001
        with self.assertRaises(ValueError):TrackNetwork(data)


if __name__ == '__main__':unittest.main()
