"""Weather/load physics, door lifecycle, forecast and compatibility regressions."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import TRAINS, Route, create_game, automatic_schedule
from environment import (settings, effective_dynamics, vehicle_model, exchange,
                         traction_acceleration, brake_acceleration, demand_multiplier)
from route_objects import migrate, inspect_route
from braking import BrakeAdvisor
from wayside_generator import generate_objects


def route(weather='clear', mode='auto', load=100, system='off'):
    return migrate(dict(name='天氣載重測試', start_time=28800, global_limit=80,
        segments=[dict(length=8000, radius=0, mode='ground')], terrain=[[0, 0], [8000, 0]],
        start_station=dict(name='起站', center=500),
        stations=[dict(name='中站', center=3000, arrival=250, dwell=20),
                  dict(name='終站', center=7000, arrival=600, dwell=20)],
        safety=dict(system=system),
        environment=dict(enabled=True, weather=weather, passengers=dict(mode=mode, initial_load_percent=load))))


def stop_at(g, index=0):
    st=g.route.stations[index];g.index=index;g.s=st['center']+g.train['length']/2
    g.v=0.;g.t=st['arrival'];g.paused=False;g.stop_arrival=g.t


class Dynamics031(unittest.TestCase):
    def test_reference_load_reproduces_original_performance_and_mass(self):
        c=settings(route())
        for key,t in TRAINS.items():
            model=vehicle_model(t,c,key);view=effective_dynamics(t,c,model['passenger_capacity'],train_id=key)
            self.assertAlmostEqual(view['_dynamics']['mass_t'],model['reference_mass_t'])
            self.assertAlmostEqual(view['brake'],t['brake'])
            self.assertAlmostEqual(view['emergency'],min(t['emergency'],.25*9.81))
            self.assertAlmostEqual(view['accel'],min(t['accel'],.25*9.81*.5))

    def test_force_mass_equation_empty_and_200_percent(self):
        t=TRAINS['metro'];c=settings(route());m=vehicle_model(t,c,'metro')
        empty=effective_dynamics(t,c,0,train_id='metro');full=effective_dynamics(t,c,m['max_passengers'],train_id='metro')
        self.assertGreater(empty['brake'],full['brake'])
        self.assertGreater(traction_acceleration(empty,15),traction_acceleration(full,15))
        self.assertAlmostEqual(full['_dynamics']['mass_t'],m['empty_mass_t']+m['max_passengers']*.075)
        self.assertAlmostEqual(full['brake']*full['_dynamics']['mass_t'],m['braking_force_kn'])

    def test_mu_normal_force_caps_both_brakes_and_partial_traction(self):
        c=settings(route('heavy_rain'));c['adhesion']='low';t=effective_dynamics(TRAINS['metro'],c,0,train_id='metro');d=t['_dynamics']
        self.assertAlmostEqual(t['emergency'],.08*.4*9.81)
        self.assertAlmostEqual(t['brake'],t['emergency'])
        self.assertLessEqual(traction_acceleration(t,0),d['traction_cap'])
        self.assertAlmostEqual(traction_acceleration(t,0,.1),min(d['traction_raw']*.1,d['traction_cap']))
        self.assertAlmostEqual(brake_acceleration(t,.1),min(d['brake_raw']*.1,d['brake_cap']))

    def test_disabled_weather_matches_omitted_environment_with_current_traction(self):
        fixture=json.loads(Path(__file__).with_name('legacy031_fixture.json').read_text())
        trajectories=[]
        for explicit in (False,True):
            data=copy.deepcopy(fixture['route'])
            if explicit:data['environment']=dict(enabled=False,weather='heavy_rain',passengers=dict(initial_load_percent=200))
            g=create_game(data);g.paused=False;samples=[]
            for i in range(2000):
                if i in (0,300,700,1200,1600):g.notch={0:3,300:-2,700:5,1200:0,1600:-8}[i]
                g.tick(.01)
                if i%200==199:samples.append([g.s,g.v,g.t,g.overspeed])
            self.assertFalse(g.state()['environment']['wheel_slip'])
            trajectories.append(samples)
        self.assertEqual(*trajectories)

    def test_validation_rejects_bad_config_before_load_or_check(self):
        patches=[dict(enabled='yes'),dict(weather='snow'),dict(adhesion='ice'),dict(passengers=dict(initial_load_percent=float('nan'))),dict(passengers=dict(initial_load_percent=201)),dict(weather_changes=[dict(at=3,weather='fog'),dict(at=3,weather='clear')])]
        for patch in patches:
            d=route();d['environment'].update(patch)
            with self.assertRaises(ValueError):create_game(d)
            self.assertFalse(inspect_route(d)['ok'])

    def test_vehicle_override_limits_and_unconfigured_fallback(self):
        d=route();d['environment']['vehicle_overrides']={'metro':dict(empty_mass_t=400,reference_mass_t=300)}
        with self.assertRaisesRegex(ValueError,'參考總重'):create_game(d)
        c=settings(route());minimal=dict(accel=1,brake=1,emergency=1.2,vmax=80)
        self.assertEqual(effective_dynamics(minimal,c,50),minimal)

    def test_weather_changes_pause_reads_and_cache_invalidation_keep_eb_latch(self):
        d=route(system='ATP');d['environment']['weather_changes']=[dict(at=1,weather='heavy_rain'),dict(at=2,weather='fog')]
        g=create_game(d);g.state();advisor=g._brake_advisor;patterns=g.safety.patterns
        g.tick(5);self.assertEqual(g.environment.weather,'clear')
        for _ in range(3):g.state()
        self.assertEqual(g.environment.cursor,0)
        g.safety._emergency('測試');g.paused=False
        for _ in range(100):g.tick(.01)
        self.assertEqual(g.environment.weather,'heavy_rain');self.assertEqual(g.environment.cursor,1)
        self.assertTrue(g.safety.emergency);self.assertIsNot(g.safety.patterns,patterns)
        g.state();self.assertIsNot(g._brake_advisor,advisor)
        g.environment.set_weather('clear')
        for _ in range(101):g.tick(.01)
        self.assertEqual(g.environment.weather,'fog')

    def test_adhesion_flags_respond_to_actual_controls(self):
        g=create_game(route('heavy_rain'));g.notch=5
        self.assertTrue(g.state()['environment']['wheel_slip'])
        g.notch=-8;g.v=10
        self.assertTrue(g.state()['environment']['wheel_slide'])
        g.notch=0;self.assertFalse(g.state()['environment']['wheel_slide'])

    def test_actual_notch_stop_prediction_matches_integrated_wet_train(self):
        for weather in ('clear','heavy_rain'):
            g=create_game(route(weather,mode='fixed',load=200));g.s=1600;g.v=18;g.notch=-4;g.paused=False
            expected=BrakeAdvisor(g.route,g.train)._predict_stop(g.s,g.v,brake_acceleration(g.train,.5))
            for _ in range(20000):
                g.tick(.01)
                if g.v==0:break
            self.assertEqual(g.v,0);self.assertAlmostEqual(g.s,expected,delta=.6)

    def test_open_doors_once_updates_mass_and_dwell_and_no_failed_open_update(self):
        d=route();d['stations'][0]['passengers']=dict(boarding=500,alighting=10)
        g=create_game(d);before=g.environment.passengers;g.paused=False;g.command('doors')
        self.assertEqual(g.environment.passengers,before);self.assertIsNone(g.environment.last_exchange)
        stop_at(g);g.command('doors');x=g.environment.last_exchange
        self.assertEqual(g.environment.passengers,before-10+500)
        self.assertGreaterEqual(g.release-g.t,max(20,x['required_seconds']))
        self.assertEqual(len(g.environment.exchanges),1)
        g.command('doors');self.assertEqual(len(g.environment.exchanges),1)

    def test_passing_and_missed_stations_never_exchange(self):
        for passing in (True,False):
            d=route();d['stations'][0]['stop_enabled']=not passing;g=create_game(d);count=g.environment.passengers
            g.s=g.route.stations[0]['center']+g.train['length']/2+100;g.v=1;g.paused=False;g.tick(.01)
            self.assertEqual(g.environment.passengers,count);self.assertIsNone(g.environment.last_exchange)
            self.assertEqual(g.index,1)

    def test_fixed_and_manual_modes_do_not_auto_exchange_and_manual_requires_open(self):
        for mode in ('fixed','manual'):
            g=create_game(route(mode=mode));count=g.environment.passengers;stop_at(g);g.command('doors')
            self.assertEqual(g.environment.passengers,count)
            if mode=='manual':
                g.environment.set_passengers(0);self.assertEqual(g.environment.passengers,0)
                g.v=1
                with self.assertRaises(ValueError):g.environment.set_passengers(1)
            else:
                with self.assertRaises(ValueError):g.environment.set_passengers(1)

    def test_terminal_unloads_and_requires_dwell_and_close_to_finish(self):
        g=create_game(route());stop_at(g,1);g.command('doors')
        self.assertEqual(g.environment.passengers,0);self.assertFalse(g.done)
        self.assertGreater(g.release,g.t);g.command('doors');self.assertFalse(g.done)
        g.t=g.release;g.command('doors');self.assertTrue(g.done)

    def test_dwell_extension_is_added_after_passenger_requirement(self):
        d=route();st=d['stations'][0];st['passengers']=dict(boarding=1000,alighting=300)
        d['event_definitions']=[dict(id='extra',kind='extended_dwell',station_id=st['id'],extra_dwell_seconds=30,announce_m=10000,trigger=dict(type='time',seconds=0))]
        g=create_game(d);g.paused=False;g.incidents.update();stop_at(g);g.command('doors')
        self.assertEqual(g.release-g.t,max(20,g.environment.last_exchange['required_seconds'])+30)

    def test_capacity_peak_offpeak_and_clock_boundaries(self):
        c=settings(route());m=vehicle_model(TRAINS['metro'],c,'metro');st=dict(passengers=dict(boarding=40000,alighting=0))
        x=exchange(m,c,0,st,28800);self.assertEqual(x['passengers'],m['max_passengers']);self.assertGreater(x['left_behind'],0)
        c['passengers']['demand']='clock'
        for hour,want in [(6,1),(7,1.6),(9,1),(17,1.6),(19,1),(22,.6),(25,.6)]:self.assertEqual(demand_multiplier(c,hour*3600),want)

    def test_schedule_and_generator_change_for_weather_and_load_and_preserve_data(self):
        dry=route(mode='fixed',load=0,system='ATC');wet=route('heavy_rain',mode='fixed',load=200,system='ATC')
        before=copy.deepcopy(wet);a=automatic_schedule(dry,recompute=True);b=automatic_schedule(wet,recompute=True)
        self.assertGreater(b['legs'][0]['minimum_seconds'],a['legs'][0]['minimum_seconds'])
        self.assertTrue(b['environment_aware']);self.assertEqual(wet,before)
        x=generate_objects(dry)['stats']['station_approaches'];y=generate_objects(wet)['stats']['station_approaches']
        self.assertNotEqual(x,y);self.assertEqual(wet,before)

    def test_schedule_forecasts_loading_dwell_skip_and_reverse(self):
        d=route(load=50);d['stations'][0]['passengers']=dict(boarding=1000,alighting=0)
        a=automatic_schedule(d,recompute=True);self.assertEqual(a['legs'][0]['passengers_after'],1495)
        self.assertGreater(a['legs'][0]['dwell_seconds'],20)
        self.assertEqual(a['legs'][1]['passengers_after'],0)
        for key in TRAINS:
            for direction in ('forward','backward'):
                g=create_game(d,key,direction=direction);self.assertTrue(g.environment.model);self.assertEqual(g.route.direction,direction)
        d['stations'][0]['stop_enabled']=False
        a=automatic_schedule(d,recompute=True);self.assertEqual(a['legs'][0]['passenger_exchange'],{})

    def test_weather_replans_current_load_without_rewriting_saved_route(self):
        d=route(mode='manual');before=copy.deepcopy(d);g=create_game(d)
        old=[st['arrival'] for st in g.route.stations];g.environment.set_passengers(1980);g.environment.set_weather('heavy_rain')
        self.assertEqual(g.route.data,before);self.assertTrue(all(st['arrival']>=a for st,a in zip(g.route.stations,old)))
        self.assertEqual(g.train['_dynamics']['passengers'],1980)

    def test_low_adhesion_grade_check_and_schedule_agree(self):
        d=route('heavy_rain');d['environment']['adhesion']='low';d['terrain']=[[0,400],[8000,0]]
        self.assertFalse(inspect_route(d)['ok'])
        with self.assertRaisesRegex(ValueError,'下坡超過'):automatic_schedule(d)
        with self.assertRaisesRegex(ValueError,'下坡超過'):create_game(d)

    def test_ats_s_retains_acknowledgement_without_continuous_speed_braking(self):
        g=create_game(route('heavy_rain',system='ATS-S'));g.v=30;g.notch=5;g.safety.step()
        self.assertFalse(g.safety.emergency);self.assertEqual(g.safety.brake_level,0)

    def test_continuous_protection_stops_persistent_p5_on_low_adhesion(self):
        from test_safety030 import route as safety_route
        for system in ('ATS-P','ATC','ATP'):
            d=safety_route(system);d['environment']=dict(enabled=True,weather='heavy_rain',adhesion='low',passengers=dict(mode='fixed',initial_load_percent=200))
            g=create_game(d);g.paused=False;g.notch=5
            for _ in range(22000):
                g.tick(.01)
                if g.v==0 and g.s>g.train['length']+5:break
            self.assertEqual(g.v,0);self.assertLess(g.s,2000);self.assertNotEqual(g.safety.last_reason,'passed_stop')
            self.assertEqual(g.notch,5);self.assertEqual(g.safety.brake_level,8)

    def test_clock_demand_rechecks_solved_arrivals_and_writes_timetable(self):
        d=route(load=50);d['start_time']=8*3600+59*60;d['environment']['passengers']['demand']='clock'
        for st in d['stations']:st['arrival']=None
        result=automatic_schedule(d,recompute=True)
        self.assertGreater(d['start_time']+result['legs'][0]['arrival'],9*3600)
        self.assertEqual(result['legs'][0]['passenger_exchange']['boarded'],148)
        self.assertTrue(all(st['arrival'] is not None for st in result['route']['stations']))

    def test_downhill_after_alighting_uses_that_legs_mass(self):
        d=route(load=200);d['stations'][0]['passengers']=dict(alighting=40000,boarding=0)
        d['terrain']=[[0,800],[3500,800],[7000,450],[8000,450]]
        report=inspect_route(d)
        self.assertFalse(any(x.get('direction')=='forward' and x['severity']=='error' for x in report['issues']))
        self.assertTrue(any(x.get('code')=='uphill_traction_capacity' and x.get('direction')=='backward' for x in report['issues']))
        self.assertTrue(automatic_schedule(d,recompute=True)['legs'])
        self.assertTrue(create_game(d))
        d['environment']['passengers']['mode']='fixed'
        self.assertFalse(inspect_route(d)['ok'])

    def test_replanning_keeps_an_existing_physically_reachable_arrival(self):
        g=create_game(route());g.s=g.target()['stop']-5;g.t=g.target()['arrival']-25
        before=[st['arrival'] for st in g.route.stations]
        g.environment.set_weather('clear')
        self.assertEqual([st['arrival'] for st in g.route.stations],before)


if __name__=='__main__':unittest.main()
