"""A night speed test lifts service limits without modifying the rolling stock."""
import unittest
from unittest.mock import patch
from engine import TRAINS, Route, create_game, automatic_schedule, service_train
from environment import traction_demand
from test_v040 import line, lamp
from test_v0411 import restore


def track(length=9000):
    data=line(length=length,system='ATC')
    data.update(global_limit=285,curve_profile='tokaido_sanyo_n700')
    data['segments'][0]['limit']=230
    return data


def trial(data,vehicle='n700s',direction='forward',kind='test'):
    return create_game(data,vehicle,player_trip=dict(special=kind,direction=direction,departure=3600))


class SpeedTest(unittest.TestCase):
    def test_ceiling_applies_per_run_and_survives_save(self):
        d=track()
        g=trial(d)
        self.assertEqual(g.train['operating_max_kmh'],300)
        self.assertEqual(g.limit(),360)
        self.assertEqual(g.base_train['vmax'],360)
        self.assertEqual(g.traction.limits[-1],360)
        self.assertEqual(g.train['vmax'],restore(g).train['vmax'])
        g.environment.apply(replan=False)
        self.assertEqual(g.limit(),360)
        self.assertEqual(TRAINS['n700s']['vmax'],300)
        self.assertEqual(d['global_limit'],285)
        self.assertEqual(d['segments'][0]['limit'],230)
        normal=create_game(d,'n700s')
        self.assertEqual(normal.limit(),230)
        self.assertEqual(normal.train['vmax'],300)
        self.assertEqual(normal.base_train['vmax'],300)
        for k in ('extra','transfer','night'):
            h=trial(d,kind=k)
            self.assertEqual(h.train['vmax'],300)
            self.assertLessEqual(h.limit(),230)

    def test_each_train_uses_its_own_specification(self):
        d=track()
        d['_active_trip']=dict(special='test')
        d['global_limit']=None
        d['segments'][0]['limit']=None
        r=Route(d,editing=True)
        for key,model in TRAINS.items():
            with self.subTest(train=key):
                t=service_train(r,key)
                self.assertEqual(t['vmax'],model['theoretical_max_kmh'])
                self.assertEqual(r.train_speed_limit(500,t),t['vmax']//5*5)
                self.assertEqual(traction_demand(t,30),traction_demand(model,30))
        custom=dict(TRAINS['n700s'],theoretical_max_kmh=435,
                    power_notch_limits_kmh=[38,81,125,170,215,260,435])
        with patch.dict(TRAINS,{'experimental':custom}):
            self.assertEqual(trial(track(),'experimental').limit(),435)

    def test_curve_cant_and_signal_still_apply(self):
        d=track(6000)
        d['segments'][0].update(radius=2500,cant_mm=200)
        for direction in ('forward','backward'):
            g=trial(d,direction=direction)
            self.assertEqual(g.limit(),270)
            self.assertLess(g.route._curve_speed_limit(2500,g.train,0),270)
        d=track()
        lamp(d,1500,'red','manual')
        g=trial(d)
        self.assertEqual(g.limit(),360)
        self.assertLess(g.safety.permitted,180)

    def test_atc_and_automatic_driving_above_300(self):
        g=trial(track(60000))
        self.assertEqual(g.safety.permitted,360)
        self.assertEqual(g.safety.authority.code_limit(),360)
        g.set_autopilot(True,True)
        g.v=299/3.6
        for _ in range(2000):g.tick(.01)
        self.assertGreater(g.v*3.6,300)
        self.assertLessEqual(g.v*3.6,360)
        self.assertEqual(g.safety.emergency_interventions,0)
        self.assertFalse(g.failure)
        g.set_autopilot(False)
        g.v=359.9/3.6
        g.notch=7
        for _ in range(200):g.tick(.01)
        self.assertAlmostEqual(g.v*3.6,360,places=5)
        self.assertEqual(g.overspeed,0)
        self.assertEqual(g.safety.emergency_interventions,0)

    def test_schedule_uses_test_cap(self):
        g=trial(track(60000))
        plan=automatic_schedule(g.route.data,'n700s',recompute=True,_route=g.route)
        self.assertGreater(plan['legs'][1]['pass_speed_kmh'],300)
        self.assertLessEqual(plan['legs'][1]['pass_speed_kmh'],360)
        self.assertAlmostEqual(sum(x['minimum_seconds'] for x in plan['legs']),g.trip['reference_seconds'],delta=.1)


if __name__=='__main__':unittest.main()
