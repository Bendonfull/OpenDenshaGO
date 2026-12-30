"""Tokaido / Sanyo N700S calibration, including both day tables."""
import json
from pathlib import Path
import unittest

from engine import Route, ReverseRoute, TRAINS
from running_times import fit, reference
from traffic_calendar import clock, trip_key


class N700SRunningTimes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / 'routes'
        cls.data = json.loads(next(root.glob('東海道*.json')).read_text(encoding='utf8'))

    def test_train_and_line_specific_caps(self):
        route = Route(self.data)
        train = TRAINS['n700s']
        generic = dict(train,curve_profile=None)
        self.assertEqual(route._curve_speed_limit(2500,train),270)
        self.assertEqual(route._curve_speed_limit(2500,generic),160)
        self.assertEqual(ReverseRoute(route)._curve_speed_limit(-2500,train),270)
        self.assertNotEqual(route.effective_limits(train),route.effective_limits(generic))
        for segment, limit in zip(route.segments,route.effective_limits(train)):
            self.assertLessEqual(limit,segment['limit'])
            self.assertEqual(limit%5,0)
        route.data.pop('curve_profile')
        self.assertEqual(route._curve_speed_limit(2500,train),160)

    def test_full_calendar(self):
        cfg = self.data['traffic']
        totals = [0,0]
        for table in [cfg['weekday'],*cfg['alternate_days']]:
            ref = reference(self.data,table,'n700s')
            self.assertIsNotNone(ref)
            self.assertEqual(len(ref['legs']),130)
            ids = table['ids']
            for direction in ('forward','backward'):
                step = 1 if direction=='forward' else -1
                for i,row in enumerate(table[direction]):
                    key = trip_key(table,direction,i,row)
                    default = table['defaults'][direction].get(key,{})
                    origin = default.get('section',['',''])[step<0] or ids[0 if step>0 else -1]
                    start = clock(row[0])
                    calls = {ids[j]:(a*60, b*60+(30 if a==b else 0) if b else None)
                             for j,a,b in row[2]}
                    stops, passes, minimum = fit(ref,origin,start,calls)
                    self.assertEqual(len(minimum),len(calls)+len(passes))
                    totals[0] += 1
                    totals[1] += len(stops)
                    prev = start
                    for j in range(ids.index(origin)+step, row[2][-1][0]+step, step):
                        uid = ids[j]
                        if uid in stops:
                            a,b = stops[uid]
                            self.assertEqual(a//60,calls[uid][0]//60)
                            if b is not None:
                                self.assertEqual(b//60,calls[uid][1]//60)
                                self.assertGreaterEqual(b-a,30)
                        else:
                            a,b = passes[uid],None
                        self.assertGreaterEqual(a-prev+.011,minimum[uid])
                        prev = b or a
        self.assertEqual(totals,[888,8209])

    def test_edited_route_drops_cached_reference(self):
        first,*rest = self.data['segments']
        edited = dict(self.data,segments=[dict(first,limit=25),*rest])
        self.assertIsNone(reference(edited,self.data['traffic']['weekday'],'n700s'))
        self.assertIsNone(reference(self.data,self.data['traffic']['weekday'],'e5_10'))
