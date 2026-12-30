"""Regression checks for a high-density timetable and departure waits."""
import json
from pathlib import Path
import unittest
from engine import create_game
from dense_dispatch import LINE, CLEAR, THROAT, LAUNCH
from test_v040 import line
from test_v0411 import restore

ROOT = Path(__file__).resolve().parents[1] / 'routes'


class DenseTraffic(unittest.TestCase):
    def test_original_0812(self):
        data = json.loads(next(ROOT.glob('東海道*json')).read_text(encoding='utf8'))
        choice = dict(day='平日', direction='forward', key='08:12')
        g = create_game(data, 'n700s', player_trip=choice)
        plan = g.world.timetable()
        self.assertTrue(plan['adjust'])
        self.assertEqual(g.world.start_hold, 0)
        self.assertEqual(plan['start'], 8*3600+12*60)
        self.assertEqual(g.route.data['_active_trip']['name'], 'のぞみ15号')
        calls = [c for c in plan['columns'][0]['cells'] if c['stop']]
        self.assertEqual([(c['station'],c['arrival'],c['departure']) for c in calls[:3]],
                         [('東京',None,0),('品川',360,420),('新横浜',1080,1140)])
        self.assertEqual([c['departure']-c['arrival'] for c in calls[1:]],
                         [60,60,60,120,120,60,60,60,30,60,0])
        self.assertEqual(calls[-1]['arrival'], (13*60+9-492)*60)
        previous = 0
        for st in g.route.stations:
            self.assertTrue(st['calibrated_leg'])
            self.assertGreaterEqual(st['arrival']-previous+.01,st['prediction_leg_seconds'])
            previous = st['arrival']+(st['dwell'] if st['stop_enabled'] else 0)
        self.assertEqual([c['arrival'] for c in plan['columns'][0]['cells'][1:]],
                         [s['arrival'] for s in g.route.stations])
        for rev in (False, True):
            incoming, outgoing, tracks = {}, {}, {}
            for col in plan['columns']:
                if col['opposing'] != rev:continue
                cells = col['cells']
                self.assertFalse(cells[0]['extra'])
                last = cells[0]['departure']
                for c in cells[1:]:
                    self.assertGreater(c['arrival'], last)
                    last = c['departure']
                    if not c['stop']:self.assertEqual(last,c['arrival'])
                    incoming.setdefault(c['center'],[]).append(c['arrival'])
                for c in cells[:-1]:
                    outgoing.setdefault(c['center'],[]).append(c['departure'])
                for c in cells:
                    tracks.setdefault((c['center'],c['track']),[]).append((
                        c['arrival'] if c['arrival'] is not None else c['departure'],c['departure']))
            for table, gap in ((incoming, THROAT), (outgoing, LINE)):
                for times in table.values():
                    times.sort()
                    self.assertTrue(all(b-a>=gap-1e-6 for a,b in zip(times,times[1:])))
            for slots in tracks.values():
                slots.sort()
                self.assertTrue(all(b[0]-a[1]>=CLEAR-1e-6 for a,b in zip(slots,slots[1:])))
        loaded = restore(g)
        self.assertEqual(g.world.state(),loaded.world.state())

    def test_both_sides_of_custom_launch(self):
        data = line(-180,-35,10,120)
        data.update(recommended_train='n700s')
        data['traffic'].update(opposing=False,auto_adjust=True)
        g = create_game(data)
        self.assertEqual(g.world.start_hold,0)
        times = sorted([0]+[a.offset for a in g.world.services])
        self.assertTrue(all(b-a>=LAUNCH for a,b in zip(times,times[1:])))
        self.assertTrue(all(s['dwell']==15 for s in g.route.stations))
        data['traffic']['auto_adjust']=False
        g = create_game(data)
        self.assertEqual([a.offset for a in g.world.services],[-180,-35,10,120])
        self.assertTrue(g.world.changes)

    def test_dispatch_wait_and_restore(self):
        g = create_game(line(-2))
        self.assertEqual(g.dispatch_wait(),13)
        before = g.s
        g.command('skip_dwell')
        self.assertEqual((g.dispatch_wait(),g.t,g.world.now),(5,8,8))
        self.assertTrue(g.paused)
        self.assertFalse(g.doors)
        self.assertEqual(g.s,before)
        self.assertEqual(g.world.constrain(before+20,2),(before,0.))
        h = restore(g)
        self.assertEqual(h.state()['dispatch_wait'],5)
        h.command('skip_dwell')
        self.assertEqual((h.t,h.dispatch_wait(),h.s),(13,0,before))
        h.command('skip_dwell')
        self.assertEqual(h.t,13)

    def test_long_origin_wait_and_moving_guard(self):
        g = create_game(line(600))
        g.world.start_hold=480
        g.v=1
        g.command('skip_dwell')
        self.assertEqual(g.t,0)
        g.v=0
        g.command('skip_dwell')
        self.assertEqual((g.t,g.world.now,g.dispatch_wait()),(475,475,5))
        self.assertFalse(g.doors)
        self.assertFalse(g.results)
