"""Compact controller replies retain live events and the full API stays compatible."""
import unittest
import app
import test_safety_http030 as base


class ControlState341a(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_compact_notches_and_full_reply(self):
        sid=app.GAME.journal.session_id
        full=self.post('command',dict(command='pause',session_id=sid))
        self.assertTrue(full['service_stations'])
        app.GAME.incidents._remember_stations()
        for cmd,notch in [('power',1),('power',2),('brake',1),('coast',0),('brake',-1),
                          ('emergency',-8),('release',-1)]:
            result=self.post('command',dict(command=cmd,session_id=sid,include_stations=False))
            self.assertEqual(result['notch'],notch)
            self.assertEqual(result['session_id'],sid)
            self.assertEqual(result['service_stations'],[])
            self.assertTrue(result['service_station_updates'])
        full=self.post('command',dict(command='coast',session_id=sid))
        self.assertEqual(full['notch'],0)
        self.assertTrue(full['service_stations'])
