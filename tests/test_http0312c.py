import copy
import json
import unittest
import urllib.request
import urllib.error
from unittest.mock import patch
import app
import test_safety_http030 as base
from test_v031 import route
from test_v0312c import initial,long_route,Queue


class HTTP0312c(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_initial_range_roundtrip_and_invalid_load_remains_atomic(self):
        d=route();d['environment']['passengers']['initial']=initial(unit='percent',min=12.34,max=56.78)
        result=self.post('load',dict(route=d));g=app.GAME
        self.assertEqual(result['route']['version'],'0.4.2.1')
        self.assertEqual(result['route']['environment']['passengers']['initial'],d['environment']['passengers']['initial'])
        self.assertGreaterEqual(result['state']['environment']['passengers'],round(990*.1234))
        self.assertLessEqual(result['state']['environment']['passengers'],round(990*.5678))
        bad=copy.deepcopy(d);bad['environment']['passengers']['initial']['max']=1
        with self.assertRaises(urllib.error.HTTPError):self.post('load',dict(route=bad))
        self.assertIs(app.GAME,g)

    def test_disabled_passengers_are_zero_in_every_response_and_reject_manual_changes(self):
        d=route(mode='manual');d['environment']['passengers'].update(enabled=False,initial=initial('fixed',value=300))
        s=self.post('load',dict(route=d))['state'];session=s['session_id']
        self.assertEqual(s['environment']['passengers'],0)
        s=self.post('environment',dict(session_id=session,action='weather',weather='heavy_rain'))
        self.assertEqual(s['environment']['passengers'],0);self.assertEqual(s['environment']['load_percent'],0)
        with self.assertRaises(urllib.error.HTTPError):self.post('environment',dict(session_id=session,action='passengers',passengers=300))
        with urllib.request.urlopen(self.url+'/api/state') as response:s=json.load(response)
        self.assertFalse(s['environment']['passengers_enabled']);self.assertEqual(s['environment']['passengers'],0)

    def test_weather_response_does_not_wait_for_long_prediction_job(self):
        result=self.post('load',dict(route=long_route()));q=Queue();g=app.GAME
        scheduled=[s['scheduled_arrival'] for s in g.route.stations]
        with patch('runtime_planning.DEFER_SECONDS',0),patch('runtime_planning._executor',q):
            s=self.post('environment',dict(session_id=result['state']['session_id'],action='weather',weather='heavy_rain'))
            self.assertTrue(s['prediction_updating']);self.assertEqual(s['environment']['weather'],'heavy_rain')
            with urllib.request.urlopen(self.url+'/api/state',timeout=2) as response:pending=json.load(response)
            self.assertTrue(pending['prediction_updating'])
            q.finish()
            with urllib.request.urlopen(self.url+'/api/state') as response:done=json.load(response)
        self.assertFalse(done['prediction_updating'])
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],scheduled)


if __name__=='__main__':unittest.main()
