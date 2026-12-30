"""Operational coverage for short turns, intermediate origins and layovers."""
import json
import unittest
from pathlib import Path
from engine import create_game
from test_v041 import dispatch
from test_v0411 import restore
from simulation_world import ACTIVE,Motion,GAP

ROOT=Path(__file__).resolve().parents[1]
RANGE=['station0','station2']


def short(**kw):
    return dict(dict(name='區間',offset=2,section=RANGE,pattern='custom',stops=['west','station3']),**kw)


def run(w,seconds):
    for _ in range(int(2*seconds)):w.step(.5)
    w.game.t=w.now
    w.control.update()
    w.observe()
    w.protect()


class Sections(unittest.TestCase):
    def test_direction_and_mask(self):
        for direction in ('forward','backward'):
            g=create_game(dispatch(services=[short()],auto_adjust=False),direction=direction)
            w=g.world
            names=['河堤公園','橋頭','新街']
            if direction=='backward':names.reverse()
            for side in (w,w.other):
                a=side.services[0]
                self.assertEqual((a.first,a.end),(1,3))
                self.assertEqual(a.origin['name'],names[0])
                self.assertEqual([r[-1] for r in a.schedule],names[1:])
                self.assertEqual([r[1] for r in a.schedule],[False,True])
                self.assertEqual(a.start,a.origin['center']+a.length/2)
                col=next(c for c in w.columns if c['name']==a.name)
                self.assertEqual([r['station'] for r in col['cells']],names)
                self.assertEqual(col['cells'][0]['departure'],2)
                self.assertEqual(col['cells'][-1]['finish'],'clear')
                self.assertIsNone(a.tracks[-1])
                names.reverse()
            run(w,500)
            for a in w.services+w.other.services:
                self.assertEqual(a.motion.status,'finished')
                self.assertEqual(a.motion.s,a.schedule[-1][0])

    def test_blocked_main_origin_does_not_block_intermediate(self):
        g=create_game(dispatch(services=[dict(name='全線',offset=1),short()],opposing=False,auto_adjust=False))
        run(g.world,5)
        main,local=g.world.services
        self.assertEqual(main.motion.status,'waiting')
        self.assertEqual(local.motion.status,'running')
        self.assertGreater(local.motion.s,local.start)
        self.assertEqual(g.world.front[1],local.name)

    def test_intermediate_braking_room(self):
        g=create_game(dispatch(services=[short()],opposing=False,auto_adjust=False))
        a=g.world.services[0]
        g.s=a.start-a.length-50;g.v=20
        run(g.world,5)
        self.assertEqual(a.motion.status,'waiting')
        g.s=a.start+g.train['length']+800
        run(g.world,4)
        self.assertEqual(a.motion.status,'running')

    def test_late_turnback_and_resume(self):
        for incoming in (True,False):
            row=short(finish='turnback',hold_seconds=30,dwell=10,stops=['station1'])
            cfg=dict(services=[row]) if incoming else dict(services=[],opposing_mode='manual',opposite_services=[row])
            g=create_game(dispatch(**cfg,auto_adjust=False))
            w=g.world
            a=(w if incoming else w.other).services[0]
            b=a.return_trip
            self.assertEqual(b.source_trip,a)
            self.assertEqual(b.offset,a.schedule[-1][2]+40)
            self.assertTrue(b.schedule[0][1])
            self.assertEqual(b.schedule[-1][-1],a.origin['name'])
            self.assertEqual(len(w.timetable()['columns']),3)
            for _ in range(500):
                run(w,1)
                if a.motion.status=='terminal':break
            self.assertEqual(a.motion.status,'terminal')
            a.motion.release+=100
            run(w,65)
            self.assertEqual(b.motion.status,'waiting')
            h=restore(g)
            self.assertEqual(h.world.state(),w.state())
            run(w,400);run(h.world,400)
            self.assertEqual(h.world.state(),w.state())
            self.assertGreaterEqual(b.motion.actual_start,a.motion.release)
            self.assertEqual(b.motion.status,'finished')

    def test_terminal_siding(self):
        d=dispatch(services=[short(finish='siding',hold_seconds=120)],overtake=False,auto_adjust=False)
        w=create_game(d).world
        run(w,210)
        for group in (w,w.other):
            a=group.services[0]
            self.assertTrue(a.parked(group.game.route))
            self.assertEqual(a.motion.control,'終到待避')
        self.assertIsNone(w.front)
        run(w,180)
        self.assertTrue(all(a.motion.status=='finished' for a in w.services+w.other.services))
        d['stations'][2]['station_scene']['stopping_tracks']['forward']=['T1']
        with self.assertRaisesRegex(ValueError,'待避股道'):create_game(d)

    def test_nonoverlapping_routes_and_launch_headway(self):
        d=dispatch(services=[short(name='A',section=['west','station0'],offset=60),
            short(name='B',section=['station1','station3'],offset=60),
            short(name='C',section=['station1','station3'],offset=61)],opposing=False,auto_adjust=True)
        g=create_game(d)
        a,b,c=g.world.services
        self.assertEqual((a.offset,b.offset,c.offset),(60,60,95))
        self.assertEqual(c.origin['name'],'橋頭')
        self.assertNotIn('3',[r['id'] for r in g.world.control.panel('A')['stations']])

    def test_intermediate_terminal_no_phantom_merge(self):
        # A terminal on the spare track never rejoins the player's main.
        g=create_game(dispatch(services=[short(section=['west','station0'],offset=-35,
            finish='siding',hold_seconds=800)],opposing=False,auto_adjust=True))
        self.assertEqual(g.world.start_hold,0)
        self.assertLess(g.route.stations[0]['scheduled_arrival'],180)
        self.assertFalse(any(v['station']=='橋頭' for v in g.world.changes))

    def test_stream_turnback_and_restoration(self):
        g=create_game(dispatch(services=[],opposing_mode='continuous',auto_adjust=False,
            continuous=dict(first=-20,interval=125,section=RANGE,finish='turnback',hold_seconds=15,pattern='express')))
        w=g.world
        run(w,2050)
        self.assertGreater(w.other.cycle['next'],15)
        self.assertLess(len(w.services),12)
        self.assertEqual(len(w.services),len(w.other.services))
        h=restore(g)
        self.assertEqual(h.world.state(),w.state())
        run(w,400);run(h.world,400)
        self.assertEqual(h.world.state(),w.state())
        self.assertTrue(all(a.source_trip.return_trip is a for a in w.services))

    def test_bannan_mixed_weekday(self):
        d=json.loads(next((ROOT/'routes').glob('*板南*')).read_text(encoding='utf-8'))
        t=d['traffic']['weekday']
        hospital=next(s for s in d['stations'] if s['name']=='亞東醫院')
        section=[hospital['id'],d['stations'][-1]['id']]
        clock=next(k for k in t['backward'] if k>'08:05')
        t['edits']={'backward':{clock:dict(section=section,pattern='all',finish='turnback',hold_seconds=75)}}
        for direction in ('forward','backward'):
            g=create_game(d,d['recommended_train'],direction=direction)
            w=g.world
            source=w.other if direction=='forward' else w
            a=next(v for v in source.services if v.name.endswith(clock))
            self.assertEqual(a.origin['name'],'南港展覽館')
            self.assertEqual(a.schedule[-1][-1],'亞東醫院')
            self.assertNotIn('海山',[r[-1] for r in a.schedule])
            self.assertEqual(a.return_trip.origin['name'],'亞東醫院')
            self.assertEqual(a.return_trip.schedule[-1][-1],'南港展覽館')
            self.assertTrue(any(v.schedule[-1][-1]=='頂埔' for v in source.services))
            self.assertEqual(len(a.schedule),18)
            self.assertEqual(restore(g).world.state(),w.state())

    def test_origin_during_platform_dwell(self):
        w=create_game(dispatch(services=[short(offset=110)],auto_adjust=True,opposing=False)).world
        self.assertEqual(w.services[0].offset,139)
        self.assertTrue(any('始發股道' in v['reason'] for v in w.changes))

    def test_sample_in_both_directions(self):
        sample=ROOT/'routes/example/營運與天氣/區間車折返與待避.json'
        for direction in ('forward','backward'):
            g=create_game(json.loads(sample.read_text(encoding='utf-8')),direction=direction)
            g.s=g.route.length+1000
            w=g.world
            self.assertEqual(len(w.columns),7)
            run(w,1050)
            self.assertTrue(all(a.motion.status=='finished' for a in w.services+w.other.services))

    def test_invalid(self):
        for kw in [dict(section=['station0','station0']),dict(section=RANGE[::-1]),
                   dict(section=['bad','station3']),dict(finish='???'),
                   dict(finish='turnback',hold_seconds=-1),dict(finish='turnback')]:
            with self.assertRaises(ValueError):
                create_game(dispatch(services=[short(**kw)],opposing=False))
