import json
import unittest
import urllib.request
from unittest.mock import patch
import app
import test_safety_http030 as base
from test_v0312c import long_route,Queue


class HTTP0312d(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_weather_reply_and_driving_are_available_before_prediction_starts(self):
        loaded=self.post('load',dict(route=long_route()));g=app.GAME;q=Queue();clock=[100.]
        baseline=[s['scheduled_arrival'] for s in g.route.stations]
        with patch('runtime_planning.time.monotonic',side_effect=lambda:clock[0]),patch('runtime_planning._executor',q):
            s=self.post('environment',dict(session_id=loaded['state']['session_id'],action='weather',weather='heavy_rain'))
            self.assertEqual(s['environment']['weather'],'heavy_rain');self.assertTrue(s['prediction_updating']);self.assertEqual(len(q.jobs),0)
            driven=self.post('command',dict(command='pause'));self.assertFalse(driven['paused'])
            with urllib.request.urlopen(self.url+'/api/state') as response:pending=json.load(response)
            self.assertTrue(pending['prediction_updating']);self.assertEqual(len(q.jobs),0)
            clock[0]=101.01
            with urllib.request.urlopen(self.url+'/api/state') as response:json.load(response)
            self.assertEqual(len(q.jobs),1);q.finish()
            with urllib.request.urlopen(self.url+'/api/state') as response:done=json.load(response)
        self.assertFalse(done['prediction_updating'])
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],baseline)

    def test_classic_and_simple_keep_the_same_prediction_and_scoring_data(self):
        self.post('load',dict(route=long_route()));g=app.GAME
        g.incidents._shift_schedule(90,0)
        original=[s['scheduled_arrival'] for s in g.route.stations];predicted=[s['predicted_arrival'] for s in g.route.stations]
        session=g.journal.session_id
        for mode in ('classic','simple'):
            result=self.post('mode',dict(mode=mode))
            self.assertEqual(result['game_mode'],mode);self.assertEqual(result['session_id'],session)
            self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],original)
            self.assertEqual([s['predicted_arrival'] for s in g.route.stations],predicted)
            self.assertEqual(result['results'],[])


if __name__=='__main__':unittest.main()
