"""Storage moves and incident-adjusted scoring use the same clock after resume."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import create_game
from test_v026 import route,event
from test_v0411 import restore
from test_v0412 import run

ROOT=Path(__file__).resolve().parents[1]/'routes'


def example():
    return json.loads((ROOT/'example/營運與天氣/中央儲車軌折返.json').read_text(encoding='utf8'))


def scenario(kind,stop=True):
    d=route()
    d['stations'][0]['stop_enabled']=stop
    d['traffic']=dict(enabled=True,opposing=False,auto_adjust=False,services=[dict(name='後車',offset=30)])
    d['event_definitions']=[dict(id='dispatch',kind=kind,station_id=d['stations'][0]['id'],
        extra_dwell_seconds=120,announce_m=10000,trigger=dict(type='time',seconds=0))]
    g=create_game(d)
    g.t=1
    g.paused=False
    with patch.object(g.incidents.rng,'choice',return_value=600):g.incidents.update()
    return g


def arrive(g,late=0):
    g.paused=False
    g.s=g.target()['stop']
    g.t=g.stop_arrival=g.target().get('operational_arrival',g.target()['scheduled_arrival'])+late
    g.v=0
    g.station_action()


class IncidentScore(unittest.TestCase):
    def test_ten_minutes_skip_clock_resume_and_ai(self):
        g=scenario('temporary_hold')
        st=g.route.stations
        self.assertEqual([s['scheduled_arrival'] for s in st],[200,400,700])
        self.assertEqual([s.get('operational_arrival',s['scheduled_arrival']) for s in st],[200,990,1290])
        arrive(g)
        self.assertEqual(g.release,800)
        g.command('skip_dwell')
        self.assertEqual(g.t,795)
        w=g.world
        w.obstructed(w.services[0],100,station=0)
        w.obstructed(w.services[0],100,front=True,station=0)
        self.assertEqual(w.impact()['seconds'],0)
        h=restore(g)
        for game in [g,h]:
            game.paused=False
            game.t=game.release
            game.station_action()
            game.route.stations[1]['predicted_arrival']=1100
            arrive(game)
            self.assertEqual(game.results[-1]['score'],100)
            self.assertEqual(game.results[-1]['scheduled_arrival'],400)
            self.assertEqual(game.results[-1]['time_delta'],0)
            game.t=game.release
            game.station_action()
            arrive(game,60)
            self.assertEqual(game.results[-1]['score'],70)
            self.assertEqual(game.results[-1]['time_delta'],60)
            game.world.now=game.t
            game.world.obstructed(game.world.services[0],30,station=2)
            self.assertEqual(game.world.impact()['penalty'],3)

    def test_pass_converted_to_stop(self):
        g=scenario('temporary_hold',False)
        a,b,c=g.route.stations
        self.assertGreater(a['operational_arrival'],200)
        self.assertGreater(b['operational_arrival'],1000)
        self.assertEqual(c['operational_arrival']-b['operational_arrival'],300)
        arrive(g)
        g.t=g.release
        g.station_action()
        arrive(g)
        self.assertEqual([x['score'] for x in g.results],[100,100])

    def test_skip_and_early_target(self):
        g=scenario('skip_stop')
        self.assertFalse(g.target()['stop_enabled'])
        self.assertLess(g.target()['operational_arrival'],200)
        g.s=g.target()['stop']
        g.v=10;g.t=g.target()['operational_arrival']
        g.tick(.01)
        self.assertTrue(g.results[0]['passed'])
        self.assertEqual(g.results[0]['score'],100)
        self.assertLess(g.target()['operational_arrival'],390)
        self.assertEqual(g.target()['scheduled_arrival'],400)
        arrive(g)
        self.assertEqual(g.results[-1]['score'],100)

    def test_extension(self):
        g=scenario('extended_dwell')
        self.assertEqual(g.route.stations[1]['operational_arrival'],520)
        arrive(g)
        self.assertEqual(g.release,330)
        g.t=g.release
        g.station_action()
        arrive(g)
        self.assertEqual(g.results[-1]['time_delta'],0)

    def test_clearance_after_slow_zone(self):
        d=route()
        d['traffic']=dict(enabled=True,opposing=False,auto_adjust=False,services=[dict(name='後車',offset=30)])
        d['event_definitions']=[event(speed_kmh=10,end_s=1700,precondition='always')]
        g=create_game(d)
        g.t=1;g.s=700
        g.incidents.update()
        g.s=1900
        g.incidents.update()
        delay=g.route.stations[0]['operational_delay_seconds']
        self.assertGreater(delay,100)
        w=g.world
        w.now=140+delay
        w.obstructed(w.services[0],30)
        self.assertEqual(w.impact()['penalty'],0)
        w.now+=90
        w.obstructed(w.services[0],30)
        self.assertEqual(w.impact()['penalty'],3)

    def test_caps_overlap_and_withdrawal(self):
        d=route()
        d['event_definitions']=[event(id=str(n),speed_kmh=n,end_s=2300,precondition='always') for n in (10,15)]
        g=create_game(d)
        g.t=1;g.s=700
        g.incidents.update()
        x,y=g.incidents.speed_limits()
        st=g.route.stations[0]
        delay=st['operational_delay_seconds']
        self.assertGreater(delay,0)
        self.assertEqual(y['speed_preview']['0'],0)
        g.incidents._complete(x)
        self.assertTrue(0<st['operational_delay_seconds']<delay)
        g.incidents._complete(y)
        self.assertEqual(st['operational_arrival'],200)


class Storage(unittest.TestCase):
    def test_park_exit_restore(self):
        g=create_game(example())
        w=g.world
        a=w.services[0]
        b=a.return_trip
        self.assertEqual(a.storage['key'],'B2-2')
        for count,vehicle,phase in [(50,a,'entry'),(50,a,'park'),(40,b,'exit')]:
            run(w,count)
            self.assertEqual(vehicle.motion.yard,phase)
            self.assertIn('B2-2 L2',w.control.locks)
            self.assertEqual(vehicle.view()['shunt']['phase'],phase)
            h=restore(g)
            self.assertEqual(h.world.state(),w.state())
            if phase=='park':
                self.assertEqual(vehicle.motion.v,0)
                self.assertAlmostEqual(vehicle.motion.s-vehicle.length/2,1500)
        run(w,70)
        self.assertFalse(b.motion.yard)
        self.assertNotIn('B2-2 L2',w.control.locks)
        run(w,120)
        self.assertEqual(b.motion.status,'finished')

    def test_blocked_and_too_short(self):
        g=create_game(example())
        a=g.world.services[0]
        g.s=1170
        run(g.world,20)
        self.assertFalse(a.motion.yard)
        self.assertEqual(a.motion.control,'待儲車軌放行')
        g.s=320
        run(g.world,5)
        self.assertEqual(a.motion.yard,'entry')
        d=example()
        d['segments'][1]['length']=210
        d['segments'][2]['length']+=290
        self.assertIsNone(create_game(d).world.services[0].storage)

    def test_mid_service_start(self):
        for seconds,phase in [(50,'entry'),(110,'park'),(140,'exit')]:
            d=example()
            d['traffic']['services'][0]['offset']-=seconds
            d['traffic']['services'].append(dict(name='早班',offset=-2100))
            w=create_game(d).world
            a=next(x for x in w.services if x.return_trip)
            self.assertIn(phase,[a.motion.yard,a.return_trip.motion.yard])
            run(w,320)
            self.assertEqual(a.return_trip.motion.status,'finished')

    def test_bannan_both_sidings(self):
        d=json.loads(next(ROOT.glob('*板南*.json')).read_text(encoding='utf8'))
        ss=[d['start_station']]+d['stations']
        for idx,direction in [(4,'forward'),(13,'backward')]:
            bounds=[s['id'] for s in ss[idx:idx+2]]
            row=dict(name='折返測試',train='c341',offset=1,section=bounds,finish='turnback',hold_seconds=35,dwell=10)
            d['traffic'].update(mode='manual',opposing_mode='manual',services=[],auto_adjust=False,opposite_services=[row])
            w=create_game(d,'c341',direction=direction).world
            a=w.other.services[0]
            self.assertIsNotNone(a.storage)
            phases=set()
            for _ in range(100):
                run(w,5)
                phases.update([a.motion.yard,a.return_trip.motion.yard])
            self.assertTrue({'entry','park','exit'}<=phases)
            self.assertEqual(a.return_trip.motion.status,'finished')
