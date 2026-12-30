"""Executable regressions for v0.2.6.1 incident lifecycle and physics."""
import copy
import random
import unittest
from unittest.mock import patch
from engine import create_game, TRAINS
from operational_events import chainage, KINDS
from test_v026 import route, event, Rng


def running(data=None, **kwargs):
    g=create_game(data or route(),**kwargs);g.t=.01;g.paused=False
    return g


def with_events(*events):
    d=route();d['event_definitions']=list(events);return d


class Incidents0261(unittest.TestCase):
    def test_no_spoilers_before_start_even_zero_time_and_distance(self):
        d=with_events(event(trigger={'type':'time','seconds':0},start_s=200,end_s=1000,announce_m=30000))
        g=create_game(d)
        for _ in range(5):g.incidents.update();g.state();g.command('horn')
        self.assertEqual(g.incidents.state()['events'],[])
        self.assertEqual(g.state()['restrictions'],[])
        self.assertFalse(any(e['type'].startswith('incident.') for e in g.journal.events))
        g.command('pause');self.assertEqual(g.incidents.state()['events'],[])
        g.tick(.01);self.assertEqual(len(g.incidents.state()['active']),1)

    def test_warning_distance_not_subtracted_twice_and_radar_metadata(self):
        g=running(with_events(event()))
        g.s=699.9;g.incidents.update();self.assertEqual(g.state()['restrictions'],[])
        g.s=700;g.incidents.update();s=g.state()
        self.assertTrue(all(r['temporary'] for r in s['restrictions']))
        self.assertEqual(s['restrictions'][0]['distance'],300)
        self.assertEqual(s['restrictions'][0]['limit'],40)
        self.assertEqual(s['restrictions'][1]['distance'],2000+g.train['length']-700)
        self.assertTrue(s['restrictions'][1]['release'])
        self.assertEqual(s['assistance']['target']['speed_kmh'],40)
        self.assertIn('起點站至中途站區間臨時限速',s['message'])
        self.assertIn('1K+000～2K+000',s['message'])
        g.s=2000+g.train['length'];g.incidents.update();self.assertEqual(g.limit(),80)
        self.assertEqual(g.incidents.records[0]['status'],'completed')

    def test_chainage_rounding_and_station_crossing(self):
        self.assertEqual(chainage(500),'0K+500');self.assertEqual(chainage(1234),'1K+234')
        self.assertEqual(chainage(999.9),'1K+000')
        g=running(with_events(event(start_s=2400,end_s=2600,trigger={'type':'time','seconds':0})))
        g.s=2200;g.incidents.update();self.assertIn('中途站前後區間臨時限速',g.message)

    def test_dwell_before_arrival_actually_holds_doors(self):
        d=route();sid=d['stations'][0]['id']
        d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=sid,extra_dwell_seconds=30,trigger={'type':'station','station_id':sid})]
        g=running(d);g.s=2200;g.incidents.update();g.incidents.update()
        self.assertIn('中途站延長停留 30 秒',g.message)
        self.assertEqual(g.route.stations[0]['dwell'],40)
        self.assertEqual(g.route.stations[1]['predicted_arrival'],430)
        self.assertEqual(g.route.data['stations'][1]['arrival'],400)
        g.s=g.target()['stop'];g.t=200;g.station_action()
        self.assertEqual(g.release,240);g.t=239;g.command('doors');self.assertTrue(g.doors)
        g.t=240;g.command('doors');self.assertFalse(g.doors)
        self.assertEqual(g.incidents.records[0]['status'],'completed')

    def test_dwell_already_open_and_departure_copy(self):
        d=route();sid=d['stations'][0]['id']
        d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=sid,extra_dwell_seconds=30,trigger={'type':'time','seconds':220})]
        g=running(d);g.s=g.target()['stop'];g.t=200;g.station_action();self.assertEqual(g.release,210)
        g.t=220;g.incidents.update();self.assertEqual(g.release,250)
        self.assertEqual(g.route.stations[0]['dwell'],40)
        self.assertEqual(g._departure_station['dwell'],40)
        self.assertEqual(g.incidents.station_updates[g.route.stations[0]['center']]['dwell'],40)

    def test_terminal_dwell_must_finish_before_service_completion(self):
        d=route();sid=d['stations'][-1]['id'];d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=sid,extra_dwell_seconds=30,trigger={'type':'time','seconds':1})]
        g=running(d);g.index=2;g.s=g.target()['stop'];g.t=700;g.incidents.update();g.station_action()
        self.assertFalse(g.done);self.assertEqual(g.release,740)
        g.t=740;g.command('doors');self.assertTrue(g.done);self.assertFalse(g.doors)
        self.assertEqual(g.incidents.records[0]['status'],'completed')

    def test_skip_terminal_forward_backward_and_early_terminal(self):
        for direction,idx in [('forward',-1),('backward',None)]:
            d=route();sid=d['stations'][idx]['id'] if idx is not None else d['start_station']['id']
            d['event_definitions']=[dict(id='skip',kind='skip_stop',station_id=sid,trigger={'type':'time','seconds':0})]
            g=running(d,direction=direction);g.incidents.update()
            self.assertEqual(g.incidents.records[0]['status'],'skipped');self.assertTrue(g.route.stations[-1]['stop_enabled'])
        d['stations'][-1]['stop_enabled']=False
        d['event_definitions'][0]['station_id']=d['stations'][-2]['id']
        g=running(d);self.assertEqual(g.incidents.records[0]['status'],'skipped')

    def test_signals_start_only_at_warning_end_on_pass_not_timeout(self):
        for kind in ('signal_change','signal_fault'):
            d=with_events(dict(id='sig_event',kind=kind,signal_id='sig',aspect='red',announce_m=500,duration_seconds=1,trigger={'type':'time','seconds':0}))
            g=running(d);g.signal_overrides={'sig':'white'};g.s=3499.9;g.incidents.update()
            self.assertEqual(g.incidents.signal_overrides(),{})
            g.s=3500;g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active')
            self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='sig')['aspect'],'off' if kind=='signal_fault' else 'red')
            g.t=100;g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active')
            g.s=4000;g.incidents.update();self.assertEqual(g.incidents.signal_overrides(),{})
            self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='sig')['aspect'],'white')
            self.assertEqual(g.route.data['objects'][0]['aspect'],'green')

    def test_section_fault_restores_each_passed_signal(self):
        d=route()
        for i,s in enumerate([4200,4400,4700]):d['objects'].append({k:v for k,v in dict(d['objects'][0],id=f'sig{i}',s=s).items() if k!='anchor'})
        d['event_definitions']=[dict(id='section',kind='signal_section_fault',start_s=4000,end_s=4500,announce_m=500,trigger={'type':'time','seconds':0})]
        g=running(d);g.s=3500;g.incidents.update();self.assertEqual(set(g.incidents.signal_overrides()),{'sig','sig0','sig1'})
        g.s=4200;g.incidents.update();self.assertEqual(set(g.incidents.signal_overrides()),{'sig1'})
        g.s=4400;g.incidents.update();self.assertEqual(g.incidents.signal_overrides(),{})
        self.assertEqual(g.incidents.records[0]['status'],'completed')

    def obstacle_game(self,**kw):
        e=dict(id='obstacle',kind='track_obstruction',reaction_seconds=1.5,trigger={'type':'time','seconds':0})
        d=with_events(e);d['start_station']['center']=500
        g=running(d,**kw);g.s=1000;g.v=50/3.6;g.notch=5;g.incidents.update();return g

    def test_obstacle_position_runtime_reaction_and_model_and_direction(self):
        for direction in ('forward','backward'):
            g=self.obstacle_game(direction=direction);e=g.incidents.records[0]
            flat=g.v*1.5+g.v*g.v/(2*g.train['emergency'])
            self.assertGreater(e['obstruction_s']-g.s,flat)
            self.assertEqual(g.state()['operational_events']['obstruction']['s'],e['obstruction_s'])
            g.command('emergency')
            for _ in range(5000):
                g.tick(.01)
                if e['status']!='active':break
            self.assertEqual(e['status'],'completed');self.assertFalse(g.failure)
            self.assertLess(g.s,e['obstruction_s']);self.assertEqual(g.incidents.score_delta,10)
            self.assertGreater(g.route.stations[1]['predicted_arrival'],400 if direction=='forward' else 0)

    def test_obstacle_after_full_reaction_p5_then_emergency_is_stoppable(self):
        g=self.obstacle_game();e=g.incidents.records[0]
        for _ in range(150):g.tick(.01)
        g.command('emergency')
        for _ in range(5000):
            g.tick(.01)
            if e['status']!='active':break
        self.assertEqual(e['status'],'completed');self.assertLess(g.s,e['obstruction_s'])
        delay=e['delay_seconds'];self.assertGreater(delay,0)
        self.assertAlmostEqual(g.route.stations[0]['predicted_arrival'],200+delay)
        g.command('release');g.command('coast');g.command('power');g.tick(.1);self.assertGreater(g.v,0)

    def test_obstacle_collision_fails_and_resumes_same_position_no_schedule_change(self):
        g=self.obstacle_game();e=g.incidents.records[0];before=copy.deepcopy(g.route.stations);g.results=[{'score':100}]
        for _ in range(3000):
            g.tick(.01)
            if g.done:break
        self.assertEqual(g.failure['kind'],'track_obstruction_collision');self.assertEqual(e['status'],'failed')
        self.assertEqual(g.s,e['obstruction_s']);self.assertTrue(g.state()['can_resume_obstruction'])
        self.assertLess(g.state()['score'],100);self.assertEqual(g.incidents.score_delta,-20)
        self.assertEqual([s['arrival'] for s in g.route.stations],[s['arrival'] for s in before]);position=g.s;session=g.journal.session_id
        g.command('resume_obstruction');self.assertFalse(g.done);self.assertTrue(g.paused)
        self.assertEqual(g.s,position);self.assertEqual(g.journal.session_id,session);self.assertEqual(g.incidents.score_delta,-20)
        self.assertEqual([s['arrival'] for s in g.route.stations],[s['arrival'] for s in before]);g.command('pause');g.command('coast');g.command('power');g.tick(.1)
        self.assertGreater(g.s,position);self.assertIsNone(g.failure)

    def test_no_false_success_when_obstacle_waiting_for_departure(self):
        g=running(with_events(dict(id='o',kind='track_obstruction',trigger={'type':'time','seconds':0})))
        g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'pending');self.assertEqual(g.incidents.score_delta,0)

    def test_obstacle_gradient_train_and_insufficient_remaining_room(self):
        for train in ('metro','hsr'):
            if train not in TRAINS:continue
            g=self.obstacle_game(train=train);p=g.incidents.records[0]['obstruction_s'];self.assertGreater(p,1000)
        g=self.obstacle_game();self.assertIsNone(g.incidents.obstruction_position(g.incidents.terminal()-10,30,1.5))
        d=with_events(dict(id='o',kind='track_obstruction',trigger={'type':'time','seconds':0}))
        d['segments'][0].update(mode='transition',z_start=0,z_end=-200)
        g=running(d);g.s=1000;g.v=50/3.6;g.notch=5;g.incidents.update();e=g.incidents.records[0]
        for _ in range(150):g.tick(.01)
        g.command('emergency')
        for _ in range(6000):
            g.tick(.01)
            if e['status']!='active':break
        self.assertEqual(e['status'],'completed')

    def multi_route(self):
        d=route();d['segments'][0]['length']=50000;d['terrain']=[[0,0],[50000,0]]
        d['stations'][0]['center']=10000;d['stations'][1]['center']=25000;d['stations'][2]['center']=49000
        d['objects'][0]['s']=15000;d['objects'][0].pop('anchor')
        d['operational_events']=dict(random_enabled=True,probability_percent=100,multi_task=True,task_interval_seconds=180)
        return d

    def test_multi_at_least_two_unique_once_and_cooldown(self):
        for seed in range(15):
            d=self.multi_route()
            with patch('operational_events.random.Random',return_value=random.Random(seed)):g=running(d)
            jobs=[e for e in g.incidents.records if e['random']]
            self.assertGreaterEqual(len(jobs),2);self.assertEqual(len(jobs),len({e['kind'] for e in jobs}))
            # Complete the actual lifecycle of every scheduled job.
            for e in jobs:
                if g.incidents.last_finished is not None:
                    g.t=g.incidents.last_finished+179.99;g.s=e['trigger']['s'];g.v=5;g.incidents.update()
                    self.assertEqual(e['status'],'pending');g.t+=.02
                g.s=max(g.s,e['trigger']['s'],g.incidents._warning_point(e));g.v=5;g.incidents.update()
                self.assertEqual(e['status'],'active',e)
                self.assertEqual(sum(x['status']=='active' for x in g.incidents.records),1)
                if e['kind'] in ('temporary_limit','construction'):g.s=e['end_s']+g.train['length']
                elif e['kind'] in ('signal_fault','signal_change','signal_section_fault'):g.s=g.incidents._signal_end(e)
                elif e['kind']=='track_obstruction':g.v=0;g.t+=10
                elif e['kind']=='skip_stop':g.s=g.incidents.runtime_stations[e['station_id']]['center']+g.train['length']/2
                elif e['kind']=='temporary_hold':
                    st=g.incidents.runtime_stations[e['station_id']];g.s=st['center']+g.train['length']/2
                    g.index=g.route.stations.index(st);g.v=0;g.t=max(g.t,st['arrival']);g.station_action()
                    g.t=g.release;g.station_action()
                else:
                    st=g.incidents.runtime_stations[e['station_id']];g.index=g.route.stations.index(st)+1;g.doors=False
                g.incidents.update();self.assertEqual(e['status'],'completed',e)

    def test_fixed_script_cannot_displace_reserved_multi_jobs(self):
        d=self.multi_route();d['event_definitions']=[event(id='long_script',start_s=1000,end_s=48000,trigger={'type':'time','seconds':0},announce_m=30000)]
        with patch('operational_events.random.Random',return_value=Rng(0)):g=running(d)
        first=next(e for e in g.incidents.records if e['random']);g.s=first['trigger']['s'];g.incidents.update()
        self.assertEqual(g.incidents.records[0]['status'],'pending')
        self.assertEqual(first['status'],'active')
        self.assertGreaterEqual(g.incidents.random_count,2)

    def test_multi_invalid_room_or_only_one_type_reports_before_drive(self):
        d=self.multi_route();d['operational_events']['types']={k:dict(enabled=k=='temporary_limit') for k in KINDS}
        with self.assertRaisesRegex(ValueError,'至少兩種'):create_game(d)
        d=route();d['operational_events']=dict(random_enabled=True,probability_percent=100,multi_task=True,task_interval_seconds=86400)
        with self.assertRaisesRegex(ValueError,'足夠行駛區間'):create_game(d)

    def test_multi_one_lottery_zero_threshold_and_backward(self):
        d=self.multi_route();d['operational_events']['probability_percent']=.01;rng=Rng(.9)
        with patch('operational_events.random.Random',return_value=rng):g=create_game(d)
        self.assertEqual(rng.draws,1);self.assertEqual(g.incidents.random_count,0)
        d['operational_events']['probability_percent']=100
        g=running(d,direction='backward');self.assertGreaterEqual(g.incidents.random_count,2)
        self.assertEqual(g.incidents.state()['events'],[])

    def test_new_fields_validate_and_round_trip(self):
        for key,bad in [('multi_task',1),('task_interval_seconds',179),('reaction_seconds',float('nan')),('obstruction_bonus',-1)]:
            d=route();d['operational_events']={key:bad}
            with self.assertRaises(ValueError):create_game(d)
        d=self.multi_route();g=running(d);self.assertEqual(g.route.data['operational_events'],d['operational_events'])

if __name__=='__main__':unittest.main()
