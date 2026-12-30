import copy
import csv
import io
import json
import unittest
import urllib.request
import urllib.error
import app
import test_safety_http030 as base
from test_v031 import route,stop_at
from test_v0312 import ranges,sheltered


class HTTP0312(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_range_roundtrip_actual_exchange_and_invalid_load_atomicity(self):
        d=route();d['environment']['passengers']['ranges']=ranges(12.34,12.34,'percent')
        loaded=self.post('load',dict(route=d));self.assertEqual(loaded['route']['version'],'0.4.2.1')
        self.assertEqual(loaded['route']['environment']['passengers']['ranges']['normal']['boarding']['min'],12.34)
        g=app.GAME;stop_at(g);s=self.post('command',dict(command='doors'))
        self.assertEqual(s['environment']['last_exchange']['boarded'],round(990*.1234))
        before=copy.deepcopy(g.route.data);bad=copy.deepcopy(d)
        bad['environment']['passengers']['ranges']['normal']['boarding']['max']=1
        with self.assertRaises(urllib.error.HTTPError):self.post('load',dict(route=bad))
        self.assertIs(app.GAME,g);self.assertEqual(g.route.data,before)

    def test_weather_checker_and_shelter_state_use_same_physics(self):
        d=route('heavy_rain',mode='fixed',load=200);d['environment']['adhesion']='low';d['terrain']=[[0,400],[8000,0]]
        checked=self.post('check-route',dict(route=d))
        self.assertFalse(checked['ok']);self.assertTrue(any(x.get('weather')=='heavy_rain' for x in checked['issues']))
        self.post('load',dict(route=sheltered()))
        g=app.GAME;g.s=4000;g.environment.apply_position()
        with urllib.request.urlopen(self.url+'/api/state') as response:state=json.load(response)
        self.assertTrue(state['environment']['sheltered']);self.assertEqual(state['environment']['visibility_m'],5000)
        self.assertNotIn('_dynamics_plan',state['train'])

    def test_csv_keeps_three_times_and_original_based_lateness(self):
        self.post('load',dict(route=route()));g=app.GAME;original=g.route.stations[0]['arrival']
        g.incidents._shift_schedule(120,0);stop_at(g);g.t=original+120;g.stop_arrival=g.t
        s=self.post('command',dict(command='doors'))
        self.assertEqual(s['results'][0]['time_delta'],120);self.assertFalse(s['results'][0]['ontime'])
        with urllib.request.urlopen(self.url+'/api/results') as response:rows=list(csv.DictReader(io.StringIO(response.read().decode('utf-8-sig'))))
        self.assertEqual(float(rows[0]['scheduled_arrival']),original)
        self.assertEqual(float(rows[0]['predicted_arrival']),original+120)
        self.assertEqual(float(rows[0]['actual_arrival']),original+120)


if __name__=='__main__':unittest.main()
