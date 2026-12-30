import copy
import unittest
import urllib.error
import app
import test_safety_http030 as base
from test_v031 import route
from test_v0312a import visibility


class HTTP0312a(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_visibility_load_and_live_apply_preserve_route_and_session(self):
        d=route('fog');d['environment']['visibility']=visibility()
        loaded=self.post('load',dict(route=d));g=app.GAME;sid=loaded['state']['session_id'];saved=copy.deepcopy(g.route.data)
        g.t=2.5
        state=self.post('environment',dict(session_id=sid,action='visibility',visibility=visibility()))
        self.assertEqual(state['environment']['visibility_m'],500);self.assertEqual(state['session_id'],sid)
        state=self.post('environment',dict(session_id=sid,action='visibility',visibility=visibility(enabled=False)))
        self.assertEqual(state['environment']['visibility_m'],180)
        self.assertEqual(g.route.data,saved)

    def test_invalid_or_stale_live_requests_leave_visibility_intact(self):
        self.post('load',dict(route=route('fog')));g=app.GAME;before=copy.deepcopy(g.environment.visibility_config)
        for request in [dict(session_id='stale',action='visibility',visibility=visibility()),
                        dict(session_id=g.journal.session_id,action='visibility',visibility={'period_seconds':0})]:
            with self.assertRaises(urllib.error.HTTPError):self.post('environment',request)
            self.assertEqual(g.environment.visibility_config,before)


if __name__=='__main__':unittest.main()
