"""Regression checks for the bundled workshop routes and sign positions."""
import csv
import json
from pathlib import Path
import unittest

from app import DEMO_PATH
from engine import Route, ReverseRoute, TRAINS
from route_objects import object_issues

ROOT = Path(__file__).resolve().parents[1]


class PackTests(unittest.TestCase):
    def test_demo_paths(self):
        self.assertEqual(DEMO_PATH, ROOT / 'routes/example/demo.json')
        self.assertTrue(DEMO_PATH.is_file())
        for path in DEMO_PATH.parent.rglob('*.json'):
            with self.subTest(path=path.name):
                Route(json.loads(path.read_text(encoding='utf-8')), editing=True)

    def test_route_points_and_signs(self):
        # CSV retains historical 0.3 pre/post refit speeds. Compare the
        # same locations to the public build with cant and current trains.
        baseline = json.loads((ROOT/'tests/limits0502.json').read_text('utf-8'))
        points = {}
        with (ROOT / 'route_changes.csv').open(encoding='utf-8-sig') as source:
            for name, train, lo, hi, pos, old, new, rev_old, rev_new, offset, *_ in list(csv.reader(source))[1:]:
                self.assertLessEqual(float(offset), 5)
                self.assertTrue(float(lo) < float(pos) < float(hi))
                self.assertGreaterEqual(int(new), int(old))
                self.assertGreaterEqual(int(rev_new), int(rev_old))
                self.assertGreater(int(new)+int(rev_new), int(old)+int(rev_old))
                points.setdefault(name, []).append((train, float(pos)*1000, int(new), int(rev_new)))
        paths = {p.stem:p for p in (ROOT / 'routes').glob('*.json')}
        self.assertEqual(len(paths), 17)
        self.assertEqual(set(points), set(paths))
        for name, path in paths.items():
            with self.subTest(name=name):
                data = json.loads(path.read_text(encoding='utf-8'))
                route = Route(data, editing=True)
                rev = ReverseRoute(route)
                self.assertFalse(route.warnings)
                self.assertFalse([x for x in object_issues(data) if x['severity']=='error'])
                train = TRAINS[data['recommended_train']]
                self.assertEqual(len(points[name]), len(baseline[name]))
                for (tid, pos, _, _), (fwd, back) in zip(points[name], baseline[name]):
                    self.assertEqual(tid, data['recommended_train'])
                    self.assertEqual(route.speed_limit(pos, train), fwd)
                    self.assertEqual(rev.speed_limit(route.length-pos, train), back)
                if data.get('auto_object_settings', {}).get('speed_signs'):
                    for direction, view in [('forward',route),('backward',rev)]:
                        actual = sorted((o['s'] if view is route else route.length-o['s'],o['value'])
                                        for o in data['objects'] if o['direction']==direction
                                        and o['type'] in ('speed_limit','speed_release'))
                        expected = [(0,view.permanent_train_speed_limit(0,train))]
                        expected.extend((e['s'],e['limit']) for e in view.permanent_speed_events(train))
                        self.assertEqual(len(expected),len(actual))
                        for (pos,speed),(marker,value) in zip(expected,actual):
                            self.assertAlmostEqual(pos,marker,places=4)
                            self.assertEqual(speed,value)
