"""Dispatch, passing, restoration and delay attribution without browser clocks."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engine import create_game
from drive_saves import DriveSaves
from simulation_world import Motion

SAMPLE=Path(__file__).resolve().parents[1]/'routes/example/營運與天氣/雙向列車與月台追越.json'


def sample(**options):
    data=json.loads(SAMPLE.read_text())
    data['traffic'].update(options)
    return data


class Dispatch(unittest.TestCase):
    def test_opposing_mirrors_both_directions_and_pauses(self):
        for direction in ('forward','backward'):
            g=create_game(sample(),direction=direction)
            w=g.world
            self.assertEqual(len(w.other.services),3)
            a=w.other.services[0]
            x=a.view()['s']
            self.assertEqual(a.schedule[-1][-1],g.route.origin['name'])
            for i in range(50):g.tick(.1)
            self.assertEqual(a.view()['s'],x)
            g.paused=False
            for i in range(50):g.tick(.1)
            self.assertLess(a.view()['s'],x)
            self.assertNotIn(a.name,w.rows)
            self.assertEqual(w.impact()['penalty'],0)

    def test_single_line_and_switches(self):
        data=sample()
        data.pop('track_layout')
        for st in [data['start_station']]+data['stations']:st.pop('station_scene')
        self.assertIsNone(create_game(data).world.other)
        g=create_game(sample(opposing=False,overtake=False))
        self.assertIsNone(g.world.other)
        self.assertFalse(g.world.services[0].sidetrack)

    def test_short_platform_not_safe(self):
        d=sample()
        d['stations'][0]['station_scene']['platforms'][0]['length_m']=80
        g=create_game(d)
        self.assertNotIn(0,g.world.services[0].sidetrack)

    def test_platform_release_and_rejoin(self):
        g=create_game(sample(services=[dict(name='local',offset=-65,dwell=55)]))
        w=g.world
        a=w.services[0]
        self.assertEqual(a.tracks[0],'T0')
        pos=a.schedule[0][0]
        a.motion=Motion(s=pos-.2,index=0,status='running')
        w.observe()
        self.assertIsNotNone(w.target())
        a.motion=Motion(s=pos,index=1,status='dwell',release=110)
        w.observe()
        self.assertIsNone(w.target())
        self.assertFalse(w.rows)
        g.s=pos
        w.now=110
        w.step(.1)
        self.assertEqual(a.motion.control,'待匯流')
        self.assertEqual(w.impact()['seconds'],0)
        w.now=140
        for i in range(100):w.step(.1)
        self.assertEqual(w.impact()['trains'][0]['front'],10)
        self.assertEqual(w.impact()['penalty'],1)
        g.s=pos+g.train['length']+50
        w.step(.1);w.observe()
        self.assertEqual(a.motion.status,'running')
        self.assertEqual(w.behind[1],a.name)
        self.assertIsNone(w.front)

    def test_same_track_still_protected(self):
        g=create_game(sample(overtake=False))
        w=g.world
        a=w.services[0]
        a.motion=Motion(s=a.schedule[0][0],index=1,status='dwell',release=110)
        w.observe()
        self.assertEqual(w.front[1],a.name)
        self.assertIn(a.name,w.rows)

    def test_preview_and_live_holds(self):
        d=sample(overtake=False,services=[dict(name='local',offset=-70,dwell=60)])
        raw=json.dumps(d)
        g=create_game(d)
        plan=g.world.timetable()
        self.assertEqual(json.dumps(d),raw)
        self.assertTrue(plan['changes'])
        self.assertTrue(plan['columns'][0]['player'])
        for st,cell in zip(g.route.stations,plan['columns'][0]['cells'][1:]):
            self.assertEqual(cell['arrival'],st['scheduled_arrival'])
            if st['stop_enabled']:self.assertEqual(cell['departure'],st['arrival']+st['dwell'])
        self.assertGreater(g.route.stations[0]['dwell'],20)
        d['traffic']['auto_adjust']=False
        h=create_game(d)
        self.assertEqual(h.route.stations[0]['dwell'],20)
        self.assertTrue(h.world.changes)
        self.assertFalse(h.world.timetable()['adjust'])

    def test_follower_impacts_only_live_run_and_saves(self):
        g=create_game(sample(services=[dict(name='follower',offset=15)]))
        g.paused=False
        for _ in range(350):g.tick(.1)
        g.paused=True
        impact=g.world.impact()
        self.assertGreater(impact['trains'][0]['rear'],0)
        actual=g.driving_results.report(g)
        self.assertEqual(actual['metrics']['traffic'],impact)
        bank=g.world.impacts
        g.world.impacts={}
        self.assertAlmostEqual(g.driving_results.report(g)['score']-actual['score'],impact['penalty'])
        g.world.impacts=bank
        for _ in range(20):g.tick(.1)
        self.assertEqual(g.world.impact(),impact)
        with TemporaryDirectory() as tmp:
            store=DriveSaves(Path(tmp)/'game')
            try:
                store.save(g,force=True,wait=True)
                h=store.load(store.slot(g))
                self.assertEqual(h.world.state(),g.world.state())
                h.paused=g.paused=False
                for i in range(25):h.tick(.1);g.tick(.1)
                self.assertEqual(h.world.snapshot(),g.world.snapshot())
            finally:store.close()

    def test_twenty_each_direction_and_no_self_interference(self):
        g=create_game(sample(services=[dict(offset=i*60) for i in range(-10,10)]))
        self.assertEqual(len(g.world.state()['trains']),40)
        self.assertEqual(len(g.world.timetable()['columns']),41)
        self.assertEqual(g.world.impact()['seconds'],0)
        self.assertEqual(len({a['name'] for a in g.world.state()['trains']}),40)

    def test_following_train_loses_time_under_player_braking_only(self):
        g=create_game(sample(services=[dict(offset=30)]))
        w=g.world
        a=w.services[0]
        g.s=1020
        a.motion=Motion(s=785,status='running',v=2.)
        w.now=130
        w.step(.1)
        self.assertTrue(w.impacts[a.name][1]>0)
        self.assertFalse(w.impacts[a.name][0])

    def test_own_plan_is_unmodified_by_restore(self):
        g=create_game(sample(overtake=False))
        self.assertTrue(g.world.changes)
        with TemporaryDirectory() as tmp:
            store=DriveSaves(Path(tmp)/'game')
            try:
                store.save(g,force=True,wait=True)
                h=store.load(store.slot(g))
                self.assertEqual(g.world.state(),h.world.state())
                self.assertEqual(g.route.stations[0]['dwell'],h.route.stations[0]['dwell'])
            finally:store.close()


if __name__=='__main__':unittest.main()
