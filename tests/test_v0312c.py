"""Initial load sampling and nonblocking, isolated long-route replanning."""
import copy
import random
import unittest
from concurrent.futures import Future
from unittest.mock import patch
from engine import create_game,TRAINS,Route,ReverseRoute,automatic_schedule
from environment import settings,vehicle_model,initial_passengers,planning_train,at_position
from safety_patterns import SafetyPatterns
from runtime_planning import calculate
from test_v031 import route,stop_at
from test_v0312 import sheltered


class Queue:
    def __init__(self):self.jobs=[]
    def submit(self,fn,job):
        future=Future();self.jobs.append((future,fn,job));return future
    def finish(self,index=0):
        future,fn,job=self.jobs[index]
        future.set_result(fn(job))


def initial(mode='range',unit='count',**values):
    return dict(mode=mode,unit=unit,**values)


def long_route(system='ATP'):
    d=route(system=system)
    d['segments'][0]['length']=25000
    d['terrain']=[[0,0],[25000,0]]
    return d


class InitialPassengers0312c(unittest.TestCase):
    def test_fixed_people_percent_legacy_and_capacity_cap(self):
        for spec,want in [(initial('fixed','count',value=321),321),
                          (initial('fixed','percent',value=12.34),round(990*.1234)),
                          (initial('fixed','count',value=40000),1980)]:
            d=route();d['environment']['passengers']['initial']=spec
            g=create_game(d);self.assertEqual(g.environment.passengers,want)
        self.assertEqual(create_game(route(load=50)).environment.passengers,495)

    def test_random_count_draws_both_inclusive_bounds_and_single_value(self):
        d=route();d['environment']['passengers']['initial']=initial(min=3,max=7)
        c=settings(d);m=vehicle_model(TRAINS['metro'],c,'metro');rng=random.Random(42)
        values=[initial_passengers(m,c,rng) for _ in range(100)]
        self.assertEqual(set(values),set(range(3,8)))
        c['passengers']['initial']=initial(min=123,max=123)
        self.assertEqual(initial_passengers(m,c,rng),123)

    def test_random_percent_uses_hundredths_and_forecasts_do_not_draw(self):
        d=route();d['environment']['passengers']['initial']=initial(unit='percent',min=12.34,max=12.35)
        c=settings(d);m=vehicle_model(TRAINS['metro'],c,'metro')
        class Ends:
            def randint(self,a,b):self.bounds=(a,b);return b
        rng=Ends();initial_passengers(m,c,rng);self.assertEqual(rng.bounds,(1234,1235))
        d['environment']['passengers']['initial']=initial(min=0,max=1980)
        r=Route(d,editing=True);mean,_=planning_train(r,TRAINS['metro'],'metro')
        worst,_=planning_train(r,TRAINS['metro'],'metro',conservative=True)
        self.assertEqual(at_position(mean,1000)['_dynamics']['passengers'],990)
        self.assertEqual(at_position(worst,1000)['_dynamics']['passengers'],1980)

    def test_initial_is_drawn_once_and_never_by_weather_state_or_pause(self):
        d=route(mode='fixed');d['environment']['passengers']['initial']=initial(min=100,max=500)
        g=create_game(d);count=g.environment.passengers;before=g.environment.passenger_rng.getstate()
        for _ in range(3):g.state();g.environment.set_weather('heavy_rain');g.tick(1)
        self.assertEqual(g.environment.passengers,count)
        self.assertEqual(g.environment.passenger_rng.getstate(),before)

    def test_fixed_initial_applies_at_selected_start_and_in_reverse(self):
        d=route();d['environment']['passengers']['initial']=initial('fixed',value=123)
        for direction,start in [('forward',None),('forward',0),('backward',None)]:
            with self.subTest(direction=direction,start=start):
                self.assertEqual(create_game(d,direction=direction,start_station=start).environment.passengers,123)

    def test_disabled_passengers_remain_zero_while_weather_physics_still_work(self):
        d=route(mode='manual');d['environment']['passengers'].update(enabled=False,initial=initial(min=300,max=500))
        before=copy.deepcopy(d);g=create_game(d)
        rng=g.environment.passenger_rng.getstate();self.assertEqual(g.environment.passengers,0)
        self.assertEqual(g.state()['environment']['load_percent'],0)
        dry=g.train['brake'];g.environment.set_weather('heavy_rain')
        self.assertLess(g.train['brake'],dry)
        self.assertEqual(g.train['_dynamics']['mass_t'],g.environment.model['empty_mass_t'])
        with self.assertRaises(ValueError):g.environment.set_passengers(4)
        stop_at(g);g.command('doors');g.tick(.01)
        self.assertEqual(g.environment.passengers,0);self.assertIsNone(g.environment.last_exchange)
        self.assertEqual(g.environment.passenger_rng.getstate(),rng)
        self.assertEqual(g.route.data,before)
        plan=automatic_schedule(d,recompute=True)
        self.assertTrue(all(leg['passengers_after']==0 and leg['passenger_exchange']['required_seconds']==0 for leg in plan['legs']))
        d['environment']['enabled']=False;g=create_game(d)
        self.assertEqual(g.state()['environment']['passengers'],0)
        self.assertEqual(g.state()['environment']['load_percent'],0)

    def test_disabled_auto_mode_cannot_board_and_reenable_keeps_settings(self):
        d=route();d['environment']['passengers'].update(enabled=False,initial=initial('fixed',value=234))
        g=create_game(d);stop_at(g);g.command('doors');self.assertEqual(g.environment.passengers,0)
        d['environment']['passengers']['enabled']=True
        self.assertEqual(create_game(d).environment.passengers,234)

    def test_invalid_initial_config_and_toggle_are_rejected(self):
        specs=[initial(min=3,max=2),initial(min=1.5,max=3),initial('fixed',value=True),
               initial('fixed',value=float('nan')),initial('fixed','percent',value=.001),
               initial('fixed','percent',value=201),initial('fixed',value=-1),
               initial('other',value=1),initial('fixed','wrong',value=1),{'mode':'range','unit':'count','min':0}]
        for spec in specs:
            d=route();d['environment']['passengers']['initial']=spec
            with self.subTest(spec=spec),self.assertRaises(ValueError):create_game(d)
        d=route();d['environment']['passengers']['enabled']='false'
        with self.assertRaises(ValueError):create_game(d)


class Runtime0312c(unittest.TestCase):
    def setUp(self):
        setting=patch('runtime_planning.DEFER_SECONDS',0);setting.start();self.addCleanup(setting.stop)

    def test_unchanged_worst_weather_skips_replanning_but_updates_protection(self):
        d=long_route();d['environment']['weather_random']=dict(enabled=True,weights=dict(heavy_rain=1))
        g=create_game(d);old=g.safety.patterns;dry=g.train['brake']
        with patch.object(g,'replan_environment') as replan:
            g.environment.set_weather('heavy_rain');replan.assert_not_called()
        self.assertLess(g.train['brake'],dry);self.assertIsNot(g.safety.patterns,old)
        self.assertIs(g.safety.patterns.xs,old.xs)
        self.assertFalse(g.prediction_planner.busy)

    def test_async_jobs_are_isolated_coalesced_and_stale_results_are_discarded(self):
        g=create_game(long_route());q=Queue();saved=copy.deepcopy(g.route.data)
        baseline=[s['scheduled_arrival'] for s in g.route.stations]
        with patch('runtime_planning._executor',q):
            g.environment.set_weather('heavy_rain');job=q.jobs[0][2]
            self.assertIsNot(job['route'].stations[0],g.route.stations[0])
            self.assertIsNot(job['route']._operational_events.records,g.incidents.records)
            self.assertEqual(job['environment']['weather'],'heavy_rain')
            g.environment.set_weather('fog');g.environment.set_weather('clear')
            self.assertEqual(len(q.jobs),1);self.assertEqual(g.prediction_planner.pending['environment']['weather'],'clear')
            q.jobs[0][0].set_result([dict(minimum_seconds=999999,arrival=999999,dwell_seconds=0,passengers_after=0)]*2)
            g.prediction_planner.poll();self.assertEqual(len(q.jobs),2)
            self.assertLess(g.route.stations[0]['predicted_arrival'],999999)
            q.finish(1);g.state()
        self.assertFalse(g.prediction_planner.busy)
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],baseline)
        self.assertEqual(g.route.data,saved)
        self.assertTrue(all('prediction_leg_seconds' in s for s in g.route.stations))

    def test_worker_failure_never_holds_controls_or_changes_original_times(self):
        g=create_game(long_route());q=Queue();original=[s['arrival'] for s in g.route.stations]
        with patch('runtime_planning._executor',q):
            g.environment.set_weather('heavy_rain')
            q.jobs[0][0].set_exception(ValueError('測試坡度'))
            g.state();g.paused=False;g.tick(.01)
        self.assertIn('測試坡度',g.environment_schedule_warning)
        self.assertFalse(g.prediction_planner.busy);self.assertGreater(g.t,0)
        self.assertEqual([s['arrival'] for s in g.route.stations],original)

    def test_passed_station_discards_old_job_and_snapshots_remaining_stops(self):
        g=create_game(long_route());q=Queue()
        with patch('runtime_planning._executor',q):
            g.environment.set_weather('heavy_rain');g.index=1;g.s=4000
            q.finish();g.prediction_planner.poll()
            self.assertEqual(len(q.jobs),2);self.assertEqual(q.jobs[1][2]['index'],1)
            self.assertEqual(len(q.jobs[1][2]['route'].stations),1)
            q.finish(1);g.state()
        self.assertFalse(g.prediction_planner.busy)

    def test_new_hold_survives_weather_coalescing_and_keeps_punctuality_baseline(self):
        d=long_route();d['stations'][0]['stop_enabled']=False
        d['event_definitions']=[dict(id='hold',kind='temporary_hold',station_id=d['stations'][0]['id'],trigger=dict(type='time',seconds=1))]
        g=create_game(d);q=Queue();before=[s['scheduled_arrival'] for s in g.route.stations]
        with patch('runtime_planning._executor',q):
            g.incidents._activate(g.incidents.records[0]);g.environment.set_weather('heavy_rain')
            self.assertEqual(g.prediction_planner.pending['kind'],'stop')
            self.assertEqual(g.prediction_planner.pending['changed_index'],{0:0.})
            q.finish();g.state();q.finish(1);g.state()
        self.assertTrue(g.route.stations[0]['stop_enabled'])
        self.assertGreaterEqual(g.route.stations[0]['dwell'],180)
        self.assertGreater(g.route.stations[1]['predicted_arrival'],before[1])
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],before)
        self.assertFalse(g.prediction_planner.busy)

    def test_unrelated_incident_keeps_advisor_and_speed_restriction_invalidates_it(self):
        d=route();d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=d['stations'][0]['id'],extra_dwell_seconds=30,trigger=dict(type='time',seconds=1)),dict(id='speed',kind='temporary_limit',start_s=2000,end_s=2500,speed_kmh=25,trigger=dict(type='time',seconds=2))]
        g=create_game(d);g.state();advisor=g._brake_advisor
        g.incidents._activate(g.incidents.records[0]);g.state();self.assertIs(g._brake_advisor,advisor)
        g.incidents._activate(g.incidents.records[1]);g.state();self.assertIsNot(g._brake_advisor,advisor)
        self.assertTrue(any(e.get('temporary') for e in g._brake_advisor.events))

    def test_batched_patterns_match_scalar_across_portals_grades_and_directions(self):
        for direction in ('forward','backward'):
            g=create_game(sheltered(),direction=direction);p=g.safety.patterns
            positions=[0,100,1500,1999,2200,4000,5999,6995,6999,7000,7001,8000]
            for target in (dict(s=7000,speed=0),dict(s=7000,speed=65)):
                for a,b in zip(p.allowed_many(positions,target),[p.allowed(x,target) for x in positions]):self.assertAlmostEqual(a,b,places=10)

    def test_reversed_view_never_uses_forward_geometry_from_a_shared_cache(self):
        from test_v0302a import route as junction_route
        source=Route(junction_route(),editing=True);config=source.safety_config
        SafetyPatterns(source,TRAINS['metro'],config)
        cached=SafetyPatterns(ReverseRoute(source),TRAINS['metro'],config)
        fresh=SafetyPatterns(ReverseRoute(Route(junction_route(),editing=True)),TRAINS['metro'],config)
        self.assertEqual(cached.xs,fresh.xs)
        self.assertEqual(cached.energy,fresh.energy)


if __name__=='__main__':unittest.main()
