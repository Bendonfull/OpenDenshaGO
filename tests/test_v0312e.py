"""Fair incident notice, actual braking and independent ATC authority."""
import copy
import random
import unittest
from unittest.mock import patch
from engine import create_game,TRAINS
from route_objects import migrate
from operational_events import OperationalEvents,KINDS
from dynamic_signals import set_signal


def route(kind='temporary_limit',system='ATC',weather='fog',grade=0,adhesion='normal'):
    return migrate(dict(name='安全預告測試',start_time=25200,global_limit=300,
        terrain=[[0,1500],[50000,1500+50000*grade]],segments=[dict(length=50000,radius=0,mode='ground')],
        start_station=dict(name='起點',center=1000,platform=1000),
        stations=[dict(name='終點',center=46000,platform=1000,arrival=1800,dwell=20)],
        objects=[dict(id='sig'+str(i),kind='signal',type='block',name='閉塞'+str(i),s=i,
                      direction='both',control='manual',aspect='green') for i in range(1500,44000,2000)],
        safety=dict(system=system),environment=dict(enabled=True,weather=weather,adhesion=adhesion,
                      passengers=dict(mode='fixed',initial=dict(mode='fixed',unit='count',value=457))),
        event_definitions=[dict(id='event',kind=kind,start_s=12000,end_s=12500,speed_kmh=60,
                      trigger=dict(type='distance',s=11000),announce_m=1500,reaction_seconds=3)]))


def published(kind='temporary_limit',system='ATC',weather='fog',grade=0,adhesion='normal',speed=300,train='hsr',direction='forward'):
    g=create_game(route(kind,system,weather,grade,adhesion),train,direction=direction)
    g.s=5000;g.v=speed/3.6;g.t=1;g.paused=False;g.notch=5
    e=g.incidents.records[0];e['random']=True;e['trigger']=dict(type='distance',s=g.s)
    g.incidents.update();g.safety.step()
    return g,e


def drive_to_target(g,e,brake):
    for _ in range(300):
        g.tick(.01)
        if g.safety.emergency or g.failure:return
    if brake=='EB':g.command('emergency')
    else:g.notch=-brake
    target=0 if e['kind']=='track_obstruction' else e['speed_kmh']
    for _ in range(40000):
        g.tick(.01)
        if g.safety.emergency or g.failure or g.v*3.6<=target+.002:return
    raise AssertionError('Braking never reached target')


class IncidentNotice0312e(unittest.TestCase):
    def setUp(self):
        setting=patch('runtime_planning.DEFER_SECONDS',1000000);setting.start();self.addCleanup(setting.stop)

    def test_speed_and_construction_allow_reaction_then_b7_b8_without_atc_eb(self):
        cases=[('temporary_limit',7,'fog',0,'normal',300),
               ('temporary_limit',8,'heavy_rain',0,'normal',300),
               ('construction',7,'fog',-.015,'normal',300),
               ('construction',8,'heavy_rain',0,'low',200)]
        for kind,brake,weather,grade,adhesion,speed in cases:
            with self.subTest(kind=kind,brake=brake,weather=weather):
                g,e=published(kind,weather=weather,grade=grade,adhesion=adhesion,speed=speed)
                self.assertEqual(e['status'],'active');self.assertFalse(g.safety.emergency)
                self.assertGreater(e['start_s']-g.s,1500)
                drive_to_target(g,e,brake)
                self.assertFalse(g.safety.emergency,g.safety.reason);self.assertFalse(g.failure)
                self.assertLessEqual(g.v*3.6,60.002);self.assertGreater(g.v,0)
                self.assertLess(g.s,e['start_s'])

    def test_emergency_notice_allows_reaction_then_b7_or_manual_eb(self):
        for brake in (7,'EB'):
            with self.subTest(brake=brake):
                g,e=published('track_obstruction')
                self.assertEqual(e['status'],'active');self.assertFalse(g.safety.emergency)
                drive_to_target(g,e,brake)
                self.assertFalse(g.safety.emergency,g.safety.reason);self.assertFalse(g.failure)
                self.assertEqual(e['status'],'completed');self.assertEqual(g.v,0)
                self.assertLess(g.s,e['obstruction_s']);self.assertEqual(g.incidents.score_delta,10)

    def test_notice_distance_tracks_speed_load_weather_and_downhill(self):
        g=create_game(route(weather='clear'),'hsr');c=g.incidents
        slow=c.braking_plan(5000,150/3.6,60,3)
        fast=c.braking_plan(5000,300/3.6,60,3)
        self.assertGreater(fast['required_distance_m'],slow['required_distance_m']*2)
        for count in (0,2000):
            g.environment.passengers=count;g.environment.apply(replan=False)
            distance=c.braking_plan(5000,300/3.6,60,3)['required_distance_m']
            if count==0:empty=distance
            else:self.assertGreater(distance,empty)
        wet=create_game(route(weather='heavy_rain',adhesion='low'),'hsr')
        self.assertGreater(wet.incidents.braking_plan(5000,300/3.6,60,3)['required_distance_m'],fast['required_distance_m'])
        down=create_game(route(weather='clear',grade=-.015),'hsr')
        self.assertGreater(down.incidents.braking_plan(5000,300/3.6,60,3)['required_distance_m'],fast['required_distance_m'])

    def test_wet_to_tunnel_braking_is_stoppable_in_both_directions(self):
        for direction in ('forward','backward'):
            d=route(weather='heavy_rain',adhesion='low')
            d['segments']=[dict(length=8000,radius=0,mode='absolute',z_start=1499,z_end=1499),dict(length=34000,radius=0,mode='underground',offset=-1),dict(length=8000,radius=0,mode='absolute',z_start=1499,z_end=1499)]
            for o in d['objects']:o.pop('anchor',None)
            for e in d['event_definitions']:e.pop('anchors',None)
            g=create_game(d,'hsr',direction=direction);g.s=5000;g.v=200/3.6;g.t=1;g.paused=False;g.notch=5
            e=g.incidents.records[0];e['random']=True;e['trigger']=dict(type='distance',s=g.s)
            g.incidents.update();self.assertEqual(e['status'],'active')
            drive_to_target(g,e,7)
            self.assertFalse(g.failure);self.assertFalse(g.safety.emergency,g.safety.reason)
            self.assertLess(g.s,e['start_s']);self.assertLessEqual(g.v*3.6,60.002)

    def test_every_train_uses_its_own_current_braking_and_reaction_floor(self):
        for train,t in TRAINS.items():
            with self.subTest(train=train):
                g,e=published(train=train,speed=min(300,t['vmax']))
                self.assertEqual(e['status'],'active')
                self.assertGreaterEqual(e['braking_notice']['reaction_seconds'],3)
                self.assertEqual(e['braking_notice']['delivery_seconds'],.5)
                self.assertGreater(e['start_s'],e['braking_notice']['response_end_s'])
                self.assertFalse(g.safety.emergency)

    def test_fixed_distance_trigger_moves_earlier_without_moving_section(self):
        g=create_game(route(),'hsr');saved=copy.deepcopy(g.route.data)
        g.s=5000;g.v=300/3.6;g.t=1;g.paused=False;g.notch=5
        e=g.incidents.records[0];g.incidents.update()
        self.assertEqual(e['status'],'active');self.assertLess(g.s,e['trigger']['s'])
        self.assertEqual((e['start_s'],e['end_s']),(12000,12500));self.assertEqual(g.route.data,saved)
        self.assertFalse(g.safety.emergency)

    def test_late_timed_fixed_section_is_not_forced_on_a_fast_train(self):
        d=route();d['event_definitions'][0].update(start_s=5100,end_s=5600,trigger=dict(type='time',seconds=10),announce_m=30000)
        g=create_game(d,'hsr');g.s=5000;g.v=300/3.6;g.t=9;g.paused=False
        g.incidents.update();e=g.incidents.records[0];self.assertEqual(e['status'],'pending')
        g.t=10;g.incidents.update();g.safety.step()
        self.assertEqual(e['status'],'skipped');self.assertEqual(e['skip_reason'],'insufficient_braking_distance')
        self.assertEqual(g.limit(),300);self.assertFalse(g.safety.emergency);self.assertEqual(g.incidents.score_delta,0)

    def test_state_reports_current_distance_only_after_publication(self):
        d=route();g=create_game(d,'hsr');before=g.state()['operational_events']['events'];self.assertEqual(before,[])
        g.s=5000;g.v=300/3.6;g.t=1;g.paused=False;e=g.incidents.records[0];e['random']=True;e['trigger']['s']=g.s
        g.incidents.update();first=g.incidents.state()['active'][0]
        self.assertEqual(first['recommended_brake'],'B7～B8');self.assertEqual(first['target_speed_kmh'],60)
        g.s+=100;second=g.incidents.state()['active'][0]
        self.assertAlmostEqual(first['distance_to_target_m']-second['distance_to_target_m'],100)

    def test_forward_and_reverse_publish_in_service_direction_without_rewriting_json(self):
        for direction in ('forward','backward'):
            g,e=published(direction=direction);saved=copy.deepcopy(g.route.data)
            self.assertEqual(e['status'],'active');self.assertGreater(e['start_s'],g.s)
            self.assertLess(e['end_s']+g.train['length'],g.incidents.terminal())
            self.assertIn('km/h',e['message']);self.assertEqual(g.route.data,saved)

    def test_insufficient_route_space_never_clamps_an_obstacle_into_the_train(self):
        g=create_game(route('track_obstruction'),'hsr');g.s=g.incidents.terminal()-100;g.v=300/3.6;g.t=1;g.paused=False
        e=g.incidents.records[0];e['trigger']=dict(type='time',seconds=0);g.incidents.update()
        self.assertEqual(e['status'],'skipped');self.assertNotIn('obstruction_s',e);self.assertFalse(g.failure)

    def test_random_lottery_is_once_and_relocation_keeps_canonical_data(self):
        d=route();d['event_definitions']=[];d['operational_events']=dict(random_enabled=True,probability_percent=100,
            types={k:dict(enabled=k=='temporary_limit') for k in KINDS})
        g=create_game(d,'hsr');saved=copy.deepcopy(g.route.data);e=g.incidents.records[0]
        rng=g.incidents.rng.getstate();g.s=e['trigger']['s'];g.v=300/3.6;g.t=1;g.paused=False
        g.incidents.update()
        self.assertEqual(e['status'],'active');self.assertEqual(g.incidents.rng.getstate(),rng)
        self.assertEqual(g.route.data,saved);self.assertEqual(sum(r['random'] for r in g.incidents.records),1)

    def test_incident_warning_lamps_do_not_create_artificial_upstream_atc_codes(self):
        g,e=published();signals=g._signal_controller.evaluate(g,all_objects=True)
        cautions=[s for s in signals if s['aspect_source']=='incident']
        self.assertTrue(cautions)
        self.assertTrue(any(s['aspect']=='yellow' and s['protection_aspect']=='green' for s in cautions))
        self.assertTrue(all(s['protection_aspect']=='green' for s in cautions))
        self.assertGreaterEqual(g.safety.permitted,300)

    def test_independent_red_off_and_real_overspeed_still_trigger_protection(self):
        for aspect in ('red','off'):
            g,e=published();gate=next(o for o in g._signal_controller.main if o['s']>g.s)
            set_signal(g,gate['id'],aspect)
            signal=next(s for s in g._signal_controller.evaluate(g,all_objects=True) if s['id']==gate['id'])
            self.assertEqual(signal['protection_aspect'],aspect)
        g,e=published();g.s=e['start_s']+1;g.v=120/3.6;g.safety.step()
        self.assertTrue(g.safety.emergency);self.assertGreater(g.safety.permitted,0)


if __name__=='__main__':unittest.main()
