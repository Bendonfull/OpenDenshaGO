"""Special operations, compatibility and geometry equivalence for 0.5.0."""
import copy
import json
from pathlib import Path
import unittest

from engine import create_game, Route, ReverseRoute, TRAINS
from special_services import prepare, profile, first_train
from traffic_calendar import trip_key
from test_v040 import line
from test_v0411 import restore


def scenario():
    d=line()
    d.update(global_limit=45, recommended_train='metro')
    d['segments'][0]['limit']=35
    d['traffic'].update(mode='weekday',opposing=False,weekday=dict(day='假日',
        forward=['05:20','05:30','05:40','24:05'],backward=['04:55','06:00'],
        defaults={'forward':{'05:20':dict(section=['a','end'],pattern='express')}}))
    return d


def game(kind='test',d=None,side='forward',**kw):
    trip=dict(special=kind,direction=side,departure=0)
    trip.update(kw)
    return create_game(d or scenario(),player_trip=trip)


def complete(g,elapsed):
    g.paused=False
    for i,st in enumerate(g.route.stations):
        g.t=elapsed*(i+1)/len(g.route.stations)-.01
        g.s=g.target()['stop']
        g.v=0
        g.tick(.01)
    return g.result_summary()


class Special(unittest.TestCase):
    def test_template_keeps_original(self):
        d=scenario()
        d['traffic']['enabled']=True
        original=copy.deepcopy(d)
        g=game('extra',d,template='05:20',departure=19350)
        self.assertEqual(g.route.origin['name'],'甲站')
        self.assertEqual([s['stop_enabled'] for s in g.route.stations],[False,True])
        self.assertTrue(any(a.name.endswith('05:20') for a in g.world.services))
        self.assertEqual(d,original)
        self.assertEqual(g.canonical_route['stations'],d['stations'])

    def test_manual_reverse_and_restore(self):
        g=game('extra',side='backward',start=0,end=2,stops=[1])
        self.assertEqual([st['name'] for st in g.route.stations],['乙站','甲站'])
        self.assertTrue(all(st['stop_enabled'] for st in g.route.stations))
        h=restore(g)
        self.assertEqual(g.trip,h.trip)
        self.assertEqual(h.state()['mission']['special'],'extra')
        with self.assertRaises(ValueError):game('extra',start=1,end=2,stops=[2])

    def test_night(self):
        d=scenario()
        d['global_limit']=80
        g=game('night',d,departure=86370)
        self.assertEqual(g.route.global_limit,60)
        self.assertEqual(g.route.stations[0]['dwell'],60)
        self.assertGreater(g.route.start_time+g.route.stations[-1]['arrival'],86400)
        self.assertFalse(g.route.stations[1]['stop_enabled'])
        self.assertEqual(g.trip,create_game(g.canonical_route,player_trip=g.trip).trip)
        for kind in ['night','test']:
            with self.assertRaises(ValueError):game(kind,departure=36000)

    def test_deadline(self):
        g=game('transfer')
        self.assertEqual(g.trip['deadline'],17700)
        self.assertEqual(g.limit(),35)
        self.assertFalse(g.doors)
        r=complete(g,1200)
        self.assertEqual(r['mission']['status'],'passed')
        self.assertTrue(g.done)
        self.assertFalse(g.doors)
        g=game('transfer')
        g.t=17699.99
        g.paused=False
        g.tick(.01)
        self.assertEqual(g.failure['kind'],'first_train')
        self.assertEqual(g.result_summary()['mission']['status'],'failed')
        for t in [17690,17700,80000]:
            with self.assertRaises(ValueError):game('transfer',departure=t)

    def test_test_run_is_timed(self):
        g=game()
        self.assertFalse(g.world.services)
        self.assertEqual(g.limit(),g.train['vmax'])
        self.assertEqual(g.environment.passengers,0)
        self.assertEqual(g.canonical_route['segments'][0]['limit'],35)
        self.assertTrue(all(not s['stop_enabled'] for s in g.route.stations[:-1]))
        h=restore(g)
        self.assertEqual(h.limit(),g.limit())
        fast=complete(h,600)
        slow=complete(g,1200)
        self.assertGreater(fast['advanced']['score'],slow['advanced']['score'])
        self.assertEqual(fast['mission']['elapsed_seconds'],600)
        self.assertEqual(fast['mission']['status'],'passed')
        self.assertFalse(h.doors)
        self.assertFalse(h.state()['can_continue'])

    def test_driving_and_history(self):
        import math, tempfile
        from drive_history import DriveHistory
        d=scenario()
        d['segments'][0]['length']=1200
        for st,x in zip(d['stations'],[405,700,950]):st['center']=x
        g=game('test',d)
        g.command('pause')
        for _ in range(16000):
            remaining=950+g.train['length']/2-g.s
            target=min(12.,math.sqrt(max(0.,remaining-2)))
            g.notch=-7 if target<.1 or g.v>target+.1 else 2 if g.v<target-.1 else 0
            g.tick(.01)
            if g.done:break
        self.assertTrue(g.done,g.s)
        self.assertFalse(g.failure)
        self.assertFalse(g.doors)
        self.assertEqual([r.get('passed',False) for r in g.results],[True,True,False])
        with tempfile.TemporaryDirectory() as root:
            h=DriveHistory(Path(root)/'score.db')
            h.save(g)
            report=h.select({})[0]['summary']
            self.assertEqual(report['mission']['status'],'passed')
            self.assertGreater(report['mission']['elapsed_seconds'],50)
            self.assertIn('夜間無速限測試',h.summary_csv({}).decode())

    def test_legacy_schema_and_curve(self):
        d=scenario()
        d.pop('schema_version',None)
        d.pop('objects',None)
        d['segments']=[dict(length=2000,radius=0,limit=25),dict(length=250,radius=90,cant_mm=30),dict(length=6750,radius=0)]
        g=game('test',d)
        self.assertEqual(g.limit(),g.train['vmax'])
        g.s=2130
        self.assertLess(g.limit(),g.train['vmax'])
        self.assertEqual(g.canonical_route['segments'][0]['limit'],25)
        self.assertEqual(g.canonical_route['schema_version'],2)

    def test_geometry_matches_pointwise(self):
        d=scenario()
        d['segments']=[dict(length=3000,radius=0,limit=45),dict(length=3000,radius=1200,cant_mm=55),dict(length=3000,radius=0)]
        d['terrain']=[[0,0],[1000,3],[5000,2],[9000,0]]
        source=Route(d,editing=True)
        for r in (source,ReverseRoute(source)):
            t=TRAINS['metro']
            xs=sorted(set([*range(0,9001,19),*r.ends,*(x+t['length'] for x in r.ends[:-1])]))
            self.assertEqual(list(r.sampled_limits(xs,t)),[r.permanent_train_speed_limit(x,t) for x in xs])
            self.assertEqual(list(r.height_steps(xs)),[r.height_change(a,b) for a,b in zip(xs,xs[1:])])

    def test_catalog(self):
        files=list((Path(__file__).resolve().parents[1]/'routes').glob('*.json'))
        self.assertEqual(len(files),17)
        for path in files:
            d=json.loads(path.read_text(encoding='utf-8'))
            t=d['traffic']['weekday']
            self.assertGreaterEqual(first_train(t),14400)
            for side in ('forward','backward'):
                for k in ('extra','test','transfer','night'):
                    with self.subTest(path=path.name,k=k,side=side):
                        v=dict(d,start_station=copy.deepcopy(d['start_station']),stations=copy.deepcopy(d['stations']))
                        choice=dict(special=k,direction=side,departure=0)
                        if k=='extra':
                            choice['template']=trip_key(t,side,0,t[side][0])
                        prepare(v,choice,TRAINS[d['recommended_train']])
                        if k=='night':
                            self.assertTrue(profile(d)['dwell'])
                            self.assertGreater(sum(s['stop_enabled'] for s in v['stations']),1)
                        if k in ('test','transfer'):
                            self.assertEqual(sum(s['stop_enabled'] for s in v['stations']),1)


if __name__=='__main__':unittest.main()
