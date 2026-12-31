import json
from pathlib import Path
import tempfile
import unittest
from drive_saves import DriveSaves
from engine import create_game
from simulation_world import ACTIVE
from test_v041 import dispatch
from traffic_calendar import clock, trip_key

ROOT=Path(__file__).resolve().parents[1]


def restore(g):
    with tempfile.TemporaryDirectory() as d:
        db=DriveSaves(Path(d)/'save')
        try:
            db.save(g,force=True,wait=True)
            return db.load(db.slot(g))
        finally:db.close()


class CalendarTests(unittest.TestCase):
    def test_embedded_service_days(self):
        paths=sorted((ROOT/'routes').glob('*.json'))
        self.assertEqual(len(paths),17)
        for path in paths:
            d=json.loads(path.read_text(encoding='utf-8'))
            t=d['traffic']
            self.assertTrue(t['enabled'])
            self.assertEqual(t['mode'],t['opposing_mode'])
            self.assertEqual(t['mode'],'weekday')
            for direction in ('forward','backward'):
                trips=t['weekday'][direction]
                self.assertTrue(trips)
                times=[clock(x if isinstance(x,str) else x[0]) for x in trips]
                self.assertEqual(times,sorted(times),path)
                keys=[trip_key(t['weekday'],direction,i,row) for i,row in enumerate(trips)]
                self.assertEqual(len(set(keys)),len(times),path)
                for index,row in enumerate(trips):
                    if isinstance(row,str):continue
                    ids=[i for i,a,b in row[2]]
                    self.assertEqual(ids,sorted(set(ids),reverse=direction=='backward'))
                    spec=t['weekday'].get('defaults',{}).get(direction,{}).get(keys[index],{})
                    end=0 if direction=='backward' else len(d['stations'])
                    if spec.get('section'):
                        end=t['weekday']['ids'].index(spec['section'][0 if direction=='backward' else 1])
                    self.assertEqual(ids[-1],end)
                    last=clock(row[0])//60
                    for i,a,b in row[2]:
                        self.assertGreater(a or b,last)
                        self.assertGreaterEqual(b or a,a or b)
                        last=b or a

    def test_direction_and_player_slot(self):
        t=dict(forward=['07:59','08:00','09:22'],backward=['08:00','08:31'])
        d=dispatch(mode='weekday',opposing_mode='weekday',weekday=t,auto_adjust=False)
        for direction,expected,back in [('forward',[-60,4920],[0,1860]),('backward',[1860],[-60,0,4920])]:
            w=create_game(d,direction=direction).world
            self.assertEqual([a.offset for a in w.services],expected)
            self.assertEqual([a.offset for a in w.other.services],back)

    def test_real_train_stops(self):
        d=json.loads(next((ROOT/'routes').glob('京成*')).read_text(encoding='utf-8'))
        g=create_game(d,d['recommended_train'])
        a=next(t for t in g.world.services if t.name=='Skyliner 113')
        self.assertEqual(a.offset,-2400)
        self.assertEqual([x[4] for x in a.schedule if x[1]],['日暮里','青砥','新鎌ヶ谷','空港第２ビル','成田空港'])
        self.assertEqual(a.schedule[-1][2],720)
        self.assertEqual(a.motion.status,'running')
        self.assertTrue(all(x.name!='Skyliner 17' for x in g.world.services))
        self.assertEqual(next(a for a in g.world.other.services if 'Skyliner 2' in a.name).offset,-2220)
        h=restore(g)
        self.assertEqual(g.world.state(),h.world.state())

    def test_clipped_real_opposing_route(self):
        d=json.loads(next((ROOT/'routes').glob('富士*')).read_text(encoding='utf-8'))
        w=create_game(d,d['recommended_train']).world
        self.assertEqual(w.other.game.route.origin['name'],'大月')
        self.assertEqual(next(a for a in w.other.services if '富士回遊 32号' in a.name).offset,907*60-d['start_time'])
        self.assertEqual(next(a for a in w.other.services if '富士回遊 32号' in a.name).schedule[-1][2],968*60-d['start_time'])
        w=create_game(d,d['recommended_train'],direction='backward').world
        self.assertEqual(w.other.game.route.stations[-1]['name'],'大月')
        self.assertEqual(next(a for a in w.other.services if '富士回遊 3号' in a.name).schedule[-1][2],510*60-d['start_time'])

    def test_legacy_mirror_names(self):
        prefix='A'*21
        d=dispatch(services=[dict(name=prefix+'1',offset=120),
                             dict(name=prefix+'2',offset=180),
                             dict(name='對向 '+prefix[:20],offset=240)])
        w=create_game(d).world
        self.assertEqual([a.name for a in w.other.services],
                         ['對向 '+prefix,'對向 2-0','對向 對向 '+prefix[:18]])
        
    def test_midnight_and_next_day(self):
        t=dict(forward=['06:10','24:08'],backward=['06:30','24:05'])
        d=dispatch(mode='weekday',opposing_mode='weekday',weekday=t)
        d['start_time']=120
        w=create_game(d).world
        self.assertEqual(w.services[0].offset,360)
        self.assertEqual(w.other.services[0].offset,180)

    def test_manual_large_offsets_independent(self):
        d=dispatch(services=[dict(name='列車'+str(i),offset=3600*(i-3)) for i in range(36)],
            opposite_services=[dict(name='慢車',train='metro',offset=-4200),dict(name='遠車',offset=99000,pattern='express')],
            opposing_mode='manual',auto_adjust=False)
        w=create_game(d).world
        self.assertEqual(w.services[0].offset,-10800)
        self.assertEqual(w.services[-1].offset,115200)
        self.assertEqual([a.offset for a in w.other.services],[-4200,99000])
        self.assertTrue(all(not x[1] for x in w.other.services[-1].schedule[:-1]))
        d['traffic']['opposing_mode']='mirror'
        w=create_game(d).world
        self.assertEqual([a.offset for a in w.other.services],[a.offset for a in w.services])

    def test_opposing_only(self):
        d=dispatch(services=[],opposing_mode='manual',opposite_services=[dict(offset=5,name='單獨運行')])
        g=create_game(d)
        g.paused=False
        for i in range(130):g.tick(.1)
        self.assertEqual(g.world.other.services[0].motion.status,'running')
        h=restore(g)
        self.assertEqual(g.world.state(),h.world.state())
        self.assertFalse(h.world.services)

    def test_continuous_stream_and_recovery(self):
        d=dispatch(services=[],opposing_mode='continuous',continuous=dict(first=-300,interval=90,pattern='express'))
        g=create_game(d)
        w=g.world
        seen=set()
        for i in range(7600):
            w.step(.5)
            for a in w.other.services:
                if a.motion.status in ACTIVE:seen.add(a.name)
        g.t=w.now
        self.assertGreater(len(seen),36)
        self.assertLess(len(w.other.services),25)
        self.assertEqual(set(w.control.opposing),{a.name for a in w.other.services})
        h=restore(g)
        self.assertEqual(h.world.state(),w.state())
        for i in range(800):w.step(.5);h.world.step(.5)
        self.assertEqual(w.other.cycle,h.world.other.cycle)
        self.assertEqual(w.state(),h.world.state())
        self.assertTrue(w.state()['continuous'])

    def test_invalid_independent_modes(self):
        for kw in [dict(opposing_mode='manual',opposite_services=[]),
                   dict(opposing_mode='continuous',continuous=dict(interval=0)),
                   dict(opposing_mode='manual',opposite_services=[dict(offset='20')]),
                   dict(opposing_mode='weekday',weekday=dict(backward=['18:79']))]:
            with self.assertRaises(ValueError):create_game(dispatch(**kw))
