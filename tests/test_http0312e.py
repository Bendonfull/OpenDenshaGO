import copy
import json
import unittest
import urllib.request
import urllib.error
import app
import test_safety_http030 as base
from test_v0312e import route
from operational_events import KINDS


class HTTP0312e(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_random_slow_notice_is_private_then_reachable_without_immediate_eb(self):
        d=route();d['event_definitions']=[]
        d['operational_events']=dict(random_enabled=True,probability_percent=100,speed_kmh=60,
            types={k:dict(enabled=k=='temporary_limit') for k in KINDS})
        loaded=self.post('load',dict(route=d,train='hsr'))
        self.assertEqual(loaded['route']['version'],'0.4.2.1');self.assertEqual(loaded['state']['operational_events']['events'],[])
        g=app.GAME;canonical=copy.deepcopy(g.route.data);rng=g.incidents.rng.getstate();e=g.incidents.records[0]
        g.s=e['trigger']['s'];g.v=300/3.6;g.t=1;g.paused=False
        result=self.post('command',dict(command='coast'));g.safety.step()
        notice=result['operational_events']['active'][0]
        self.assertGreater(notice['distance_to_target_m'],1500);self.assertEqual(notice['target_speed_kmh'],60)
        self.assertEqual(notice['recommended_brake'],'B7～B8');self.assertEqual(notice['reaction_seconds'],3)
        self.assertFalse(g.safety.emergency);self.assertEqual(g.route.data,canonical);self.assertEqual(g.incidents.rng.getstate(),rng)

    def test_late_fixed_notice_does_not_apply_an_unavoidable_speed_drop(self):
        d=route();d['event_definitions'][0].update(start_s=5100,end_s=5600,trigger=dict(type='time',seconds=1),announce_m=30000)
        self.post('load',dict(route=d,train='hsr'));g=app.GAME;g.s=5000;g.v=300/3.6;g.t=1;g.paused=False
        result=self.post('command',dict(command='coast'));g.safety.step()
        self.assertEqual(result['operational_events']['events'][0]['status'],'skipped')
        self.assertEqual(result['limit'],300);self.assertFalse(g.safety.emergency);self.assertEqual(result['incident_score'],0)
        self.assertIn('未扣分',result['message'])

    def test_reaction_setting_roundtrip_and_invalid_load_are_atomic(self):
        d=route();d['event_definitions'][0]['reaction_seconds']=4.5
        loaded=self.post('load',dict(route=d,train='hsr'));g=app.GAME
        self.assertEqual(loaded['route']['event_definitions'][0]['reaction_seconds'],4.5)
        bad=copy.deepcopy(d);bad['event_definitions'][0]['reaction_seconds']=31
        with self.assertRaises(urllib.error.HTTPError):self.post('load',dict(route=bad,train='hsr'))
        self.assertIs(app.GAME,g)


if __name__=='__main__':unittest.main()
