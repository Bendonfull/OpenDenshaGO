"""Cab automation, score eligibility, door timing and saved missions."""
from pathlib import Path
import tempfile
import unittest

from drive_history import DriveHistory
from drive_saves import DriveSaves
from dynamic_signals import set_signal
from engine import create_game, continue_service
from test_v040 import line, lamp
from test_v0411 import restore


def advance(g, until, seconds=240):
    for _ in range(round(seconds*20)):
        g.tick(.05)
        if until():return
    raise AssertionError((g.t,g.s,g.v,g.auto_status,g.message))


class CabAutomation(unittest.TestCase):
    def test_consent_and_emergency_takeover(self):
        g=create_game(line(length=1800))
        self.assertFalse(g.autopilot or g.auto_used)
        with self.assertRaises(ValueError):g.set_autopilot(True)
        self.assertFalse(g.auto_used)
        self.assertIsNotNone(g.legacy_score())
        g.set_autopilot(True,True)
        advance(g,lambda:g.v>1)
        g.set_autopilot(False)
        self.assertFalse(g.autopilot)
        self.assertIsNone(g.legacy_score())
        g.set_autopilot(True)
        g.command('emergency')
        self.assertTrue(g.emergency and g.auto_used)
        self.assertFalse(g.autopilot)
        self.assertIsNone(g.result_summary()['advanced']['score'])

    def test_departure_until_motion(self):
        g=create_game(line(system='ATC',length=1800))
        self.assertIsNone(g.state()['departure'])
        g.set_autopilot(True,True)
        advance(g,lambda:g.doors)
        g.set_autopilot(False)
        dep=g.state()['departure']
        self.assertEqual(dep['station'],'甲站')
        self.assertEqual(dep['time'],g.route.start_time+g.release)
        self.assertFalse(dep['closed'])
        g.command('skip_dwell')
        advance(g,lambda:g.t>=g.release)
        g.command('doors')
        g.tick(.01)
        self.assertFalse(g.doors)
        self.assertTrue(g.state()['departure']['closed'])
        self.assertEqual(g.state()['departure']['time'],dep['time'])
        g=restore(g)
        self.assertTrue(g.auto_used)
        self.assertEqual(g.state()['departure']['station'],'甲站')
        g.command('pause')
        g.command('coast')
        g.command('power')
        advance(g,lambda:g.v>.1)
        self.assertIsNone(g.state()['departure'])
        self.assertEqual(g.target()['name'],'乙站')

    def test_pass_and_history(self):
        d=line(system='ATS-P',length=2000)
        d['stations'][1]['stop_enabled']=False
        g=create_game(d)
        g.set_autopilot(True,True)
        advance(g,lambda:g.done,400)
        self.assertFalse(g.failure)
        self.assertEqual(g.safety.emergency_interventions,0)
        self.assertEqual([r['station'] for r in g.results if r.get('error_cm') is not None],['甲站','終點'])
        self.assertTrue(all(r.get('score') is None for r in g.results))
        with tempfile.TemporaryDirectory() as tmp:
            h=DriveHistory(Path(tmp)/'history.db')
            h.save(g)
            result=h.select({})[0]['summary']
            self.assertTrue(result['auto_used'])
            self.assertFalse(result['scored'])
            self.assertIsNone(result['advanced']['grade'])
            self.assertIn('自動駕駛・不計分',h.summary_csv({}).decode('utf-8'))

        back=continue_service(g)
        self.assertFalse(back.auto_used or back.autopilot)
        self.assertEqual(back.prior_report_count,0)
        self.assertIsNotNone(back.legacy_score())

    def test_mid_run_consent(self):
        g=create_game(line(length=1800))
        g.paused=False
        g.s=g.target()['stop']
        g.station_action()
        self.assertIsNotNone(g.results[0]['score'])
        g.set_autopilot(True,True)
        self.assertIsNone(g.results[0]['score'])
        g.set_autopilot(False)
        self.assertTrue(g.auto_used)
        self.assertTrue(g.doors)

    def test_special_nonstop_unranked(self):
        g=create_game(line(length=1800,system='ATC'),
                      player_trip=dict(special='test',direction='forward',start=0,end=3,departure=0))
        g.set_autopilot(True,True)
        advance(g,lambda:g.done)
        self.assertFalse(g.failure or g.doors)
        self.assertEqual(g.result_summary()['mission']['status'],'unscored')
        self.assertEqual([r.get('passed',False) for r in g.results],[True,True,False])
        self.assertTrue(all(r.get('score') is None for r in g.results))

    def test_restore_and_rewind(self):
        g=create_game(line(length=1800))
        with tempfile.TemporaryDirectory() as tmp:
            db=DriveSaves(Path(tmp)/'save.db')
            try:
                db.save(g,force=True,wait=True)
                g.set_autopilot(True,True)
                advance(g,lambda:g.v>1)
                db.save(g,force=True,wait=True)
                saved=db.load(db.slot(g))
                self.assertTrue(saved.auto_used and saved.autopilot and saved.paused)
                previous=db.load(db.slot(g),point=0)
                self.assertFalse(previous.autopilot)
                self.assertTrue(previous.auto_used)
                self.assertIsNone(previous.legacy_score())
                previous.set_autopilot(True)
            finally:db.close()

    def test_red_then_clear(self):
        d=line(system='ATC',length=3600)
        lamp(d,650,'red','manual')
        g=create_game(d)
        g.set_autopilot(True,True)
        advance(g,lambda:g.s>500 and g.v==0)
        for _ in range(100):g.tick(.05)
        self.assertLess(g.s,650)
        self.assertEqual(g.v,0)
        set_signal(g,'L650','green')
        advance(g,lambda:g.doors)
        self.assertEqual(g.safety.emergency_interventions,0)
        self.assertLess(abs(g.results[0]['error_cm']),55)


if __name__=='__main__':unittest.main()
