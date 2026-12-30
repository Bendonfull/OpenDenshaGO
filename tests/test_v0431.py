"""Closing speed, virtual blocks, station location and real platform passes."""
import unittest
from engine import create_game
from simulation_world import Motion
from traffic_guidance import location
from test_v040 import lamp
from test_v0401 import sample
from test_v0411 import restore
from test_v0412 import run


def corridor(system='ATC'):
    data=dict(name='新幹線間隔測試',global_limit=300,
        segments=[dict(length=45000)],start_station=dict(name='甲',center=500,platform=450),
        stations=[dict(name='乙',center=44000,arrival=960,dwell=20,platform=450)],
        safety=dict(system=system,aspect_speeds=dict(yellow=70,double_yellow=170,yellow_green=230)),
        traffic=dict(enabled=True,opposing=False,auto_adjust=False,block_m=400,
                     services=[dict(name='慢車',offset=60)]),objects=[])
    for x in (7250,14500,21750,29000,36250):lamp(data,x)
    g=create_game(data,'n700s')
    g.s=21750-10000-g.train['length']
    g.v=285/3.6
    a=g.world.services[0]
    a.motion=Motion(s=21749,v=60/3.6,status='running')
    g.world.observe()
    return g,a


class Approach(unittest.TestCase):
    def test_slow_leader_crossing_sparse_head(self):
        for system in ('ATC','ATS-P','ATP','ATS-S'):
            g,a=corridor(system)
            g.paused=False
            before=g.journal.seq
            for x in (21749,21751):
                a.motion.s=x
                g.world.observe()
                g.world.advance()
                g.safety.step()
                self.assertFalse(g.safety.emergency)
                self.assertGreaterEqual(g.safety.permitted,285)
                self.assertEqual(g.world.guard,0)
                self.assertEqual(g.world.approach['stage'],'prepare')
            self.assertEqual(g.journal.seq,before+1)
            lamps={obj['s']:obj['aspect'] for obj in g.safety.signals}
            self.assertEqual(lamps[21750],'red')
            self.assertEqual(lamps[14500],'green')
            a.motion.v=g.v+1
            g.world.protect()
            self.assertIsNone(g.world.approach)
            a.motion.v=60/3.6
            g.s+=2700
            g.world.protect()
            self.assertEqual(g.world.approach['stage'],'brake')
            self.assertGreater(g.world.guard,0)
            self.assertFalse(g.safety.emergency)

    def test_real_red_retains_eb(self):
        g,a=corridor()
        from dynamic_signals import set_signal
        set_signal(g,'L14500','red')
        g.safety.step()
        self.assertTrue(g.safety.emergency)
        self.assertEqual(g.safety.target['id'],'L14500')

    def test_keep_power_behind_stopped_leader(self):
        g,a=corridor()
        g.paused=False
        a.motion.v=0
        g.notch=7
        first_guard=None
        a.motion=Motion(status='dwell',s=21750,v=0,release=600)
        for k in range(3300):
            g.tick(.1)
            self.assertFalse(g.safety.emergency,(k,g.safety.reason,g.v))
            if g.world.guard and not first_guard:first_guard=g.t
            if g.v<.01:break
        self.assertIsNotNone(first_guard)
        self.assertGreater(first_guard,5)
        self.assertLess(g.s,21750-a.length-12)
        self.assertLess(g.v,.01)


class TimetableGuidance(unittest.TestCase):
    def test_location_forward_and_reverse(self):
        for d in ['forward','backward']:
            g=create_game(sample(opposing=False),direction=d)
            a=g.world.services[0]
            p,_,_,_,name=a.schedule[0]
            a.motion=Motion(status='running',s=p-15,v=3)
            self.assertEqual(location(a),'駛入 '+name+' 中')
            a.motion=Motion(status='dwell',s=p,index=1)
            self.assertEqual(location(a),name+' 停靠')
            a.motion=Motion(status='running',s=p+30,index=1,v=10)
            self.assertEqual(location(a),'從 '+name+' 駛離')
            a.motion.s=(p+a.schedule[1][0])/2
            self.assertEqual(location(a),name+' → '+a.schedule[1][-1]+' 區間')

    def test_pass_plan_and_live_release(self):
        g=create_game(sample())
        w=g.world
        notice=w.state()['notices'][0]
        self.assertEqual((notice['kind'],notice['station'],notice['train']),('pass','橋頭','普通 101'))
        self.assertEqual(restore(g).world.state()['notices'],w.state()['notices'])
        g.index=2
        self.assertNotIn(notice,w.state()['notices'])
        self.assertEqual(create_game(sample(overtake=False)).world.state()['notices'],[])

    def test_wait_then_depart_after_tail(self):
        d=sample(opposing=False,auto_adjust=False,services=[dict(name='快車',offset=10,pattern='express')])
        g=create_game(d)
        w=g.world
        a=w.services[0]
        self.assertEqual(w.state()['notices'][0]['kind'],'wait')
        g.s=g.target()['stop']
        g.t=w.now=104
        g.paused=False
        g.station_action()
        a.motion=Motion(status='running',s=g.s-200,v=16)
        run(w,20)
        self.assertGreater(a.motion.s,g.s)
        self.assertTrue(w.state()['notices'][0]['live'])
        g.station_action()
        self.assertTrue(g.doors)
        self.assertIn('快車',g.message)
        run(w,5)
        self.assertIsNone(w.wait_for_pass())
        g.station_action()
        self.assertFalse(g.doors)
        self.assertEqual(w.state()['notices'],[])
