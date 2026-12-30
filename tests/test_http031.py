import copy
import json
import unittest
import urllib.request
import urllib.error
import app
import test_safety_http030 as base
from test_v031 import route


class HTTP031(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_load_state_schedule_and_resources(self):
        loaded=self.post('load',dict(route=route('heavy_rain'),train='metro'))
        self.assertEqual(loaded['route']['version'],'0.4.2.1')
        self.assertEqual(loaded['state']['environment']['weather'],'heavy_rain')
        self.assertIn('empty_mass_t',loaded['trains']['metro'])
        plan=self.post('schedule',dict(route=route(),recompute=True))
        self.assertTrue(plan['environment_aware']);self.assertIsNotNone(plan['legs'][0]['passengers_after'])
        for path in ('/environment.js','/index.html','/style.css'):
            with urllib.request.urlopen(self.url+path) as response:self.assertEqual(response.status,200)

    def test_live_weather_keeps_session_saved_route_and_eb(self):
        self.post('load',dict(route=route(system='ATP')))
        game=app.GAME;before=copy.deepcopy(game.route.data);game.safety._emergency('測試')
        state=self.post('environment',dict(session_id=game.journal.session_id,action='weather',weather='heavy_rain'))
        self.assertEqual(state['session_id'],game.journal.session_id)
        self.assertTrue(state['safety_emergency']);self.assertEqual(state['environment']['weather'],'heavy_rain')
        self.assertEqual(game.route.data,before)

    def test_invalid_or_stale_environment_request_never_changes_state(self):
        self.post('load',dict(route=route(mode='manual')));g=app.GAME
        for patch in [dict(session_id='stale',action='weather',weather='fog'),dict(session_id=g.journal.session_id,action='weather',weather='snow'),dict(session_id=g.journal.session_id,action='passengers',passengers=99999)]:
            with self.assertRaises(urllib.error.HTTPError) as exc:self.post('environment',patch)
            self.assertEqual(exc.exception.code,400)
        self.assertEqual(g.environment.weather,'clear');self.assertEqual(g.environment.passengers,990)

    def test_manual_load_at_origin_and_invalid_load_preserves_game(self):
        loaded=self.post('load',dict(route=route(mode='manual')));sid=loaded['state']['session_id']
        state=self.post('environment',dict(session_id=sid,action='passengers',passengers=0))
        self.assertEqual(state['environment']['passengers'],0)
        game=app.GAME;bad=route();bad['environment']['vehicle_overrides']={'metro':dict(max_passengers=10)}
        with self.assertRaises(urllib.error.HTTPError):self.post('load',dict(route=bad))
        self.assertIs(app.GAME,game);self.assertEqual(game.environment.passengers,0)

    def test_preview_and_check_are_isolated_in_both_directions(self):
        current=app.GAME
        for direction in ('forward','backward'):
            result=self.post('safety-preview',dict(route=route('heavy_rain',system='ATC'),direction=direction,speed=60))
            self.assertEqual(result['safety']['system'],'ATC')
            self.assertTrue(self.post('check-route',dict(route=route('heavy_rain'),train='metro'))['ok'])
        self.assertIs(app.GAME,current)


if __name__=='__main__':unittest.main()
