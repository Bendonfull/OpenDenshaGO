"""Independent berths, ordered departures and the real Nozomi 11 pass."""
import unittest
from engine import create_game
from simulation_world import Motion
from test_v0401 import sample
from test_v0411 import restore
from test_v0432 import route


def platform_case():
    data=sample(services=[dict(name='先發車',offset=-65,dwell=55)],opposing=False)
    g=create_game(data)
    g.paused=False
    w=g.world
    a=w.services[0]
    pos,_,due,dwell,_=a.schedule[0]
    a.motion=Motion(s=pos,index=1,status='dwell',arrival=due,release=due+dwell)
    g.s=g.target()['stop']+.2
    g.t=w.now=due+dwell
    w.observe()
    return g,w,a


class OrderedExit(unittest.TestCase):
    def test_exit_guard_and_saved_reservation(self):
        g,w,a=platform_case()
        g.station_action()
        self.assertTrue(g.doors)
        w.step(.1)
        g.t=w.now
        w.observe()
        self.assertGreater(a.motion.v,0)
        self.assertEqual(a.motion.exit_station,0)
        self.assertEqual(w.wait_for_exit(),a.name)
        self.assertEqual(w.target()['id'],'exit:'+a.name)
        edge=w.control.spans[g.route.stations[0]['center']][2]
        self.assertEqual(w.constrain(edge+10,5),(edge,0.))
        loaded=restore(g)
        loaded.command("pause")
        for game in [g,loaded]:
            world=game.world
            self.assertEqual(world.wait_for_exit(),a.name)
            self.assertEqual(world.exit_lock,(edge,a.name))
            game.release=game.t
            game.station_action()
            self.assertTrue(game.doors)
            self.assertIn('出清匯流區',game.message)
            for _ in range(1000):
                world.step(.1)
                if not world.wait_for_exit():break
            world.observe()
            self.assertIsNone(world.exit_lock)
            self.assertGreater(world.services[0].motion.s-world.services[0].length,
                               world.control.spans[game.route.stations[0]['center']][3])
            game.t=world.now
            game.station_action()
            self.assertFalse(game.doors)
            self.assertEqual(world.impact()['seconds'],0)

    def test_later_train_or_manual_order_must_wait(self):
        for mode in ['later','manual','overrun','same']:
            with self.subTest(mode=mode):
                g,w,a=platform_case()
                if mode=='manual':
                    a.motion.order_at=0
                    a.motion.order_seconds=30
                if mode=='later':
                    w.now=g.t=a.motion.release=150
                if mode=='overrun':g.s=w.control.spans[g.route.stations[0]['center']][2]+1
                if mode=='same':
                    a.tracks[0]=g.route.stations[0]['station_scene']['resolved_tracks'][g.route.direction]
                    self.assertFalse(a.parked(g.route))
                    self.assertFalse(w.parallel_departure(a))
                    continue
                w.step(.1)
                self.assertEqual(a.motion.status,'dwell')
                self.assertEqual(a.motion.exit_station,-1)

    def test_shinagawa_skip_and_odawara_pass(self):
        data=route('東海道・山陽')
        g=create_game(data,'n700s',player_trip=dict(day='平日',direction='forward',key='07:30'))
        self.assertEqual(g.route.data['_active_trip']['name'],'のぞみ11号')
        w=g.world
        a=w.control.fleet['こだま805号']
        self.assertEqual(w.state()['notices'][0]['station'],'小田原')
        self.assertEqual(a.schedule[0][2:4],(180,60))
        # Feed cab positions continuously. The AI uses the actual two-way
        # timetable and physics, including the accelerated dwell clock.
        def move(until,end,through=False):
            start,t0=g.s,w.now
            while w.now<until-1e-7:
                dt=min(.5,until-w.now)
                f=(w.now+dt-t0)/(until-t0)
                ratio=(f*f/.19 if f<.1 else (f-.05)/.95) if through else f*f*(3-2*f)
                s=start+(end-start)*ratio
                g.v=(s-g.s)/dt
                g.s=s
                g.t=w.now+dt
                w.step(dt)
            w.observe()
            if not through:g.v=0

        g.paused=False
        move(270,g.target()['stop']+.1)
        self.assertEqual(a.motion.status,'running')
        self.assertEqual(a.motion.release,240)
        self.assertGreater(a.motion.s,g.s)
        self.assertNotIn(a.name,w.impacts)
        g.station_action()
        self.assertTrue(g.doors)
        g.command('skip_dwell')
        self.assertEqual(g.t,415)
        self.assertIsNone(w.wait_for_exit())
        self.assertEqual(w.front[1],a.name)
        g.t=g.release
        w.skip()
        g.station_action()
        self.assertFalse(g.doors)
        move(1020,g.target()['stop'])
        self.assertEqual(a.motion.index,2)
        self.assertEqual(a.motion.release,900)
        self.assertGreater(a.motion.s,g.s)
        g.station_action()
        g.command('skip_dwell')
        g.t=g.release
        w.skip()
        g.station_action()
        self.assertEqual(w.state()['notices'][0]['station'],'小田原')
        move(1942,a.schedule[2][0],through=True)
        self.assertEqual(a.motion.status,'dwell')
        self.assertEqual(a.motion.index,3)
        self.assertEqual(a.motion.yield_to,'')
        for _ in range(20):
            g.s+=g.v*.5
            g.t+=.5
            w.step(.5)
        self.assertEqual(w.passes,1)
        self.assertEqual(a.motion.served,[''])
        self.assertNotIn(a.name,w.impacts)
        self.assertEqual(w.impact()['penalty'],0)
