import copy
import json
import unittest
import urllib.request

import app
from safety import SafetyController
from test_safety030 import run
import test_safety_http030 as base
from test_v0311 import fault_route


class HTTP0311(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def state(self):
        with urllib.request.urlopen(self.url+'/api/state') as response:return json.load(response)

    def test_http_countdown_recovery_eb_reset_and_resumption(self):
        loaded=self.post('load',dict(route=fault_route(),train='metro'))
        self.assertEqual(loaded['route']['version'],'0.4.2.1')
        g=app.GAME;g.s=1995;g.paused=False;g.notch=0;g.safety=SafetyController(g)
        g.tick(.01);g.safety._emergency('測試保安 EB');run(g,.5)
        state=self.state();event=state['operational_events']['active'][0]
        self.assertEqual(event['repair_signal_id'],'signal1')
        self.assertGreater(event['remaining_seconds'],1)
        self.assertEqual(state['wayside'][0]['aspect'],'off')
        run(g,1.6)
        state=self.state();self.assertEqual(state['wayside'][0]['aspect'],'green')
        self.assertTrue(state['safety_emergency'])
        state=self.post('command',dict(command='safety_confirm'))
        self.assertFalse(state['safety_emergency'])
        self.post('command',dict(command='power'));run(g,1)
        self.assertGreater(self.state()['speed'],0)

    def test_partial_section_repair_preserves_saved_route_and_next_stop(self):
        self.post('load',dict(route=fault_route(section=True)))
        g=app.GAME;g.s=1995;g.notch=0;g.paused=False;g.safety=SafetyController(g)
        saved=copy.deepcopy(g.route.data);g.tick(.01);run(g,2.1)
        state=self.state();signals={o['id']:o for o in state['wayside']}
        self.assertEqual(signals['signal1']['aspect'],'yellow')
        self.assertEqual(signals['signal2']['aspect'],'off')
        self.assertTrue(any(t['id']=='signal2' and t['speed']==0 for t in g.safety.targets))
        self.assertEqual(g.route.data,saved)


if __name__=='__main__':unittest.main()
