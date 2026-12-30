"""Regression cases for signal schedules, operator profiles and incident recovery."""
import copy
import json
import random
import unittest
from unittest.mock import patch
from engine import create_game, automatic_schedule, TRAINS, split_route
from safety import SafetyController
from safety_profiles import resolved_settings
from wayside_generator import generate_objects
from test_safety030 import route, run, at
from operational_events import KINDS


def hold_route(passing=False,system='ATC',direction='forward'):
    d=route(system,aspect='green',control='automatic',signal_s=4200)
    st=d['stations'][0];st['stop_enabled']=not passing
    d['objects'][0].update(type='departure',linked_station_id=st['id'])
    d['event_definitions']=[dict(id='hold',kind='temporary_hold',station_id=st['id'],
                                announce_m=10000,trigger=dict(type='time',seconds=0))]
    return d


class SignalSchedules0301(unittest.TestCase):
    def test_all_difficulties_include_persistent_signal_code_and_adjust_old_times(self):
        values=[]
        for difficulty in ('normal','hard','expert','master','precise'):
            d=route('ATC',aspect='yellow',control='fixed',signal_s=600)
            d['safety']['aspect_speeds']={'yellow':20};d['schedule_difficulty']=difficulty
            d['stations'][0]['arrival']=180
            baseline=automatic_schedule(dict(d,safety={'system':'off'}),difficulty=difficulty,recompute=True)
            s=automatic_schedule(d,difficulty=difficulty,recompute=True)
            self.assertGreater(s['legs'][0]['minimum_seconds'],baseline['legs'][0]['minimum_seconds']*2)
            g=create_game(d)
            self.assertEqual([x['predicted_arrival'] for x in g.route.stations],[x['arrival'] for x in s['legs']])
            self.assertEqual(len(g.schedule_adjustments),2)
            self.assertEqual(g.route.data,d)  # runtime changes do not rewrite the user's route
            values.append(s['legs'][0]['arrival'])
        self.assertTrue(all(a>b for a,b in zip(values,values[1:])),values)

    def test_green_next_main_releases_code_and_distant_does_not_impose_code(self):
        d=route('ATP',aspect='yellow',control='fixed',signal_s=600)
        d['safety']['aspect_speeds']={'yellow':20}
        slow=automatic_schedule(d,recompute=True)['legs'][0]['minimum_seconds']
        d['objects'].append(dict(d['objects'][0],id='clear',s=900,aspect='green'));d['objects'][-1].pop('anchor',None)
        fast=automatic_schedule(d,recompute=True)['legs'][0]['minimum_seconds']
        self.assertLess(fast,slow)
        d['objects'][0]['type']='distant'
        faster=automatic_schedule(d,recompute=True)['legs'][0]['minimum_seconds']
        self.assertLess(faster,fast)

    def test_auto_station_signals_forward_backward_and_all_train_profiles(self):
        for train in TRAINS:
            d=route('ATC',aspect='green');d['start_station']['center']=600
            d['safety']['profile_mode']='auto'
            d=generate_objects(d,train,{'direction':'both'})['route']
            for direction in ('forward','backward'):
                with self.subTest(train=train,direction=direction):
                    s=automatic_schedule(d,train,recompute=True,direction=direction)
                    self.assertTrue(s['signal_aware'])
                    self.assertTrue(all(x['minimum_seconds']>0 for x in s['legs']))
                    self.assertFalse(any('無固定開放' in x for x in s['warnings']))

    def test_feasible_custom_times_remain_and_unknown_red_wait_is_reported(self):
        d=route('ATP',aspect='red');d['stations'][0]['arrival']=2000;d['stations'][1]['arrival']=4000
        g=create_game(d);self.assertEqual(g.schedule_adjustments,[])
        s=automatic_schedule(d)
        self.assertTrue(any('無固定開放' in x for x in s['warnings']))
        self.assertEqual(s['legs'][0]['arrival'],2000)

    def test_schedule_never_draws_random_incidents(self):
        d=route('ATC',aspect='green');d['operational_events']={'random_enabled':True,'probability_percent':100}
        with patch('operational_events.random.Random') as rng:
            automatic_schedule(d,recompute=True)
        rng.assert_not_called()


class OperatorProfiles0301(unittest.TestCase):
    def test_auto_tracks_every_selected_train_and_manual_is_preserved(self):
        d=route();d['safety'].update(profile_mode='auto',aspect_speeds={'yellow':5})
        for key,train in TRAINS.items():
            c=resolved_settings(d,train)
            self.assertEqual(c['system'],train['recommended_safety'])
            self.assertEqual(c['aspect_speeds'],train['safety_preset']['aspect_speeds'])
        d['safety']['profile_mode']='manual'
        self.assertEqual(resolved_settings(d,TRAINS['hsr'])['aspect_speeds']['yellow'],5)

    def test_jr_caution_order_follows_speed_not_colour_name(self):
        d=route('ATS-P',aspect='red',signal_s=2500);d['safety']['profile_mode']='auto'
        d['objects'] += [dict(d['objects'][0],id='approach'+str(i),s=s,aspect='green',control='automatic') for i,s in enumerate([1000,1500,2000])]
        for obj in d['objects']:obj.pop('anchor',None)
        g=create_game(d,'e259')
        heads={x['id']:x['aspect'] for x in g.state()['wayside']}
        self.assertEqual(heads['approach2'],'double_yellow')
        self.assertEqual(heads['approach1'],'yellow')
        self.assertEqual(heads['approach0'],'yellow_green')
        self.assertEqual(g.safety.config['aspect_speeds']['double_yellow'],25)


class ObstructionRecovery0301(unittest.TestCase):
    def test_sudden_obstacle_near_green_departure_allows_reaction_then_manual_eb(self):
        for direction in ('forward','backward'):
            d=route('ATC',aspect='green',control='automatic',signal_s=297 if direction=='forward' else 9703)
            d['event_definitions']=[dict(id='obs',kind='track_obstruction',reaction_seconds=0,
                                      trigger=dict(type='time',seconds=0),precondition='moving')]
            g=create_game(d,direction=direction);at(g,295,40);g.paused=False;g.notch=5
            g.tick(.01);self.assertFalse(g.safety.emergency)
            self.assertEqual(g.incidents.records[0]['approach_authority'],{'signal1':'green'})
            stop=g.incidents.records[0]['obstruction_s']
            run(g,3);g.command('emergency')
            run(g,20)
            self.assertFalse(g.failure);self.assertLess(g.s,stop);self.assertGreater(g.s,297)
            self.assertEqual(g.incidents.records[0]['status'],'completed')
            self.assertNotEqual(g.safety.last_reason,'passed_stop')
            g.command('release');g.command('coast');g.command('safety_confirm');self.assertFalse(g.safety.emergency)
            previous=g.s;g.notch=5;run(g,2);self.assertGreater(g.s,previous)

    def test_preexisting_red_is_never_exempted_or_resettable(self):
        d=route('ATC',aspect='red',signal_s=297)
        d['event_definitions']=[dict(id='obs',kind='track_obstruction',reaction_seconds=0,
                                  trigger=dict(type='time',seconds=0),precondition='moving')]
        g=create_game(d);at(g,295,40);g.paused=False;g.notch=5;run(g,20)
        self.assertEqual(g.incidents.records[0]['approach_authority'],{})
        self.assertEqual(g.safety.last_reason,'passed_stop')
        g.notch=0;g.command('safety_confirm');self.assertTrue(g.safety.emergency)

    def test_manual_eb_own_signal_display_does_not_revoke_green_authority(self):
        g=create_game(route('ATC',aspect='green',control='automatic',signal_s=1000))
        at(g,999.8,40);g.paused=False;g.command('emergency');run(g,15)
        self.assertGreater(g.s,1000);self.assertNotEqual(g.safety.last_reason,'passed_stop')

    def test_independent_fault_after_obstruction_authority_still_stops_passage(self):
        d=route('ATC',aspect='green',control='automatic',signal_s=297)
        d['event_definitions']=[dict(id='obs',kind='track_obstruction',reaction_seconds=0,
                                  trigger=dict(type='time',seconds=0),precondition='moving'),
                               dict(id='fault',kind='signal_fault',signal_id='signal1',announce_m=1000,
                                    trigger=dict(type='time',seconds=.02))]
        g=create_game(d);at(g,295,40);g.paused=False;g.notch=5
        run(g,10)
        self.assertEqual(g.safety.last_reason,'passed_stop')
        g.notch=0;g.command('safety_confirm');self.assertTrue(g.safety.emergency)


class TemporaryHold0301(unittest.TestCase):
    def test_three_and_ten_minute_draws_wait_doors_and_departure_release(self):
        for seconds in (180,600):
            d=hold_route();original=copy.deepcopy(d);g=create_game(d);g.paused=False
            with patch.object(g.incidents.rng,'choice',return_value=seconds):g.tick(.01)
            e=g.incidents.records[0];self.assertEqual(e['hold_seconds'],seconds)
            st=g.route.stations[0];self.assertEqual(st['dwell'],seconds)
            self.assertEqual(g.route.stations[1]['predicted_arrival'],original['stations'][1]['arrival']+seconds-10)
            g.s=st['center']+g.train['length']/2;g.v=0;g.t=st['arrival'];g.station_action();g.incidents.update()
            self.assertEqual(g.release-g.t,seconds)
            self.assertEqual(g.incidents.state()['active'][0]['remaining_seconds'],seconds)
            self.assertEqual(g.state()['wayside'][0]['aspect'],'red')
            g.t=g.release-.1;g.station_action();self.assertTrue(g.doors)
            g.command('skip_dwell');g.t=g.release;g.station_action()
            self.assertFalse(g.doors);self.assertEqual(e['status'],'completed')
            self.assertEqual(g.state()['wayside'][0]['aspect'],'green')
            self.assertEqual(g.route.data,original)

    def test_passing_station_becomes_stop_and_following_times_include_wait(self):
        for direction in ('forward','backward'):
            d=hold_route(True);d['schedule_difficulty']='expert' if direction=='forward' else 'master'
            g=create_game(d,direction=direction);g.paused=False
            before=[st['arrival'] for st in g.route.stations]
            with patch.object(g.incidents.rng,'choice',return_value=300):g.tick(.01)
            st=g.route.stations[0]
            self.assertTrue(st['stop_enabled']);self.assertEqual(st['dwell'],300)
            self.assertGreaterEqual(g.route.stations[1]['predicted_arrival'],before[1]+300)
            self.assertTrue(g.state()['service_station_updates'][0]['stop_enabled'])

    def test_pending_hold_is_private_and_duration_is_drawn_only_on_activation(self):
        d=hold_route();d['event_definitions'][0]['trigger']['seconds']=10
        g=create_game(d);g.paused=False
        with patch.object(g.incidents.rng,'choice',return_value=421) as choice:
            for _ in range(20):g.state()
            self.assertEqual(g.incidents.state()['events'],[]);choice.assert_not_called()
            g.t=10;g.incidents.update();self.assertEqual(choice.call_count,1)
            for _ in range(20):g.state();g.incidents.update()
            self.assertEqual(choice.call_count,1)

    def test_terminal_and_unsafe_late_stop_are_skipped(self):
        d=hold_route();d['event_definitions'][0]['station_id']=d['stations'][-1]['id']
        g=create_game(d);self.assertEqual(g.incidents.records[0]['status'],'skipped')
        g=create_game(hold_route(True));at(g,4060,60);g.paused=False;g.tick(.01)
        self.assertEqual(g.incidents.records[0]['status'],'skipped');self.assertFalse(g.route.stations[0]['stop_enabled'])

    def test_random_pool_includes_passing_stations_and_json_split_keeps_hold_target(self):
        d=hold_route(True);d['event_definitions']=[]
        d['operational_events']={'random_enabled':True,'probability_percent':100,'types':{k:{'enabled':k=='temporary_hold'} for k in KINDS}}
        g=create_game(d);self.assertEqual(g.incidents.records[0]['kind'],'temporary_hold')
        d=hold_route();out=split_route(json.loads(json.dumps(d)),1000)['route']
        self.assertEqual(out['event_definitions'][0]['station_id'],d['stations'][0]['id'])

    def test_late_order_at_open_station_extends_actual_wait_without_retiming_arrival(self):
        d=hold_route();d['event_definitions'][0]['precondition']='doors_open'
        g=create_game(d);g.paused=False;st=g.route.stations[0];g.s=st['center']+g.train['length']/2;g.t=st['arrival'];g.station_action()
        before=g.release;later=g.route.stations[1]['predicted_arrival']
        with patch.object(g.incidents.rng,'choice',return_value=180):g.tick(.01)
        self.assertAlmostEqual(g.release-g.t,180)
        self.assertEqual(g.route.stations[1]['predicted_arrival'],later+g.release-before)


if __name__=='__main__':unittest.main()
