"""Shared-clock traffic regression. No network, browser or external tiles needed."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from engine import create_game,continue_service
from drive_saves import DriveSaves
from dynamic_signals import set_signal
from simulation_world import ACTIVE,GAP,Motion
from test_operating033 import timed_route,finish


def line(*offsets,system='off',length=9000):
    d=timed_route(length)
    for st in d['stations']:
        st.update(arrival=round(st['center']/17+20),dwell=15,stop_enabled=True)
    d['traffic']=dict(enabled=bool(offsets),services=[dict(name='T'+str(i),offset=x) for i,x in enumerate(offsets)])
    d['safety']=dict(system=system)
    return d


def lamp(d,pos,aspect='green',control='automatic'):
    d['objects'].append(dict(id='L'+str(pos),kind='signal',type='block',s=pos,height=3,side='left',
                              name='閉塞 '+str(pos),aspect=aspect,control=control,direction='forward'))


def tick(g,n):
    for _ in range(n):g.tick(.1)


class Traffic(unittest.TestCase):
    def test_old_json_and_disabled(self):
        d=line()
        g=create_game(d)
        del d['traffic']
        h=create_game(d)
        for train in (g,h):
            train.paused=False;train.notch=4;tick(train,50)
        self.assertEqual((g.t,g.s,g.v),(h.t,h.s,h.v))
        self.assertFalse(h.state()['traffic']['enabled'])

    def test_common_clock_and_schedule(self):
        d=line(-60,20)
        d['traffic']['services'][0].update(pattern='custom',stops=['a'],dwell=12)
        g=create_game(d)
        a,b=g.world.services
        self.assertEqual([r[1] for r in a.schedule],[True,False,True])
        x=a.motion.s
        tick(g,30)
        self.assertEqual(a.motion.s,x)
        g.paused=False;tick(g,1200)
        self.assertEqual(b.motion.status,'waiting')
        self.assertGreater(a.motion.s,x)
        self.assertGreaterEqual(a.motion.index,1)
        self.assertAlmostEqual(g.world.now,g.t)
        g.doors=True;g.release=g.t+35
        g.command('skip_dwell')
        self.assertAlmostEqual(g.world.now,g.t)
        self.assertEqual(g.state()['traffic']['clock'],g.state()['clock'])

    def test_ai_dwell_pass_terminal_and_clear(self):
        d=line(-40)
        d['stations'][0]['stop_enabled']=False
        g=create_game(d)
        a=g.world.services[0]
        seen=set()
        g.paused=False
        for _ in range(7300):
            g.tick(.1)
            m=a.motion
            if m.status=='dwell':
                self.assertEqual(m.v,0)
                self.assertAlmostEqual(m.s,a.schedule[m.index-1][0])
                self.assertGreaterEqual(m.release,a.schedule[m.index-1][2]+15)
                self.assertGreaterEqual(m.release,m.arrival+15)
                seen.add(m.index)
            if m.status=='finished':break
        self.assertEqual(seen,{2})
        self.assertEqual(m.status,'finished')
        self.assertIsNone(g.world.front)

    def test_all_protection_profiles_and_unoccupied_release(self):
        for system in ['ATS-S','ATS-P','ATC','ATP']:
            with self.subTest(system=system):
                d=line(-60,system=system)
                lamp(d,500);lamp(d,700);lamp(d,1000)
                g=create_game(d)
                a=g.world.services[0]
                a.motion=Motion(status='dwell',s=885,release=300)
                g.world.observe()
                set_signal(g,'L700','green')
                s=g.state()
                lamps={o['id']:o for o in s['wayside']}
                self.assertEqual(lamps['L700']['aspect'],'red')
                self.assertNotEqual(lamps['L500']['aspect'],'green')
                self.assertTrue(any(t['kind']=='traffic' for t in g.safety.targets))
                self.assertEqual(s['safety']['authority']['s'],700)
                a.motion.s=1200
                g.world.observe()
                from safety_profiles import warning_sequence
                caution=warning_sequence(g.safety.config)['red']
                self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='L700')['aspect'],caution)
                a.motion.status='finished';g.world.observe();g.state()
                self.assertFalse(any(t['kind']=='traffic' for t in g.safety.targets))
                self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='L700')['aspect'],'green')

    def test_rear_clears_full_block_and_player_guard(self):
        g=create_game(line(-60))
        a=g.world.services[0]
        a.motion=Motion(status='dwell',s=925,release=400)
        g.world.observe()
        self.assertEqual(g.world.target()['s'],400)
        g.notch=5;g.paused=False
        tick(g,380)
        self.assertEqual(g.world.guard,8)
        self.assertLess(g.s,400)
        self.assertEqual(g.v,0)
        a.motion.s=945;g.world.observe()
        self.assertEqual(g.world.target()['s'],796)  # rear clearance still governs
        a.motion.s=970;g.world.observe()
        self.assertEqual(g.world.target()['s'],800)
        tick(g,10)
        self.assertGreater(g.v,0)

    def test_follower_waits_reverse_micro_adjustment(self):
        g=create_game(line(0))
        g.paused=False
        a=g.world.services[0]
        tick(g,10);self.assertIsNone(a.motion.actual_start)
        g.s=960
        tick(g,900)
        self.assertEqual(a.motion.status,'held')
        self.assertLessEqual(a.motion.s,800)
        g.reverse=True;g.notch=1
        tick(g,600)
        self.assertGreaterEqual(g.s-g.train['length']-a.motion.s,GAP-.001)
        self.assertEqual(g.v,0)

    def test_red_lamp_holds_ai_then_opens(self):
        d=line(-70)
        lamp(d,900,'red','manual')
        g=create_game(d);g.paused=False
        a=g.world.services[0]
        tick(g,120)
        self.assertLess(a.motion.s,900)
        self.assertEqual(a.motion.status,'held')
        set_signal(g,'L900','green')
        tick(g,150)
        self.assertGreater(a.motion.s,900)

    def test_restored_ai_clock_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'db'
            g=create_game(line(-60,10))
            store=DriveSaves(path)
            store.save(g,force=True,wait=True)
            start=g.world.snapshot()
            g.paused=False;tick(g,175)
            store.save(g,force=True,wait=True);store.close()
            store=DriveSaves(path)
            try:
                h=store.load(store.slot(g))
                self.assertTrue(h.paused)
                self.assertEqual(h.world.snapshot(),g.world.snapshot())
                h.paused=False;tick(h,30);tick(g,30)
                self.assertEqual(h.world.snapshot(),g.world.snapshot())
                self.assertEqual(store.load(store.slot(g),point=0).world.snapshot(),start)
            finally:store.close()

    def test_turnback_restart_and_direction(self):
        d=line(-45,30)
        original=copy.deepcopy(d)
        g=create_game(d)
        finish(g)
        h=continue_service(g)
        self.assertEqual(h.route.direction,'backward')
        self.assertTrue(h.paused)
        self.assertEqual(h.world.now,0.)
        self.assertEqual(h.world.services[0].schedule[-1][-1],'起站')
        self.assertEqual(h.state()['traffic']['clock'],g.route.start_time+max(g.release,g.t))
        self.assertEqual(create_game(d).state()['traffic'],create_game(d).state()['traffic'])
        self.assertEqual(original,d)

    def test_real_traffic_counts(self):
        for total in (1,2,5,10,20):
            g=create_game(line(*[-60*i for i in range(1,total)],length=80000))
            g.paused=False;g.notch=3
            for i in range(25):
                tick(g,5)
                cars=[(a.motion.s,a.motion.s-a.length) for a in g.world.services if a.motion.status in ACTIVE]
                cars.append((g.s,g.s-g.train['length']))
                cars.sort()
                self.assertEqual(len(cars),total)
                self.assertTrue(all(a[0]+GAP<=b[1] for a,b in zip(cars,cars[1:])))

    def test_input_limits_and_mixed_stock(self):
        for row in [{'offset':True},{'offset':float('nan')},{'offset':-10**15},{'train':'invalid','offset':20}]:
            d=line(10);d['traffic']['services']=[row]
            with self.assertRaises(ValueError):create_game(d)
        self.assertEqual(len(create_game(line(*range(21))).world.services),21)
        with self.assertRaises(ValueError):create_game(line(*range(1025)))
        d=line(-65,50)
        d['traffic']['services'][0].update(train='wenhu',pace=120)
        a,b=create_game(d).world.services
        self.assertNotEqual(a.length,b.length)
        self.assertGreater(a.schedule[0][2]-a.offset,b.schedule[0][2]-b.offset)

if __name__=='__main__':unittest.main()
