"""HTTP admission and locatable junction diagnostics must agree."""
import json
import unittest
import urllib.error

import app
import test_safety_http030 as base
from test_v0302a import route, joins, SEAM


class HTTP0302a(unittest.TestCase):
    setUp = base.SafetyHTTP030.setUp
    tearDown = base.SafetyHTTP030.tearDown
    post = base.SafetyHTTP030.post

    def test_check_reports_tolerated_millimetre_joins_without_replacing_game(self):
        current=app.GAME
        result=self.post('check-route',dict(route=route(),train='metro'))
        self.assertTrue(result['ok']);self.assertEqual(len(joins(result)),2)
        self.assertAlmostEqual(joins(result)[0]['s'],SEAM)
        self.assertEqual(joins(result)[0]['segment_index'],1)
        self.assertIs(app.GAME,current)

    def test_both_directions_load_and_schedule_without_changing_saved_heights(self):
        for direction in ('forward','backward'):
            d=route()
            loaded=self.post('load',dict(route=d,direction=direction,train='metro'))
            self.assertEqual(loaded['state']['service_direction'],direction)
            self.assertEqual(loaded['route']['segments'],d['segments'])
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            schedule=self.post('schedule',dict(route=d,direction=direction,train='metro',recompute=True))
            self.assertTrue(schedule['legs'])

    def test_large_junction_gap_has_location_and_still_blocks_trial(self):
        d=route(.06);current=app.GAME
        result=self.post('check-route',dict(route=d))
        self.assertFalse(result['ok']);self.assertEqual(joins(result)[0]['severity'],'error')
        for endpoint in ('load','schedule'):
            with self.assertRaises(urllib.error.HTTPError) as caught:self.post(endpoint,dict(route=d,direction='backward'))
            self.assertEqual(caught.exception.code,400)
            self.assertIn('高度不連續',json.load(caught.exception)['error'])
            self.assertIs(app.GAME,current)


if __name__=='__main__':unittest.main()
