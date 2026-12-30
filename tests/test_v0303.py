"""Train/leg-dependent caution positions and live/timetable agreement."""
import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Route, ReverseRoute, TRAINS, create_game, automatic_schedule
from route_objects import migrate, object_issues
from safety_profiles import resolved_settings
from station_approach import StationApproaches
from wayside_generator import generate_objects
from signal_schedule import NormalSignalPlan
from dynamic_signals import SignalController, set_signal


def route(distance=6000, limit=300):
    total=distance+1000
    return migrate(dict(name='進站減速測試',global_limit=limit,terrain=[[0,0],[total,0]],
        segments=[dict(length=total,radius=0,mode='ground')],
        start_station=dict(name='起站',center=500),
        stations=[dict(name='終站',center=500+distance,arrival=5000,dwell=20)],
        safety=dict(system='ATC',profile_mode='auto')))


def model(data, train='metro', direction='forward'):
    r=Route(data,editing=True)
    if direction=='backward':r=ReverseRoute(r)
    r.safety_config=resolved_settings(data,TRAINS[train])
    return StationApproaches(r,TRAINS[train])


class StationApproaches0303(unittest.TestCase):
    def test_all_trains_both_directions_have_ordered_bounded_speed_stages(self):
        for train in TRAINS:
            for direction in ('forward','backward'):
                with self.subTest(train=train,direction=direction):
                    p=model(route(12000),train,direction).for_station(0)
                    speeds=[x['speed_kmh'] for x in p['stages']]
                    positions=[x['s'] for x in p['stages']]
                    self.assertEqual(speeds,sorted(speeds,reverse=True))
                    self.assertEqual(positions,sorted(positions))
                    self.assertTrue(all(p['previous_stop_s']<=x<p['stop_s'] for x in positions))
                    self.assertLessEqual(p['peak_kmh'],min(300,TRAINS[train]['vmax']))

    def test_short_leg_caps_attainable_speed_and_omits_high_codes(self):
        short=model(route(800),'hsr').for_station(0)
        long=model(route(16000),'hsr').for_station(0)
        self.assertLess(short['peak_kmh'],long['peak_kmh'])
        self.assertLess(len(short['stages']),len(long['stages']))
        self.assertEqual(len(short['stages']),1)

    def test_braking_capacity_changes_stage_positions_on_same_track(self):
        data=route(6000,120);r=Route(data,editing=True)
        train=copy.deepcopy(TRAINS['metro']);train.update(vmax=120,accel=1.)
        r.safety_config=resolved_settings(data,train)
        train['brake']=.7;weak=StationApproaches(r,train).for_station(0)
        train=copy.deepcopy(train);train['brake']=1.3;strong=StationApproaches(r,train).for_station(0)
        self.assertLess(weak['stages'][0]['s'],strong['stages'][0]['s'])

    def test_downhill_starts_caution_earlier_and_reverse_flips_grade(self):
        flat=route();down=route();total=sum(s['length'] for s in down['segments'])
        down['terrain']=[[0,300],[total,300-.025*total]]
        a=model(flat).for_station(0);b=model(down).for_station(0);c=model(down,direction='backward').for_station(0)
        self.assertLess(b['stages'][0]['s'],a['stages'][0]['s'])
        self.assertGreaterEqual(c['stages'][0]['s'],a['stages'][0]['s'])

    def test_jr_lamps_follow_actual_profile_speeds(self):
        p=model(route(12000),'e259').for_station(0)
        self.assertEqual([x['aspect'] for x in p['stages']],['yellow_green','yellow','double_yellow'])
        self.assertEqual(p['stages'][-1]['speed_kmh'],25)

    def test_skip_and_added_stop_replan_cached_leg_without_mutating_json(self):
        data=route();data['stations'].insert(0,dict(name='中站',center=3500,arrival=2000,dwell=20))
        m=model(data);before=copy.deepcopy(m.route.data)
        first=m.for_station(1)
        m.route.stations[0]['stop_enabled']=False
        skipped=m.for_station(1)
        self.assertGreater(skipped['available_m'],first['available_m'])
        self.assertIsNone(m.for_station(0))
        m.route.stations[0]['stop_enabled']=True
        self.assertEqual(m.for_station(1),first)
        self.assertEqual(m.route.data,before)

    def test_generated_stage_heads_preserve_identity_and_anchors(self):
        d=route(12000)
        a=generate_objects(d,'metro');b=generate_objects(a['route'],'metro')
        self.assertEqual(a['route'],b['route']);self.assertEqual(object_issues(a['route']),[])
        heads=[o for o in a['route']['objects'] if ':approach_' in o.get('generated',{}).get('key','')]
        self.assertTrue(heads)
        self.assertTrue(all(o.get('linked_station_id') for o in heads))
        self.assertGreater(a['stats']['progressive_signals'],0)
        self.assertTrue(a['stats']['station_approaches'])

    def test_high_speed_short_leg_never_places_approach_in_previous_station(self):
        data=route(800);out=generate_objects(data,'hsr')
        for p in out['stats']['station_approaches']:
            self.assertTrue(all(p['previous_stop_s']<=s['s']<=p['stop_s'] for s in p['stages']))
        self.assertGreater(out['stats']['merged_approach_stages'],0)
        self.assertTrue(out['warnings'])

    def test_live_colors_do_not_recede_when_driver_slows_down(self):
        d=generate_objects(route(6000,120),'metro')['route'];g=create_game(d,'metro')
        colors=[]
        for speed in (0,20,60,80):
            g.v=speed/3.6
            colors.append({o['id']:o['aspect'] for o in g._signal_controller.evaluate(g,True)} if hasattr(g,'_signal_controller') else self._heads(g))
        self.assertTrue(all(c==colors[0] for c in colors))

    def _heads(self,g):
        controller=SignalController(g)
        return {o['id']:o['aspect'] for o in controller.evaluate(g,True)}

    def test_actual_main_colors_match_scheduled_codes_on_approach(self):
        d=generate_objects(route(6000,120),'metro')['route']
        for direction in ('forward','backward'):
            g=create_game(d,'metro',direction=direction)
            plan=NormalSignalPlan(g.route,g.train,g.s)
            controller=SignalController(g)
            for position,speed in plan.codes:
                g.s=position-1e-6;g.v=0
                heads=controller.evaluate(g,True)
                head=next(x for x in heads if abs(x['s']-position)<1e-5 and x['type'] in ('entry','block','departure'))
                expected=g.train['vmax'] if head['aspect'] in ('green','red','off') else g.route.safety_config['aspect_speeds'][head['aspect']]
                self.assertAlmostEqual(speed,min(expected,g.train['vmax']))

    def test_fixed_and_manual_heads_remain_authored(self):
        d=route();d['objects']=[dict(id='authored',kind='signal',type='entry',s=6300,control='fixed',aspect='yellow_green',direction='forward')]
        g=create_game(d);head=SignalController(g).evaluate(g,True)[0]
        self.assertEqual(head['aspect'],'yellow_green')
        self.assertEqual(head['aspect_source'],'fixed')


if __name__=='__main__':unittest.main()
