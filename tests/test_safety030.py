import copy
import json
import math
import unittest
from engine import create_game, continue_service, split_route, TRAINS
from safety import SafetyController
from dynamic_signals import set_signal
from route_objects import migrate, inspect_route


def route(system='ATP',aspect='red',control='manual',signal_s=2000):
    return migrate(dict(name='保安驗收線',safety=dict(system=system),global_limit=120,
        terrain=[[0,0],[10000,0]],segments=[dict(length=10000,radius=0,mode='ground',limit=120)],
        start_station=dict(name='起點',center=200,dwell=10),
        stations=[dict(name='中途',center=4000,arrival=300,dwell=10),dict(name='終點',center=9000,arrival=650,dwell=10)],
        objects=[dict(id='signal1',kind='signal',type='block',name='防護號誌',s=signal_s,direction='both',aspect=aspect,control=control)]))


def game(system='ATP',**kw):
    g=create_game(route(system,**kw));g.paused=False
    return g


def at(g,s,v):
    g.s=s;g.v=v/3.6;g.safety=SafetyController(g);return g


def run(g,seconds):
    for i in range(round(seconds*100)):
        g.tick(.01)
        if g.done:break


class Safety030(unittest.TestCase):
    def test_legacy_off_and_same_dynamics(self):
        d=route();d.pop('safety');a=create_game(d);b=create_game(dict(d,safety={'system':'off'}))
        for g in (a,b):g.paused=False;g.notch=5;run(g,10)
        self.assertEqual((a.s,a.v,a.notch),(b.s,b.v,b.notch));self.assertFalse(a.safety.enabled)

    def test_reject_invalid_configuration(self):
        for bad in [None,{'system':'ATO'},{'reaction_seconds':float('nan')},{'ack_seconds':True},
                    {'warning_margin_kmh':5,'service_margin_kmh':3},{'aspect_speeds':{'red':40}}]:
            d=route();d['safety']=bad
            with self.subTest(bad=bad),self.assertRaises(ValueError):create_game(d)

    def test_four_profiles_and_train_support(self):
        for system in ['ATS-S','ATS-P','ATC','ATP']:
            for train in TRAINS:
                with self.subTest(system=system,train=train):
                    d=route(system);d['start_station']['center']=500;g=create_game(d,train);self.assertEqual(g.safety.system,system)

    def test_warning_service_and_emergency_levels(self):
        for speed,status in [(82.5,'warning'),(84,'service'),(91,'emergency')]:
            g=game(aspect='green');g.route.global_limit=80;g.route._speed_cache={};at(g,800,speed);g.safety.step()
            self.assertEqual(g.safety.status,status)

    def test_power_is_cut_without_rewriting_driver(self):
        g=at(game(aspect='green'),800,84);g.route.global_limit=80;g.route._speed_cache={};g.notch=5
        before=g.v;g.tick(.01)
        self.assertEqual(g.notch,5);self.assertEqual(g.state()['effective_notch'],-8);self.assertLess(g.v,before)

    def test_service_hysteresis_and_release(self):
        g=at(game(aspect='green'),800,84);g.route.global_limit=80;g.route._speed_cache={}
        g.safety.step();self.assertEqual(g.safety.brake_level,8)
        g.v=82/3.6;g.safety.step();self.assertEqual(g.safety.brake_level,8)
        g.v=80/3.6;g.safety.step();self.assertEqual(g.safety.brake_level,0)

    def test_eb_cannot_be_cancelled_by_power_coast_or_x(self):
        g=at(game(aspect='green'),800,100);g.route.global_limit=80;g.route._speed_cache={};g.tick(.01)
        self.assertTrue(g.safety.emergency)
        for cmd in ['power','coast','release','reverse']:
            g.command(cmd);self.assertTrue(g.safety.emergency)
        g.command('safety_confirm');self.assertIn('完全停車',g.message)
        g.v=0;g.notch=5;g.command('safety_confirm');self.assertIn('N',g.message)
        g.command('coast');g.command('safety_confirm');self.assertFalse(g.safety.emergency)

    def test_driver_emergency_and_safety_are_independent(self):
        g=at(game(aspect='green'),800,100);g.route.global_limit=80;g.route._speed_cache={};g.safety.step();g.command('emergency')
        g.v=0;g.command('safety_confirm');self.assertTrue(g.emergency);self.assertFalse(g.safety.emergency)
        g.command('release');self.assertFalse(g.state()['effective_emergency'])

    def test_red_curve_stops_real_p5_train(self):
        for system in ['ATS-P','ATC','ATP']:
            g=at(game(system),500,70);g.notch=5;run(g,170)
            self.assertFalse(g.failure);self.assertLess(g.s,2000);self.assertLess(g.v,.1);self.assertGreater(g.s,1500)

    def test_zero_speed_curve_keeps_emergency_priority(self):
        g=at(game(),1997,50);g.safety.step()
        self.assertEqual(g.safety.permitted,0);self.assertTrue(g.safety.emergency)

    def test_hold_at_zero_curve_and_green_release(self):
        g=at(game(),1997,0);g.notch=5;run(g,1);self.assertEqual(g.s,1997);self.assertEqual(g.safety.status,'hold')
        set_signal(g,'signal1','green');run(g,1);self.assertGreater(g.s,1997)

    def test_green_pass_own_occupancy_never_trips(self):
        g=at(game(aspect='green',control='automatic',signal_s=1000),999.7,40);g.tick(.05)
        self.assertGreater(g.s,1000);self.assertFalse(g.safety.emergency);g.tick(.01);self.assertFalse(g.safety.emergency)
        self.assertEqual(next(o for o in g.state()['wayside'] if o['id']=='signal1')['aspect'],'red')

    def test_red_cross_is_detected_before_incident_release(self):
        g=at(game('ATS-S',signal_s=1000),999.9,40);g.tick(.05)
        self.assertTrue(g.safety.emergency)
        g.v=0;g.notch=0;g.command('safety_confirm');self.assertIn('重新開始',g.message)

    def test_fault_off_is_stop_not_green(self):
        for system in ['ATS-S','ATS-P','ATC','ATP']:
            g=at(game(system,aspect='off'),1500,40);g.safety.step()
            self.assertEqual(next(t for t in g.safety.targets if t['id']=='signal1')['speed'],0)

    def test_ats_s_timeout_and_confirm_does_not_authorize_red(self):
        g=at(game('ATS-S'),1450,30);g.tick(.01);self.assertEqual(g.safety.status,'acknowledge')
        run(g,5.1);self.assertTrue(g.safety.emergency)
        h=at(game('ATS-S'),1450,30);h.tick(.01);h.command('safety_confirm');self.assertFalse(h.safety.emergency)
        self.assertIn('仍須',h.message);self.assertTrue(h.safety.acknowledged)
        run(h,5.1);self.assertFalse(h.safety.emergency)
        self.assertEqual(next(t for t in h.safety.targets if t['id']=='signal1')['speed'],0)

    def test_pause_and_state_reads_do_not_advance_ack(self):
        g=at(game('ATS-S'),1450,10);g.tick(.01);g.paused=True
        before=(g.t,g.safety.ack_deadline,g.journal.seq)
        for _ in range(100):g.state();g.tick(.01)
        self.assertEqual((g.t,g.safety.ack_deadline,g.journal.seq),before)

    def test_temporary_40_curve_and_rear_release(self):
        d=route(aspect='green');d['event_definitions']=[dict(id='slow',kind='temporary_limit',name='40 慢行',start_s=2000,end_s=2500,speed_kmh=40,trigger=dict(type='time',seconds=0),announce_m=2000)]
        g=create_game(d);g.paused=False;g.s=1500;g.v=70/3.6;g.tick(.01)
        g.s=1900;g.v=60/3.6;g.tick(.01)
        self.assertLess(g.safety.permitted,80);self.assertEqual(next(t for t in g.safety.targets if t['kind']=='temporary_limit')['speed'],40)
        g.s=2500+g.train['length']-.1;g.v=0;g.tick(.01);self.assertEqual(g.limit(),40)
        g.s+=.2;g.tick(.01);self.assertGreater(g.limit(),40)

    def test_overlapping_temporary_and_permanent_lowest_wins(self):
        d=route(aspect='green');d['global_limit']=50
        d['event_definitions']=[dict(id='slow'+str(n),kind='temporary_limit',name='慢行',start_s=1500,end_s=2500,speed_kmh=v,trigger=dict(type='time',seconds=0),announce_m=2000) for n,v in enumerate([40,30])]
        g=create_game(d);g.paused=False;g.s=1800;g.tick(.01);self.assertEqual(g.safety.permitted,30)

    def test_downhill_curve_is_more_restrictive(self):
        a=at(game(),1800,60);d=route();d['terrain']=[[0,100],[10000,-100]];b=create_game(d);at(b,1800,60)
        self.assertLess(b.safety.permitted,a.safety.permitted)

    def test_reverse_service_targets_are_mirrored(self):
        d=route(signal_s=2000);g=create_game(d,direction='backward');self.assertEqual(next(t for t in g.safety.targets if t['id']=='signal1')['s'],8000)
        self.assertEqual(g.safety.system,'ATP');self.assertEqual(d['objects'][0]['s'],2000)

    def test_middle_start_ignores_passed_signals(self):
        g=create_game(route(),start_station=0);self.assertFalse(any(t['id']=='signal1' for t in g.safety.targets))

    def test_classic_has_identical_protection_but_no_curve(self):
        a=at(create_game(route(),mode='simple'),1700,70);b=at(create_game(route(),mode='classic'),1700,70)
        for g in (a,b):g.paused=False;g.tick(.01)
        self.assertEqual((a.v,a.s,a.safety.status),(b.v,b.s,b.safety.status));self.assertTrue(a.state()['safety']['curve']);self.assertEqual(b.state()['safety']['curve'],[])

    def test_ats_p_virtual_beacon_and_atc_codes(self):
        a=at(game('ATS-P'),1500,20);self.assertIsNotNone(a.safety.last_beacon)
        b=at(game('ATC'),1500,20);self.assertEqual(b.safety.permitted%5,0)
        self.assertEqual(b.safety.beacon_memory,{})

    def test_json_split_and_inspector_keep_settings_ids(self):
        d=route();out=split_route(json.loads(json.dumps(d)),1000)['route'];self.assertEqual(out['safety'],d['safety']);self.assertEqual(out['objects'][0]['id'],'signal1');self.assertTrue(inspect_route(out)['ok'])

    def test_turnback_resets_safety_session(self):
        g=game();g.safety._emergency('test');g.done=True;g.results=[dict(score=100,missed=False)];g.v=0;g.index=len(g.route.stations)
        new=continue_service(g);self.assertFalse(new.safety.emergency);self.assertEqual(new.safety.system,'ATP');self.assertNotEqual(new.journal.session_id,g.journal.session_id)

    def test_manual_override_expiration_refreshes_authority(self):
        g=at(game(aspect='green',control='automatic'),1700,0);set_signal(g,'signal1','red',1);g.tick(.01)
        self.assertTrue(any(t['id']=='signal1' and t['speed']==0 for t in g.safety.targets));run(g,1.1)
        self.assertFalse(any(t['id']=='signal1' and t['speed']==0 for t in g.safety.targets))

    def test_signal_fault_repairs_after_stopped_wait_when_safety_enabled(self):
        d=route(aspect='green');d['event_definitions']=[dict(id='fault',kind='signal_fault',name='故障',signal_id='signal1',trigger=dict(type='time',seconds=0),duration_seconds=2,announce_m=2000)]
        g=create_game(d);g.paused=False;g.s=1995;g.tick(.01);self.assertEqual(g.incidents.records[0]['status'],'active')
        run(g,2.1);self.assertEqual(g.incidents.records[0]['status'],'completed')
        self.assertFalse(any(t['id']=='signal1' and t['speed']==0 for t in g.safety.targets))

    def test_route_end_is_protected(self):
        d=route(aspect='green');g=create_game(d);at(g,9500,60);g.paused=False;g.index=len(g.route.stations);g.notch=5;run(g,60)
        self.assertFalse(g.failure);self.assertLess(g.s,g.route.length);self.assertLess(g.v,.1)

    def test_all_train_profiles_stop_on_downhill_with_power_left_on(self):
        for train in TRAINS:
            for system in ['ATS-P','ATC','ATP']:
                with self.subTest(train=train,system=system):
                    d=route(system,signal_s=12000);d['segments'][0]['length']=20000;d['terrain']=[[0,200],[20000,0]]
                    d['global_limit']=400;d['segments'][0]['limit']=400;d['stations']=[dict(name='終點',center=19000,arrival=2000,dwell=10)]
                    d['start_station']['center']=500
                    g=create_game(d,train);at(g,1000,min(300,g.train['vmax']*.8));g.notch=len(g.traction.limits);g.paused=False
                    for i in range(90000):
                        g.tick(.01)
                        if g.v<.001 or g.done:break
                    run(g,2)
                    self.assertFalse(g.failure);self.assertLess(g.s,12000);self.assertLess(g.v,.1)

    def test_ats_s_green_then_new_red_requires_new_ack(self):
        g=at(game('ATS-S'),1500,20);g.tick(.01);g.command('safety_confirm')
        self.assertTrue(g.safety.acknowledged)
        set_signal(g,'signal1','green');g.tick(.01);self.assertFalse(g.safety.acknowledged)
        set_signal(g,'signal1','red');g.tick(.01);self.assertEqual(g.safety.status,'acknowledge')

    def test_obstruction_stop_scores_and_releases_with_safety(self):
        d=route(aspect='green');d['event_definitions']=[dict(id='obstacle',name='異物',kind='track_obstruction',reaction_seconds=1.5,trigger=dict(type='time',seconds=0),precondition='moving')]
        g=create_game(d);at(g,2500,60);g.paused=False;g.notch=5
        g.tick(.01);self.assertEqual(g.incidents.records[0]['status'],'active')
        stop=g.incidents.records[0]['obstruction_s']
        for _ in range(12000):
            g.tick(.01)
            if g.v<.001 or g.done:break
        self.assertFalse(g.failure);self.assertLess(g.s,stop);self.assertEqual(g.incidents.records[0]['status'],'completed');self.assertEqual(g.incidents.score_delta,10)

    def test_ats_s_dwell_does_not_start_ack_timer(self):
        g=at(game('ATS-S'),1900,0);g.doors=True;run(g,10)
        self.assertFalse(g.safety.emergency);self.assertIsNone(g.safety.ack_deadline)

    def test_no_state_read_changes_canonical_data_or_random_draw(self):
        d=route();original=copy.deepcopy(d);g=create_game(d);before=(g.incidents.drawn,len(g.incidents.records),g.journal.seq)
        for i in range(50):g.state()
        self.assertEqual(d,original);self.assertEqual(g.route.data,original);self.assertEqual((g.incidents.drawn,len(g.incidents.records),g.journal.seq),before)

if __name__=='__main__':unittest.main()
