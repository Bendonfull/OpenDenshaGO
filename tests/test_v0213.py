import copy, unittest
from engine import TRAINS, Game, ReverseRoute, curve_group_boundaries
from test_v0211 import route


class TrainCurveBands(unittest.TestCase):
    def test_reference_speeds(self):
        for speed,expected in [(70,(400,1000,2500)),(80,(400,1000,2500)),
                               (120,(900,2250,5625)),(130,(1056.25,2640.625,6601.5625)),
                               (140,(1225,3062.5,7656.25)),(300,(5625,14062.5,35156.25)),
                               (320,(6400,16000,40000))]:
            with self.subTest(speed=speed):
                self.assertEqual(curve_group_boundaries(dict(vmax=speed)),expected)

    def test_all_trains_boundaries_and_reverse(self):
        for train in TRAINS.values():
            for boundary in curve_group_boundaries(train):
                with self.subTest(train=train['name'],boundary=boundary):
                    speed = train['vmax']
                    model = dict(train, curve=None, lateral=(.88 * speed / 3.6)**2 / boundary)
                    r = route([(1000, boundary, None), (3000, boundary*.7, None)])
                    values = r.effective_limits(model)
                    self.assertGreater(values[0], values[1])
                    self.assertEqual(values[1:], [values[1]]*(len(values)-1))
                    self.assertEqual(ReverseRoute(r).effective_limits(model), list(reversed(values)))
                    same = route([(1000, boundary*1.25, None), (3000, boundary, None)])
                    self.assertGreater(same.raw_speed_limit(500, model), same.raw_speed_limit(1500, model))
                    self.assertEqual(same.effective_limits(model), [same.raw_speed_limit(1500, model)]*len(same.segments))

    def test_high_speed_curve_split_and_cache_after_train_switch(self):
        r=route([(2000,6000,None),(2000,3000,None)])
        for key in ('metro','hsr','shinkansen','n700s','metro','hsr'):
            t=TRAINS[key];values=r.effective_limits(t)
            if key in ('hsr','n700s'):
                self.assertGreater(values[0],values[1])
                self.assertEqual(values[0],r.raw_speed_limit(1000,t))
                self.assertFalse(r.speed_events(t)[0]['release'])
                self.assertEqual(r.speed_events(t)[0]['s'],2000)
            else:
                self.assertEqual(values[0],values[1])

    def test_conventional_rail_split(self):
        r=route([(2000,1500,None),(2000,900,None)])
        for key in ('tra','emu900','e259','puyuma'):
            t=TRAINS[key]
            self.assertGreater(r.speed_limit(1000,t),r.speed_limit(3000,t))

    def test_no_limit_raised_and_input_preserved(self):
        r=route([(1000,7000,60),(1000,1500,None),(2000,-900,25)])
        original=copy.deepcopy(r.data)
        for t in TRAINS.values():
            for seg,limit in zip(r.segments,r.effective_limits(t)):
                self.assertLessEqual(limit,r.raw_speed_limit((seg['s']+seg['end'])/2,t))
            self.assertEqual(curve_group_boundaries(t),curve_group_boundaries(dict(t,curve=None)))
        self.assertEqual(r.data,original)

    def test_state_reports_current_train_boundaries(self):
        r=route([(4000,0,None)])
        for key in ('metro','tra','hsr','n700s','shinkansen'):
            g=Game(r,key)
            self.assertEqual(g.state()['curve_group_boundaries_m'],curve_group_boundaries(g.train))


if __name__=='__main__':unittest.main()
