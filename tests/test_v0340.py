"""Durable service snapshots and rollback across HTTP/session boundaries."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app
from drive_saves import DriveSaves
from engine import create_game
from test_operating033 import timed_route,finish
from test_v0334 import long_service
import test_safety_http030 as http_base


class Save340(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.path=Path(self.folder.name)/'progress.db'
        self.store=DriveSaves(self.path)

    def tearDown(self):
        self.store.close()
        self.folder.cleanup()

    def test_reverse_mission_reopens_after_restart(self):
        d=timed_route()
        d['missions']=[dict(id='test',name='雨天逆向',train='metro',direction='backward',
            start='end',end='a',stops=[],weather='heavy_rain',adhesion='low',
            mode='classic',difficulty='master',safety='ATC',load_percent=120,min_grade='D',
            max_stop_error_m=1,no_overspeed=True,on_time=True)]
        g=create_game(d,mission_id='test',record_detail=True)
        g.paused=False
        g.t=g.target()['arrival']
        g.s=g.target()['stop']-.001
        g.v=13.25
        g.notch=4
        g.traction.temperature=76.4
        g.traction.brake_temperature=69.4
        g.tick(.01)
        self.store.save(g,station=True)
        initial=(g.s,g.v,g.t,g.notch,g.traction.temperature,g.traction.brake_temperature)
        self.assertEqual(g.index,1)
        for _ in range(120):g.tick(.01)
        self.store.save(g,force=True)
        self.store.close()
        self.store=DriveSaves(self.path)
        slot=self.store.list()[0]['slot']
        h=self.store.load(slot)
        self.assertTrue(h.paused)
        self.assertEqual((h.s,h.v,h.t,h.notch),(g.s,g.v,g.t,g.notch))
        self.assertEqual(h.driving_results.samples,g.driving_results.samples)
        self.assertEqual(h.mission,g.mission)
        self.assertEqual(h.canonical_route,g.canonical_route)
        self.assertEqual(h.environment.weather,'heavy_rain')
        self.assertEqual(h.safety.system,'ATC')
        self.assertEqual(h.route.direction,'backward')
        self.assertNotEqual(h.journal.session_id,g.journal.session_id)
        self.assertEqual(self.store.previous(h)['point'],1)
        previous=self.store.load(slot,1)
        self.store.activate(previous,1)
        self.assertEqual((previous.s,previous.v,previous.t,previous.notch,
            previous.traction.temperature,previous.traction.brake_temperature),initial)
        self.assertIsNone(self.store.previous(previous))
        self.assertEqual(self.store.load(slot).t,initial[2])
        self.assertLess(len(previous.driving_results.samples),len(g.driving_results.samples))
        finish(previous)
        self.assertEqual(previous.result_summary()['mission']['status'],'passed')

    def test_boarding_and_rng_are_not_replayed(self):
        g=create_game(long_service())
        g.paused=False
        g.t=g.target()['arrival']
        g.s=g.target()['stop']
        g.command('doors')
        self.store.save(g,station=True)
        with patch('engine.automatic_schedule',side_effect=AssertionError):
            h=self.store.load(self.store.slot(g))
        self.assertTrue(h.paused and h.doors)
        self.assertEqual(h.release,g.release)
        self.assertEqual(h.environment.exchanges,g.environment.exchanges)
        self.assertEqual(h.environment.passengers,g.environment.passengers)
        self.assertEqual(h.environment.passenger_rng.random(),g.environment.passenger_rng.random())
        self.assertEqual(h.incidents.rng.random(),g.incidents.rng.random())
        self.assertEqual(h.environment.weather_rng.random(),g.environment.weather_rng.random())
        self.assertEqual(h.results,g.results)
        self.assertFalse(h.journal.events)
        h.command('pause');h.t=h.release;h.command('doors')
        self.assertFalse(h.doors)
        self.assertEqual(len(h.results),1)

    def test_branch_and_emergency_restore(self):
        g=create_game(timed_route())
        self.store.save(g,force=True)
        g.paused=False
        for i in (1,2):
            g.s=g.target()['stop'];g.t=g.target()['arrival'];g.v=5
            g.tick(.01)
            self.store.save(g,station=True)
        slot=self.store.slot(g)
        g.command('emergency')
        self.store.save(g,force=True)
        self.assertTrue(self.store.load(slot).emergency)
        h=self.store.load(slot,1)
        self.store.activate(h,1)
        self.assertFalse(h.emergency)
        self.assertEqual(len(h.results),1)
        self.assertEqual(self.store.previous(h)['point'],0)
        with self.assertRaises(ValueError):self.store.load(slot,2)

class SaveHTTP340(unittest.TestCase):
    post=http_base.SafetyHTTP030.post
    def setUp(self):
        http_base.SafetyHTTP030.setUp(self)
        self.folder=tempfile.TemporaryDirectory()
        app.SAVES=DriveSaves(Path(self.folder.name)/'http.db')

    def tearDown(self):
        http_base.SafetyHTTP030.tearDown(self)
        app.SAVES.close();app.SAVES=None
        self.folder.cleanup()

    def test_pass_and_stop_checkpoints(self):
        d=timed_route()
        d['stations'][1].update(stop_enabled=True,dwell=30)
        g=app.GAME=create_game(d)
        parent={'session_id':g.journal.session_id}
        self.post('command',dict(parent,command='pause'))
        g.s=g.target()['stop']-.01;g.t=g.target()['arrival'];g.v=16.;g.notch=2
        app.advance_physics(g,.01,0,0)
        v=g.v
        g.s=g.target()['stop'];g.t=g.target()['arrival'];g.v=0.
        self.post('command',dict(parent,command='doors'))
        g.t=g.release
        self.post('command',dict(parent,command='doors'))
        g.s+=25;g.t+=5
        mark=self.post('previous',parent)['mark']
        self.assertTrue(g.paused)
        self.assertEqual(mark['name'],'乙站')
        restored=self.post('restore',dict(parent,point=2))['state']
        self.assertTrue(restored['doors'] and restored['paused'])
        parent={'session_id':restored['session_id']}
        self.assertEqual(self.post('previous',parent)['mark']['name'],'甲站')
        restored=self.post('restore',dict(parent,point=1))['state']
        self.assertAlmostEqual(app.GAME.v,v)
        self.assertEqual(restored['notch'],2)
        self.assertTrue(restored['paused'])
        self.assertEqual(len(restored['results']),1)
        parent={'session_id':restored['session_id']}
        self.post('command',dict(parent,command='pause'))
        app.advance_physics(app.GAME,.08,0,0)
        self.post('suspend',parent)
        self.assertTrue(app.GAME.paused)
        h=app.SAVES.load(app.SAVES.slot(app.GAME))
        self.assertEqual(h.t,app.GAME.t)
