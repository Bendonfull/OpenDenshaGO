import unittest
from engine import Game, ReverseRoute, TRAINS
from test_v0211 import route


class ReleasePositions(unittest.TestCase):
    def game(self, parts):
        return Game(route([(length, 0, speed) for length, speed in parts]))

    def test_example_and_pending_release_after_front_passes_boundary(self):
        g=self.game([(2000,50),(2000,80)])
        g.s=838
        e=g.state()['restrictions'][0]
        self.assertEqual((e['limit'],e['distance'],e['release']),(80,1162+g.train['length'],True))
        g.s=2001
        self.assertEqual(g.limit(),50)
        self.assertEqual(g.state()['restrictions'][0]['distance'],g.train['length']-1)
        g.s=2000+g.train['length']
        self.assertEqual(g.limit(),80)
        self.assertEqual(g.state()['restrictions'],[])

    def test_new_gap_boundary_and_actual_limit(self):
        length=TRAINS['metro']['length']
        for gap,held in [(2*length-.01,True),(2*length,False),(2*length+.01,False)]:
            with self.subTest(gap=gap):
                g=self.game([(1000,50),(gap,80),(3000-gap,40)])
                g.s=900
                events=g.state()['restrictions']
                self.assertEqual(len([e for e in events if e['release']]),0 if held else 1)
                self.assertAlmostEqual(events[-1]['distance'],100+gap)
                g.s=1000+length+.001
                self.assertEqual(g.limit(),50 if held else 80)
                g.s=1000+gap
                self.assertEqual(g.limit(),40)

    def test_multiple_rises_each_delayed_once(self):
        g=self.game([(1000,40),(80,55),(2920,80)])
        g.s=900
        self.assertEqual([(e['distance'],e['limit']) for e in g.state()['restrictions']],
                         [(241,55),(321,80)])
        for s,limit in [(1140.99,40),(1141,55),(1220.99,55),(1221,80)]:
            g.s=s;self.assertEqual(g.limit(),limit)

    def test_suppression_cascades_without_fake_rises(self):
        g=self.game([(1000,30),(200,80),(100,50),(2700,20)])
        g.s=900
        self.assertEqual([(e['distance'],e['limit']) for e in g.state()['restrictions']],[(400,20)])
        for s in (1050,1190,1250):
            g.s=s;self.assertEqual(g.limit(),30)

    def test_reverse_and_train_length_cache(self):
        r=self.game([(2000,80),(2000,40)]).route
        r=ReverseRoute(r)
        for length in (34.45,141,404.7):
            t=dict(TRAINS['metro'],length=length)
            events=r.speed_events(t)
            self.assertAlmostEqual(events[0]['s'],2000+length)
            self.assertEqual(r.train_speed_limit(2000+length-.001,t),40)
            self.assertEqual(r.train_speed_limit(2000+length,t),80)

    def test_horizon_uses_shifted_location_and_excludes_beyond_route(self):
        g=self.game([(6000,50),(2000,80)])
        g.s=1000
        self.assertEqual(g.state()['restrictions'],[])
        g.s+=g.train['length']
        self.assertEqual(g.state()['restrictions'][0]['distance'],5000)
        g=self.game([(3900,50),(100,80)])
        g.s=3500
        self.assertEqual(g.state()['restrictions'],[])


if __name__=='__main__':unittest.main()
