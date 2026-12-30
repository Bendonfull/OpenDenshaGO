"""Published player departures and AI calendar binding."""
import json
from pathlib import Path
import unittest
from traffic_calendar import trip_key, trip_label
from player_trip import prepare
from engine import create_game
from test_v0411 import restore
ROOT=Path(__file__).resolve().parents[1]/'routes'

class PlayerCalendar(unittest.TestCase):
    def test_every_published_run(self):
        for path in ROOT.glob('*.json'):
            data=json.loads(path.read_text(encoding='utf8'))
            cfg=data['traffic']
            self.assertTrue(any('假日' in t['day'] for t in cfg['alternate_days']))
            for t in [cfg['weekday'],*cfg['alternate_days']]:
                for side in ('forward','backward'):
                    names=set()
                    for i,row in enumerate(t[side]):
                        pick=dict(direction=side,day=t['day'],key=trip_key(t,side,i,row))
                        line=dict(traffic=dict(weekday=t),start_station=dict(data['start_station']),
                                  stations=[dict(s) for s in data['stations']])
                        direction,a,b,calls,dep=prepare(line,pick)
                        self.assertEqual(direction,side)
                        self.assertTrue(a<b if side=='forward' else a>b)
                        self.assertEqual(line['start_time'],dep%86400)
                        self.assertEqual(line['_active_trip']['name'],trip_label(t,side,i,row))
                        self.assertNotIn(line['_active_trip']['name'],names)
                        names.add(line['_active_trip']['name'])
                        if calls:
                            self.assertIn(b,calls)
                            self.assertTrue(all(line['stations'][j]['stop_enabled'] for j in calls if j>=0))

    def test_branch_and_save(self):
        data=json.loads(next(ROOT.glob('*板南*')).read_text(encoding='utf8'))
        choice=dict(direction='backward',key='08:02',day='平日')
        g=create_game(data,'c341',player_trip=choice)
        self.assertEqual(g.terminal_station,'亞東醫院')
        self.assertEqual(g.route.start_time,28920)
        self.assertFalse(any(t.name==g.state()['player_trip']['name'] for t in g.world.services))
        self.assertNotIn('_active_trip',data)
        h=restore(g)
        self.assertEqual(g.state()['player_trip'],h.state()['player_trip'])
        self.assertEqual(g.world.state(),h.world.state())
        with self.assertRaises(ValueError):
            create_game(data,'c341',player_trip={**choice,'day':'舊表'})
