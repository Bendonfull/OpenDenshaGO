"""Real HTTP checks for read-only inspection and failed-load isolation."""
import copy
import json
import unittest
import urllib.error

import app
import test_safety_http030 as base
from engine import TRAINS
from test_v0302 import route, grades


class HTTP0302(unittest.TestCase):
    setUp = base.SafetyHTTP030.setUp
    tearDown = base.SafetyHTTP030.tearDown
    post = base.SafetyHTTP030.post

    def test_check_route_reports_location_without_changing_active_game(self):
        current = app.GAME
        before = copy.deepcopy(current.route.data)
        result = self.post('check-route', dict(route=route(), train='metro'))
        self.assertFalse(result['ok'])
        self.assertEqual(grades(result)[0]['segment_index'], 0)
        self.assertIn('里程', grades(result)[0]['message'])
        self.assertEqual(result['stats']['grade_directions'], ['forward', 'backward'])
        self.assertIs(app.GAME, current)
        self.assertEqual(current.route.data, before)

    def test_failed_load_and_schedule_show_same_detail_and_keep_active_game(self):
        current = app.GAME
        expected = grades(self.post('check-route', dict(route=route())))[0]['message']
        for endpoint in ('load', 'schedule'):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    self.post(endpoint, dict(route=route(), train='metro'))
                self.assertEqual(caught.exception.code, 400)
                self.assertEqual(json.load(caught.exception)['error'], expected)
                self.assertIs(app.GAME, current)

    def test_rechecking_after_fix_or_changing_train_uses_current_values(self):
        d = route()
        d['terrain'] = [[0, 150], [1000, 150], [3000, 0], [4000, 0]]
        weak = min(TRAINS, key=lambda k: TRAINS[k]['brake'])
        strong = max(TRAINS, key=lambda k: TRAINS[k]['brake'])
        self.assertFalse(self.post('check-route', dict(route=d, train=weak))['ok'])
        self.assertTrue(self.post('check-route', dict(route=d, train=strong))['ok'])
        d['terrain'] = [[0, 0], [4000, 0]]
        self.assertTrue(self.post('check-route', dict(route=d, train=weak))['ok'])


if __name__ == '__main__':
    unittest.main()
