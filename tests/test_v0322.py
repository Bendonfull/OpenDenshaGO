"""Along-route track configuration, directional identities and crossover validation."""
import copy
import unittest
from engine import create_game, Route, TRAINS
from track_layout import TrackNetwork, settings
from engine import split_route
from test_v032 import example


def network_route():
    data = example()
    data['segments'] = [dict(length=3000, radius=0, mode='ground'),
                        dict(length=3000, radius=0, mode='ground')]
    data['track_layout'] = dict(count=4, spacing_m=4.5, forward_track='L2',
                                backward_track='L3', auto_station_crossovers=True, transition_m=120)
    data['track_crossovers'] = [dict(id='X1', s=1000, length_m=80, from_track='L1', to_track='L3', double=True)]
    return data


class Mainline0322(unittest.TestCase):
    def test_old_route_stays_single_and_does_not_acquire_metadata(self):
        data = example();original = copy.deepcopy(data)
        game = create_game(data)
        self.assertFalse(game.state()['mainline']['enabled'])
        self.assertEqual(game.state()['mainline']['active_track'], 'L1')
        self.assertEqual(data, original)
        self.assertNotIn('track_layout', game.route.data)

    def test_one_through_64_tracks_with_two_directional_mains(self):
        for count in (1, 2, 3, 4, 8, 64):
            data = network_route();data['track_layout'].update(count=count, forward_track='L1', backward_track=f'L{count}')
            data['track_crossovers'] = []
            model = TrackNetwork(data)
            self.assertEqual(model.at(100)['count'], count)
            self.assertEqual(model.at(100, 'backward')['active_track'], f'L{count}')

    def test_segment_overrides_and_inherited_main_clamping(self):
        data = network_route();data['segments'][1]['track_layout'] = dict(count=2)
        model = TrackNetwork(data)
        self.assertEqual(model.at(2999)['count'], 4)
        self.assertEqual(model.at(3000)['count'], 2)
        self.assertEqual(model.at(3000)['backward_track'], 'L2')
        # At a reverse boundary choose the entering reverse segment.
        self.assertEqual(model.at(3000, 'backward')['count'], 4)
        self.assertEqual(model.at(2999, 'backward')['count'], 2)

    def test_forward_reverse_game_state_and_json_identity(self):
        data = network_route();original = copy.deepcopy(data)
        for direction, expected in [('forward', 'L2'), ('backward', 'L3')]:
            game = create_game(data, direction=direction)
            self.assertEqual(game.state()['mainline']['active_track'], expected)
            self.assertEqual(game.route.data['track_crossovers'], original['track_crossovers'])
        self.assertEqual(data, original)

    def test_crossover_fields_survive_split_and_track_override_is_copied(self):
        data = network_route();data['segments'][0]['track_layout'] = dict(count=3, forward_track='L2', backward_track='L3')
        result = split_route(data, 1500)['route']
        self.assertEqual(result['segments'][0]['track_layout'], result['segments'][1]['track_layout'])
        self.assertEqual(result['track_crossovers'], data['track_crossovers'])
        Route(result, editing=True)

    def test_invalid_settings_and_references_rejected(self):
        for key, value in [('count', 0), ('count', 65), ('count', 2.5), ('count', True),
                           ('spacing_m', float('nan')), ('spacing_m', 2), ('transition_m', 0),
                           ('forward_track', 'L5'), ('backward_track', 'T1'), ('auto_station_crossovers', 1)]:
            data = network_route();data['track_layout'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                create_game(data)

    def test_invalid_crossovers_rejected_without_mutating_input(self):
        for key, value in [('s', -1), ('s', 5980), ('s', 2150), ('length_m', 5),
                           ('length_m', float('inf')), ('from_track', 'L5'), ('to_track', 'L1'), ('double', 1)]:
            data = network_route();data['track_crossovers'][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                create_game(data)
        data = network_route();data['track_crossovers'] *= 2
        with self.assertRaisesRegex(ValueError, 'ID'):create_game(data)

    def test_auto_platform_clearance_uses_actual_selected_train(self):
        data = network_route();data['stations'][0]['platform'] = None
        train = max(TRAINS, key=lambda key: TRAINS[key]['length'])
        actual_length = TRAINS[train]['length']+40
        data['track_crossovers'][0].update(s=2200-actual_length/2-10, length_m=20)
        TrackNetwork(data)  # No overlap with the fallback 160 m preview platform.
        with self.assertRaisesRegex(ValueError, '實際月台範圍'):
            create_game(data, train)

    def test_crossover_must_exist_across_every_spanned_segment(self):
        data = network_route();data['segments'][1]['track_layout'] = dict(count=2)
        data['track_crossovers'][0].update(s=2980, length_m=80, to_track='L3')
        with self.assertRaisesRegex(ValueError, '軌道數量'):create_game(data)


if __name__ == '__main__':unittest.main()
