import json
import unittest
from unittest.mock import patch
from engine import create_game as _create_game, continue_service, split_route

def create_game(*args,**kwargs):
    g=_create_game(*args,**kwargs);g.t=.01;g.paused=False
    return g
from operational_events import KINDS, definitions
from route_objects import migrate, inspect_route


def route():
    return migrate(dict(name='事件測試線',start_station=dict(name='起點',center=150,dwell=10),
        terrain=[[0,0],[10000,0]],segments=[dict(length=10000,radius=0,mode='ground',limit=80)],
        stations=[dict(name='中途',center=2500,arrival=200,dwell=10),dict(name='中間',center=5000,arrival=400,dwell=10),dict(name='終點',center=9000,arrival=700,dwell=10)],
        objects=[dict(id='sig',name='測試號誌',kind='signal',type='block',control='automatic',aspect='green',s=4000,direction='both')]))

def event(**kw):
    e=dict(id='event1',kind='temporary_limit',name='慢行',enabled=True,start_s=1000,end_s=2000,speed_kmh=40,
           trigger=dict(type='distance',s=700),announce_m=300)
    return dict(e,**kw)

class Rng:
    def __init__(self,value=0):self.value=value;self.draws=0
    def random(self):self.draws+=1;return self.value
    def choice(self,rows):return rows[0]
    def choices(self,rows,weights,k):return [rows[0]]

class Events026(unittest.TestCase):
    def game(self,rows,**kw):
        d=route();d['event_definitions']=rows
        return create_game(d,**kw)

    def test_probability_bounds_and_nan_rejected(self):
        for value in [0,.00001,100.0001,float('nan'),True]:
            d=route();d['operational_events']={'probability_percent':value}
            with self.assertRaises(ValueError):create_game(d)
        for value in [.0001,.01,100]:
            d=route();d['operational_events']={'probability_percent':value};self.assertEqual(definitions(d)[0]['probability_percent'],value)

    def test_default_disabled_random_and_legacy_reservation_preserved(self):
        d=route();d['event_definitions']=[dict(id='future',enabled=False,trigger={'s':123})]
        g=create_game(d);self.assertFalse(g.incidents.drawn);self.assertEqual(g.route.data['event_definitions'],d['event_definitions']);self.assertEqual(g.incidents.config['probability_percent'],.01)

    def test_one_draw_at_100_percent_and_no_redraw_by_state_pause_mode(self):
        d=route();d['operational_events']=dict(random_enabled=True,probability_percent=100);rng=Rng()
        with patch('operational_events.random.Random',return_value=rng):g=create_game(d)
        for _ in range(20):g.state();g.command('pause');g.mode='classic';g.tick(.01)
        self.assertEqual(rng.draws,1);self.assertEqual(sum(e['random'] for e in g.incidents.records),1)

    def test_threshold_uses_percent_and_weight_does_not_change_chance(self):
        d=route();d['operational_events']=dict(random_enabled=True,probability_percent=.01,types={k:dict(weight=10000) for k in KINDS})
        for value,expected in [(0,1),(.000099,1),(.0001,0),(.99,0)]:
            with patch('operational_events.random.Random',return_value=Rng(value)):g=create_game(d)
            self.assertEqual(sum(e['random'] for e in g.incidents.records),expected)

    def test_unchecked_types_excluded_and_fixed_not_subject_to_random_cap(self):
        d=route();d['event_definitions']=[event(),event(id='event2')];d['operational_events']=dict(random_enabled=True,probability_percent=100)
        g=create_game(d);self.assertEqual(len(g.incidents.records),3)
        d['operational_events']['types']={k:dict(enabled=False) for k in KINDS};self.assertEqual(create_game(d).incidents.records,[])

    def test_limits_warning_radar_braking_and_tail_clearance(self):
        g=self.game([event()]);g.s=700;g.incidents.update();s=g.state()
        self.assertEqual(g.limit(),80);self.assertTrue(any(r['limit']==40 and r['distance']==300 for r in s['restrictions']));self.assertEqual(s['assistance']['target']['speed_kmh'],40)
        late=self.game([event(trigger=dict(type='distance',s=1500))]);late.s=1200;late.incidents.update();self.assertEqual(late.limit(),80);late.s=1500;late.incidents.update();self.assertEqual(late.limit(),40)
        g.s=1000;g.incidents.update();self.assertEqual(g.limit(),40)
        g.s=2000+g.train['length']-.01;g.incidents.update();self.assertEqual(g.limit(),40)
        g.s+=.02;g.incidents.update();self.assertEqual(g.limit(),80);self.assertEqual(g.incidents.records[0]['status'],'completed')

    def test_overlap_minimum_and_overspeed_without_physical_derailment_change(self):
        g=self.game([event(),event(id='lower',speed_kmh=25),event(id='higher',speed_kmh=100)]);base=g.derailment_limit()
        g.s=700;g.incidents.update()  # Publish before entering the section.
        g.s=1200;g.v=50/3.6;g.paused=False;self.assertEqual(g.limit(),25);g.tick(.01)
        self.assertEqual(g.overspeed,.01);self.assertIsNone(g.failure);self.assertEqual(g.derailment_limit(),base)

    def test_time_expiration_holds_while_train_occupies_section(self):
        g=self.game([event(release='duration',duration_seconds=1,trigger=dict(type='time',seconds=2))]);g.t=2;g.s=1000;g.incidents.update();g.t=10;g.incidents.update();self.assertEqual(g.limit(),40)
        g.s=2000+g.train['length'];g.incidents.update();self.assertEqual(g.limit(),80)

    def test_time_preconditions_and_dependency(self):
        first=event(release='duration',duration_seconds=1,trigger=dict(type='time',seconds=2))
        second=event(id='second',depends_on='event1',precondition='moving',trigger=dict(type='time',seconds=0))
        g=self.game([first,second]);g.s=700;g.t=2;g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active')
        g.t=4;g.incidents.update();self.assertEqual(g.incidents.records[1]['status'],'pending');g.v=1;g.incidents.update();self.assertEqual(g.incidents.records[1]['status'],'active')

    def test_dwell_extends_once_and_following_schedule_moves(self):
        d=route();st=d['stations'][0];d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=st['id'],extra_dwell_seconds=30,trigger=dict(type='station',station_id=st['id']))]
        g=create_game(d);g.s=2000;g.incidents.update();g.incidents.update();self.assertEqual(g.route.stations[0]['dwell'],40);self.assertEqual(g.route.stations[1]['predicted_arrival'],430);self.assertEqual(g.route.data['stations'][1]['arrival'],400)
        g.s=g.target()['stop'];g.t=200;g.paused=False;g.station_action();self.assertEqual(g.release,240)
        g.command('skip_dwell');self.assertEqual(g.release-g.t,5);g.tick(5);self.assertEqual(g.release-g.t,0)

    def test_dwell_during_open_doors_extends_release(self):
        d=route();d['event_definitions']=[dict(id='late',kind='extended_dwell',station_id=d['stations'][0]['id'],extra_dwell_seconds=20,trigger=dict(type='time',seconds=205))]
        g=create_game(d);g.s=g.target()['stop'];g.t=200;g.paused=False;g.station_action();g.t=205;g.incidents.update();self.assertEqual(g.release,230)

    def test_skip_stop_passes_without_missed_and_terminal_protected(self):
        d=route();d['event_definitions']=[dict(id='skip',kind='skip_stop',station_id=d['stations'][0]['id'],trigger=dict(type='time',seconds=0))]
        g=create_game(d);g.s=2000;g.paused=False;g.incidents.update();self.assertFalse(g.target()['stop_enabled']);g.s=g.target()['stop'];g.v=5;g.tick(.01)
        self.assertTrue(g.results[-1]['passed']);self.assertFalse(g.results[-1]['missed']);self.assertTrue(g.route.data['stations'][0].get('stop_enabled',True))
        d['event_definitions'][0]['station_id']=d['stations'][-1]['id'];g=create_game(d);g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'skipped');self.assertTrue(g.route.stations[-1]['stop_enabled'])

    def test_signal_layer_restores_manual_after_passing(self):
        g=self.game([dict(id='sig_event',kind='signal_fault',signal_id='sig',duration_seconds=10,trigger=dict(type='time',seconds=0))]);g.s=3000;g.signal_overrides={'sig':'white'};g.incidents.update()
        self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='sig')['aspect'],'off');g.t=10;g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active');g.s=4000;g.incidents.update()
        self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='sig')['aspect'],'white');self.assertEqual(g.route.data['objects'][0]['aspect'],'green')

    def test_backward_interval_and_midroute_exclusion(self):
        d=route();d['event_definitions']=[event()];g=create_game(d,direction='backward');e=g.incidents.records[0]
        self.assertEqual((e['start_s'],e['end_s']),(8000,9000));g.s=8500;g.incidents.update();self.assertEqual(g.limit(),40)
        d['event_definitions']=[dict(id='early',kind='skip_stop',station_id=d['stations'][0]['id'],trigger=dict(type='time',seconds=0))];g=create_game(d,start_station=1);self.assertEqual(g.incidents.records[0]['status'],'skipped')

    def test_continuation_draws_new_service(self):
        d=route();d['operational_events']=dict(random_enabled=True,probability_percent=100);rng=Rng()
        with patch('operational_events.random.Random',return_value=rng):
            g=create_game(d);g.done=True;g.results=[dict(score=100,missed=False)];g.v=0;g.index=len(g.route.stations);n=continue_service(g)
        self.assertEqual(rng.draws,2);self.assertNotEqual(g.journal.session_id,n.journal.session_id)

    def test_bad_references_cycles_and_orphan_anchors_block_apply(self):
        for e in [event(depends_on='missing'),event(depends_on='event1'),event(anchors={'start_s':{'segment_id':'deleted','orphaned':True}}),dict(id='bad',kind='signal_fault',signal_id='missing',trigger={'type':'time','seconds':0})]:
            d=route();d['event_definitions']=[e];self.assertFalse(inspect_route(d)['ok'])

    def test_split_and_json_keep_positions_and_identity(self):
        d=route();d['event_definitions']=[event()];out=split_route(d,1500)['route'];self.assertEqual(out['event_definitions'],d['event_definitions']);g=create_game(json.loads(json.dumps(out)));g.s=1200;g.incidents.update();self.assertEqual(g.limit(),40)

if __name__=='__main__':unittest.main()
