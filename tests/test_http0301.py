import unittest
import test_safety_http030 as base
import app
from test_safety030 import route
from test_v0301 import hold_route


class HTTP0301(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_schedule_updates_all_difficulties_and_load_reports_adjustments(self):
        for difficulty in ('normal','hard','expert','master','precise'):
            d=route('ATC',aspect='yellow',control='fixed',signal_s=600)
            d['safety']['aspect_speeds']={'yellow':20};d['schedule_difficulty']=difficulty
            d['stations'][0]['arrival']=180
            s=self.post('schedule',dict(route=d,difficulty=difficulty,recompute=True))
            self.assertTrue(s['signal_aware']);self.assertGreater(s['legs'][0]['arrival'],600)
            loaded=self.post('load',dict(route=d))
            self.assertEqual(loaded['state']['target']['predicted_arrival'],s['legs'][0]['arrival'])
            self.assertEqual(len(loaded['state']['schedule_adjustments']),2)

    def test_auto_preview_resolves_selected_train_without_changing_current_service(self):
        d=route();d['safety']['profile_mode']='auto';old=app.GAME
        for train,system,yellow in [('e259','ATS-P',45),('tra','ATP',60),('hsr','ATC',70)]:
            r=self.post('safety-preview',dict(route=d,train=train))
            self.assertEqual(r['safety']['system'],system)
            self.assertEqual(r['config']['aspect_speeds']['yellow'],yellow)
            self.assertIs(app.GAME,old)

    def test_hold_runtime_updates_stop_timetable_and_countdown_via_api(self):
        loaded=self.post('load',dict(route=hold_route(True)))
        g=app.GAME;g.paused=False;g.tick(.01)
        e=g.incidents.records[0]
        r=self.post('command',{'command':'coast'})
        self.assertTrue(r['target']['stop_enabled']);self.assertEqual(r['operational_events']['active'][0]['hold_seconds'],e['hold_seconds'])
        self.assertTrue(r['service_station_updates'][0]['stop_enabled'])
        st=g.route.stations[0];g.s=st['center']+g.train['length']/2;g.v=0;g.t=st['arrival']
        r=self.post('command',{'command':'doors'})
        self.assertTrue(r['doors']);self.assertGreaterEqual(r['wait'],180)
        self.post('command',{'command':'skip_dwell'});g.t=g.release
        r=self.post('command',{'command':'doors'})
        self.assertFalse(r['doors']);self.assertEqual(r['operational_events']['events'][0]['status'],'completed')
        self.assertEqual(loaded['route']['version'],'0.4.2.1')


if __name__=='__main__':unittest.main()
