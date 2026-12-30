"""Range sampling, weather/shelter physics and immutable punctuality baselines."""
import copy
import json
import random
import unittest

from engine import create_game,Route,ReverseRoute,TRAINS,automatic_schedule
from environment import settings,vehicle_model,exchange,planning_train,at_position,brake_acceleration
from route_objects import inspect_route
from track_environment import exposure_profile
from braking import BrakeAdvisor
from test_v031 import route,stop_at
from test_safety030 import run


def ranges(lo=10,hi=20,unit='count'):
    return {p:dict(boarding=dict(unit=unit,min=lo,max=hi),alighting=dict(unit='count',min=0,max=0)) for p in ('normal','peak','offpeak')}


def sheltered(weather='heavy_rain',system='ATP'):
    d=route(weather,mode='fixed',load=200,system=system)
    d['segments']=[dict(id='out1',length=2000,radius=0,mode='absolute',z_start=-1,z_end=-1),
                   dict(id='in',length=4000,radius=0,mode='underground',offset=-1),
                   dict(id='out2',length=2000,radius=0,mode='absolute',z_start=-1,z_end=-1)]
    d['environment']['adhesion']='low'
    return d


class Passengers0312(unittest.TestCase):
    def test_range_count_draws_include_both_bounds_and_are_sampled(self):
        d=route();d['environment']['passengers']['ranges']=ranges(10,20)
        c=settings(d);m=vehicle_model(TRAINS['metro'],c,'metro');rng=random.Random(42)
        results=[exchange(m,c,0,{},28800,rng=rng)['boarded'] for _ in range(200)]
        self.assertEqual(min(results),10);self.assertEqual(max(results),20)
        self.assertGreater(len(set(results)),8)

    def test_percent_precision_and_different_bases(self):
        d=route();r=ranges(10.01,10.01,'percent');r['normal']['alighting']=dict(unit='percent',min=25.01,max=25.01)
        d['environment']['passengers']['ranges']=r
        c=settings(d);m=vehicle_model(TRAINS['metro'],c,'metro')
        x=exchange(m,c,400,{},28800,rng=random.Random(1))
        self.assertEqual(x['boarded'],round(m['passenger_capacity']*.1001))
        self.assertEqual(x['alighted'],round(400*.2501))

    def test_periods_station_overrides_inherit_per_action(self):
        d=route();r=ranges(10,10);r['peak']['boarding']=dict(unit='count',min=100,max=100)
        r['offpeak']['boarding']=dict(unit='count',min=2,max=2)
        d['environment']['passengers'].update(ranges=r,demand='clock')
        c=settings(d);m=vehicle_model(TRAINS['metro'],c,'metro')
        for hour,want in ((6,10),(7,100),(9,10),(17,100),(19,10),(22,2),(25,2)):
            self.assertEqual(exchange(m,c,0,{},hour*3600,rng=random.Random(1))['boarded'],want)
        st=dict(passengers=dict(ranges={'peak':{'boarding':dict(unit='count',min=333,max=333)}}))
        self.assertEqual(exchange(m,c,0,st,8*3600)['boarded'],333)
        self.assertEqual(exchange(m,c,0,st,10*3600)['boarded'],10)

    def test_validation_rejects_inverted_fractional_counts_and_extra_decimals(self):
        invalid=[dict(unit='count',min=5,max=4),dict(unit='count',min=1.5,max=3),
                 dict(unit='percent',min=.001,max=1),dict(unit='percent',min=0,max=201),
                 dict(unit='oops',min=0,max=1),dict(unit='count',min=float('nan'),max=1)]
        for spec in invalid:
            d=route();d['environment']['passengers']['ranges']={'normal':{'boarding':spec}}
            with self.subTest(spec=spec),self.assertRaises(ValueError):create_game(d)
            self.assertFalse(inspect_route(d)['ok'])

    def test_forecasts_and_state_reads_never_consume_passenger_randomness(self):
        d=route();d['environment']['passengers']['ranges']=ranges(10,200)
        g=create_game(d);g.environment.passenger_rng.seed(12);before=g.environment.passenger_rng.getstate()
        for _ in range(3):g.state();planning_train(g.route,TRAINS['metro'],'metro');g.replan_environment()
        self.assertEqual(g.environment.passenger_rng.getstate(),before)
        stop_at(g);g.command('doors');self.assertNotEqual(g.environment.passenger_rng.getstate(),before)
        after=g.environment.passenger_rng.getstate();g.command('doors');g.state()
        self.assertEqual(g.environment.passenger_rng.getstate(),after)

    def test_capacity_terminal_and_passed_station_rules_still_apply(self):
        d=route();d['environment']['passengers']['ranges']=ranges(40000,40000)
        g=create_game(d);stop_at(g);g.command('doors')
        self.assertEqual(g.environment.passengers,g.environment.model['max_passengers'])
        self.assertGreater(g.environment.last_exchange['left_behind'],0)
        g.doors=False;stop_at(g,1);g.command('doors');self.assertEqual(g.environment.passengers,0)
        d['stations'][0]['stop_enabled']=False;g=create_game(d);before=g.environment.passenger_rng.getstate()
        g.s=g.route.stations[0]['center']+g.train['length']/2+1;g.paused=False;g.v=1;g.tick(.01)
        self.assertEqual(g.environment.passenger_rng.getstate(),before)

    def test_checker_uses_maximum_reachable_random_load(self):
        d=route(load=0);d['environment']['passengers']['ranges']=ranges(0,1980)
        d['environment']['vehicle_overrides']={'metro':dict(braking_force_kn=100,emergency_force_kn=150)}
        d['terrain']=[[0,105],[3500,105],[7000,0],[8000,0]]
        r=Route(d,editing=True);mean,_=planning_train(r,TRAINS['metro'],'metro')
        worst,_=planning_train(r,TRAINS['metro'],'metro',conservative=True)
        self.assertGreater(at_position(mean,5000)['brake'],at_position(worst,5000)['brake'])
        self.assertTrue(any(x.get('code')=='downhill_brake_capacity' and x.get('passengers')==1980 for x in inspect_route(d)['issues']))
        with self.assertRaises(ValueError):automatic_schedule(d)


class Weather0312(unittest.TestCase):
    def test_random_weather_changes_only_at_simulation_time_and_read_is_pure(self):
        d=route();d['environment']['weather_random']=dict(enabled=True,min_seconds=1,max_seconds=1,
                  weights=dict(clear=0,cloudy=0,light_rain=0,heavy_rain=1,fog=0))
        g=create_game(d);saved=copy.deepcopy(g.route.data);before=g.environment.weather_rng.getstate()
        for _ in range(5):g.state();g.tick(3)
        self.assertEqual(g.environment.weather,'clear');self.assertEqual(g.environment.weather_rng.getstate(),before)
        g.paused=False;run(g,1.01)
        self.assertEqual(g.environment.weather,'heavy_rain')
        self.assertEqual(g.environment.weather_history[0]['source'],'random')
        self.assertEqual(g.route.data,saved)

    def test_scripted_weather_wins_a_tie_and_future_draw_is_private(self):
        d=route();d['environment']['weather_random']=dict(enabled=True,min_seconds=1,max_seconds=1,
                  weights=dict(clear=0,cloudy=0,light_rain=0,heavy_rain=1,fog=0))
        d['environment']['weather_changes']=[dict(at=1,weather='fog')]
        g=create_game(d);self.assertNotIn('weather',{'seconds':g.environment.state()['next_random_seconds']})
        g.paused=False;run(g,1.01);self.assertEqual(g.environment.weather,'fog')
        self.assertEqual([x['source'] for x in g.environment.weather_history],['random','scheduled'])

    def test_invalid_random_weather_configuration(self):
        for patch in (dict(enabled='true'),dict(min_seconds=10,max_seconds=2),dict(enabled=True,weights={k:0 for k in ('clear','cloudy','light_rain','heavy_rain','fog')})):
            d=route();d['environment']['weather_random']=patch
            with self.assertRaises(ValueError):create_game(d)

    def test_deep_tunnels_are_dry_portals_are_mild_and_outdoors_wet(self):
        for weather in ('heavy_rain','fog'):
            for direction in ('forward','backward'):
                with self.subTest(weather=weather,direction=direction):
                    g=create_game(sheltered(weather),direction=direction);values=[]
                    for s in (1500,2200,4000,6050):
                        g.s=s;g.environment.apply_position();values.append(g.state()['environment'])
                    outside,portal,inside,partial=values
                    self.assertAlmostEqual(outside['adhesion_mu'],(.08 if weather=='heavy_rain' else .12)*.4)
                    self.assertAlmostEqual(inside['adhesion_mu'],.25*.4)
                    self.assertEqual(inside['rain'],0);self.assertEqual(inside['visibility_m'],5000)
                    self.assertGreater(portal['weather_exposure'],0);self.assertLess(portal['weather_exposure'],.2)
                    self.assertGreater(partial['weather_exposure'],0);self.assertLess(partial['weather_exposure'],1)
                    self.assertLess(len(json.dumps(g.state())),100000)

    def test_buried_absolute_profile_and_reverse_share_shelter_geometry(self):
        d=route();d['segments']=[dict(length=8000,radius=0,mode='absolute',z_start=5,z_end=5)]
        d['terrain']=[[0,0],[2000,0],[2500,20],[5500,20],[6000,0],[8000,0]]
        r=Route(d,editing=True);p=exposure_profile(r);reverse=exposure_profile(ReverseRoute(r))
        self.assertTrue(p.inside(4000));self.assertFalse(p.inside(1000))
        for s in (1000,2300,4000,5700,7000):self.assertAlmostEqual(p.factor(s),reverse.factor(r.length-s))

    def test_cross_portal_braking_prediction_matches_actual_integration(self):
        g=create_game(sheltered(system='off'));g.s=1900;g.v=20;g.notch=-8;g.paused=False;g.environment.apply_position()
        predicted=BrakeAdvisor(g.route,g.train)._predict_stop(g.s,g.v,brake_acceleration(g.train),1.)
        for _ in range(20000):
            g.tick(.01)
            if g.v==0:break
        self.assertEqual(g.v,0);self.assertAlmostEqual(g.s,predicted,delta=1)

    def test_continuous_protection_stops_across_portal_using_local_brakes(self):
        from route_objects import migrate
        for system in ('ATS-P','ATC','ATP'):
            with self.subTest(system=system):
                d=sheltered(system=system);d['objects']=[dict(id='stop',kind='signal',type='block',name='隧道內停止',s=2350,direction='both',control='manual',aspect='red')]
                g=create_game(migrate(d));g.s=1500;g.v=60/3.6;g.paused=False;g.notch=5
                for _ in range(20000):
                    g.tick(.01)
                    if g.v==0:break
                self.assertEqual(g.v,0);self.assertLess(g.s,2350);self.assertGreater(g.s,2000)
                self.assertFalse(g.failure);self.assertNotEqual(g.safety.last_reason,'passed_stop')

    def test_checker_rejects_rain_downhill_and_uphill_with_weather_evidence(self):
        d=route('heavy_rain',mode='fixed',load=200);d['environment']['adhesion']='low';d['terrain']=[[0,400],[8000,0]]
        check=inspect_route(d);self.assertFalse(check['ok'])
        self.assertTrue(any(x.get('code')=='downhill_brake_capacity' and x.get('weather')=='heavy_rain' for x in check['issues']))
        self.assertTrue(any(x.get('code')=='uphill_traction_capacity' for x in check['issues']))
        with self.assertRaises(ValueError):create_game(d)
        with self.assertRaises(ValueError):automatic_schedule(d)

    def test_checker_checks_possible_random_weather_and_sheltered_slope(self):
        d=route('clear',mode='fixed',load=200);d['terrain']=[[0,320],[8000,0]];d['environment']['adhesion']='low'
        self.assertTrue(inspect_route(d)['ok'])
        d['environment']['weather_random']=dict(enabled=True,weights=dict(heavy_rain=1))
        self.assertFalse(inspect_route(d)['ok'])
        d['segments'][0].update(mode='underground',offset=-1)
        self.assertTrue(inspect_route(d)['ok'])


class Timetable0312(unittest.TestCase):
    def test_weather_events_and_lateness_change_prediction_only(self):
        d=route();g=create_game(d);original=[s['arrival'] for s in g.route.stations];saved=copy.deepcopy(g.route.data)
        g.environment.set_weather('heavy_rain');g.incidents._shift_schedule(120,0)
        self.assertEqual([s['arrival'] for s in g.route.stations],original)
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],original)
        self.assertTrue(all(s['predicted_arrival']>a for s,a in zip(g.route.stations,original)))
        g.t=1000;g.paused=False;g.tick(.01)
        self.assertGreater(g.route.stations[0]['predicted_arrival'],1000)
        self.assertEqual(g.route.data,saved)

    def test_late_scoring_uses_original_even_when_forecast_matches_actual(self):
        g=create_game(route());st=g.route.stations[0];original=st['scheduled_arrival']
        g.incidents._shift_schedule(120,0);stop_at(g);g.t=original+120;g.stop_arrival=g.t
        st['predicted_arrival']=g.t;g.command('doors');r=g.results[0]
        self.assertFalse(r['ontime']);self.assertEqual(r['time_delta'],120)
        self.assertEqual(r['scheduled_arrival'],original);self.assertEqual(r['predicted_arrival'],original+120)
        self.assertEqual(r['actual_arrival'],original+120);self.assertEqual(st['actual_arrival'],original+120)
        self.assertEqual(st['arrival'],original)

    def test_scoring_same_actual_stop_is_unchanged_by_forecast(self):
        scores=[]
        for shift in (0,60,600):
            g=create_game(route());g.incidents._shift_schedule(shift,0);stop_at(g);g.t+=45;g.stop_arrival=g.t;g.command('doors')
            scores.append((g.results[0]['time_delta'],g.results[0]['score'],g.results[0]['ontime']))
        self.assertEqual(scores,[scores[0]]*3)

    def test_passing_station_records_original_predicted_and_actual(self):
        d=route();d['stations'][0]['stop_enabled']=False;g=create_game(d);st=g.route.stations[0]
        original=st['arrival'];g.incidents._shift_schedule(100,0);g.s=st['center']+g.train['length']/2-.001
        g.t=original+60;g.v=1;g.paused=False;g.tick(.01)
        r=g.results[0];self.assertGreater(r['time_delta'],59)
        self.assertEqual(r['scheduled_arrival'],original);self.assertGreater(r['predicted_arrival'],original)
        self.assertEqual(r['actual_arrival'],r['arrival'])


if __name__=='__main__':unittest.main()
