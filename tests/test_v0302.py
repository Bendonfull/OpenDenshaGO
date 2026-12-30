"""Route inspection must catch the grades rejected by timetable calculation."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import TRAINS, automatic_schedule, create_game
from route_objects import inspect_route


def route():
    return dict(name='坡度檢查測試', terrain=[[0, 400], [1000, 400], [3000, 0], [4000, 0]],
                segments=[dict(id='grade_segment', length=4000, radius=0, mode='ground')],
                start_station=dict(id='origin', name='起站', center=300),
                stations=[dict(id='terminal', name='終點', center=3500, arrival=300, dwell=20)])


def grades(result):
    return [i for i in result['issues'] if i.get('code') == 'downhill_brake_capacity']


class GradeInspection0302(unittest.TestCase):
    def test_long_downhill_is_reported_before_schedule(self):
        d = route()
        with self.assertRaisesRegex(ValueError, '下坡超過常用制動能力'):
            automatic_schedule(d)
        result = inspect_route(d, 'metro')
        self.assertFalse(result['ok'])
        issue = grades(result)[0]
        self.assertEqual(issue['segment_id'], 'grade_segment')
        self.assertEqual(issue['direction'], 'forward')
        self.assertAlmostEqual(issue['grade_percent'], -20)
        self.assertIn('第 1 段', issue['message'])
        self.assertIn('里程', issue['message'])

    def test_hidden_short_terrain_spike_cannot_average_away(self):
        d = route()
        d['terrain'] = [[0, 0], [1101, 0], [1101.1, -1], [1101.2, 0], [4000, 0]]
        result = inspect_route(d)
        self.assertFalse(result['ok'])
        self.assertEqual({i['direction'] for i in grades(result)}, {'forward', 'backward'})

    def test_absolute_height_points_checked_instead_of_endpoint_average(self):
        d = route()
        d['terrain'] = [[0, 0], [4000, 0]]
        d['segments'][0].update(mode='absolute', z_start=100, z_end=100,
                                height_points=[[0, 100], [.4, 100], [.400025, 99], [.40005, 100], [1, 100]])
        self.assertFalse(inspect_route(d)['ok'])

    def test_smooth_internal_gradient_extremum_is_checked(self):
        d = route()
        d['segments'][0].update(mode='smooth', z_start=0, z_end=0,
                                grade_start=.5, grade_end=.5)
        issue = next(i for i in grades(inspect_route(d)) if i['direction'] == 'forward')
        self.assertAlmostEqual(issue['grade_percent'], -25)
        self.assertAlmostEqual(issue['s'], 2000)

    def test_selected_train_changes_capacity(self):
        d = route()
        d['terrain'] = [[0, 150], [1000, 150], [3000, 0], [4000, 0]]
        weak = min(TRAINS, key=lambda key: TRAINS[key]['brake'])
        strong = max(TRAINS, key=lambda key: TRAINS[key]['brake'])
        self.assertFalse(inspect_route(d, weak)['ok'])
        self.assertTrue(inspect_route(d, strong)['ok'])

    def test_backward_downhill_uses_original_chainage(self):
        d = route()
        d['terrain'] = [[0, 0], [1000, 0], [3000, 400], [4000, 400]]
        issue, = grades(inspect_route(d))
        self.assertEqual(issue['direction'], 'backward')
        self.assertTrue(1000 <= issue['s'] <= 3000)
        del d['start_station']
        self.assertEqual(grades(inspect_route(d)), [])

    def test_long_but_gentle_grade_passes(self):
        d = route()
        d['terrain'] = [[0, 90], [1000, 90], [3000, 30], [4000, 30]]
        self.assertTrue(inspect_route(d)['ok'])
        self.assertTrue(automatic_schedule(d)['legs'])

    def test_all_relative_modes_follow_actual_terrain(self):
        for mode, offset in [('ground', 0), ('elevated', 10), ('underground', -10)]:
            with self.subTest(mode=mode):
                d = route()
                d['segments'][0].update(mode=mode, offset=offset)
                self.assertFalse(inspect_route(d)['ok'])

    def test_linear_absolute_and_transition_grades(self):
        for mode in ('absolute', 'transition'):
            with self.subTest(mode=mode):
                d = route()
                d['segments'][0].update(mode=mode, z_start=800, z_end=0)
                self.assertFalse(inspect_route(d)['ok'])

    def test_inspection_preserves_draft_and_reports_missing_timetable_too(self):
        d = route()
        d['stations'][0]['arrival'] = None
        before = copy.deepcopy(d)
        result = inspect_route(d)
        self.assertEqual(d, before)
        self.assertFalse(result['ok'])
        self.assertTrue(any('時刻' in i['message'] for i in result['issues']))

    def test_manual_timetable_and_safety_off_cannot_bypass_grade_check(self):
        d = route()
        d['safety'] = dict(system='off')
        with self.assertRaisesRegex(ValueError, '下坡超過常用制動能力.*第 1 段'):
            create_game(d)

    def test_schedule_reports_the_same_issue_location(self):
        with self.assertRaisesRegex(ValueError, '下坡超過常用制動能力.*第 1 段.*里程'):
            automatic_schedule(route())

    def test_inactive_route_tail_does_not_block_current_service(self):
        d = route()
        d['terrain'] = [[0, 0], [3700, 0], [4000, -100]]
        self.assertFalse(inspect_route(d)['ok'])
        self.assertIsNotNone(create_game(d))
        self.assertTrue(automatic_schedule(d)['legs'])

    def test_capacity_boundary_is_train_specific_without_fixed_percent_cutoff(self):
        for key, train in TRAINS.items():
            for delta, rejected in [(-1e-6, False), (1e-6, True)]:
                with self.subTest(train=key, delta=delta):
                    grade = (train['brake'] + .012) / 9.81 + delta
                    d = route()
                    d['terrain'] = [[0, 2000 * grade], [1000, 2000 * grade], [3000, 0], [4000, 0]]
                    self.assertEqual(bool(grades(inspect_route(d, key))), rejected)

    def test_reverse_load_and_timetable_agree_on_downhill(self):
        d = route()
        d['terrain'] = [[0, 0], [1000, 0], [3000, 400], [4000, 400]]
        for call in (create_game, automatic_schedule):
            with self.subTest(call=call.__name__):
                with self.assertRaisesRegex(ValueError, '下坡超過常用制動能力.*逆向'):
                    call(d, direction='backward')

    def test_stopping_before_steep_part_of_smooth_segment_is_allowed(self):
        d = route()
        d['segments'][0].update(mode='smooth', z_start=400, z_end=0)
        d['stations'][0]['center'] = 450
        self.assertFalse(inspect_route(d)['ok'])
        self.assertIsNotNone(create_game(d))

    def test_multiple_bad_segments_keep_their_own_ids_and_locations(self):
        d = route()
        d['segments'] = [dict(id='first', length=2000, radius=0, mode='absolute', z_start=800, z_end=400),
                         dict(id='second', length=2000, radius=0, mode='absolute', z_start=400, z_end=0)]
        issues = grades(inspect_route(d))
        self.assertEqual([i['segment_id'] for i in issues], ['first', 'second'])
        self.assertEqual([i['segment_index'] for i in issues], [0, 1])
        self.assertLess(issues[0]['s'], issues[1]['s'])


if __name__ == '__main__':
    unittest.main()
