"""Incident -> authoritative wayside state, including a pre-existing controller."""
import copy
import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import create_game
from dynamic_signals import set_signal
from test_v026 import route
from test_v0253 import fixture as station_route
import app


def signal_route(control='automatic',direction='both'):
    d=route();d['objects']=[]
    for key,kind,position in [('approach','block',800),('distant','distant',900),('gate','block',1100),('inside','block',1500),('after','block',2300)]:
        d['objects'].append(dict(id=key,name=key,kind='signal',type=kind,s=position,control=control,aspect='green',direction=direction))
    return d


def slow(kind='temporary_limit',**kw):
    return dict(dict(id='slow',kind=kind,name='臨時慢行',start_s=1200,end_s=1800,speed_kmh=40,announce_m=500,
                     trigger={'type':'time','seconds':0}),**kw)


def lights(g):return {o['id']:o for o in g.state()['wayside'] if o['kind']=='signal'}


def render_fixture():
    """Actual engine snapshots consumed by the composed-canvas regression."""
    d=signal_route('fixed')
    d['objects']=[dict(d['objects'][2],s=730)]
    d['event_definitions']=[slow(release='duration',duration_seconds=1)]
    g=create_game(d,mode='classic');g.s=700;g.t=.1
    before=g.state();g.incidents.update();active=g.state()
    g.t=2;g.incidents.update();restored=g.state()
    d['event_definitions']=[dict(id='fault',kind='signal_fault',signal_id='gate',announce_m=500,trigger={'type':'time','seconds':0})]
    f=create_game(d,mode='classic');f.s=700;f.t=.1;f.incidents.update();fault=f.state()
    d['event_definitions']=[dict(id='obstacle',kind='track_obstruction',reaction_seconds=1.5,trigger={'type':'time','seconds':0})]
    o=create_game(d,mode='classic');o.s=700;o.v=20;o.t=.1;o.incidents.update();obstacle=o.state()
    return dict(profile=g.route.profile(step=5),before=before,active=active,restored=restored,fault=fault,obstacle=obstacle)


class IncidentSignals0261a(unittest.TestCase):
    def test_slow_and_construction_caution_existing_heads_all_controls(self):
        for control in ('automatic','manual','fixed'):
            for kind in ('temporary_limit','construction'):
                with self.subTest(control=control,kind=kind):
                    d=signal_route(control);d['event_definitions']=[slow(kind)]
                    g=create_game(d);g.s=700;g.t=.1;before=copy.deepcopy(g.route.data)
                    baseline=lights(g)
                    self.assertEqual(baseline['gate']['aspect'],'green')
                    controller=g._signal_controller;g.incidents.update();out=lights(g)
                    self.assertIs(controller,g._signal_controller)
                    self.assertEqual(out['gate']['aspect'],'yellow');self.assertEqual(out['inside']['aspect'],'yellow')
                    self.assertEqual(out['approach']['aspect'],'double_yellow');self.assertEqual(out['distant']['aspect'],'double_yellow')
                    # 0.3.0.3 may already show a station approach code here;
                    # the event must leave every beyond-section head unchanged.
                    self.assertEqual(out['after']['aspect'],baseline['after']['aspect'])
                    self.assertEqual(out['gate']['aspect_source'],'incident');self.assertIn('40 km/h',out['gate']['aspect_reason'])
                    self.assertIn('臨時慢行',out['approach']['aspect_reason']);self.assertEqual(g.route.data,before)

    def test_no_lights_before_publication_and_expiry_restores_same_controls(self):
        for control in ('automatic','manual','fixed'):
            d=signal_route(control);d['event_definitions']=[slow(release='duration',duration_seconds=1)]
            g=create_game(d);g.s=699;g.t=1;g.incidents.update();self.assertEqual(lights(g)['gate']['aspect'],'green')
            g.s=700;g.incidents.update();self.assertEqual(lights(g)['gate']['aspect'],'yellow')
            g.t=2.1;g.incidents.update();out=lights(g)
            self.assertEqual(out['gate']['aspect'],'green');self.assertEqual(out['gate']['aspect_source'],control)

    def test_restrictions_keep_existing_red_and_off_and_restore_override(self):
        for aspect in ('red','off','white'):
            d=signal_route('manual');d['event_definitions']=[slow(release='duration',duration_seconds=1)]
            g=create_game(d);g.s=700;g.t=1;set_signal(g,'gate',aspect)
            g.incidents.update();out=lights(g)['gate']
            self.assertEqual(out['aspect'],'yellow' if aspect=='white' else aspect)
            g.t=2.1;g.incidents.update();self.assertEqual(lights(g)['gate']['aspect'],aspect)
            self.assertEqual(g.signal_overrides['gate'],aspect)

    def test_obstruction_red_and_approach_warning_clear_after_success(self):
        for control in ('automatic','manual','fixed'):
            d=signal_route(control)
            d['objects']=[dict(d['objects'][0],id='previous',s=720),dict(d['objects'][2],s=750)]
            d['event_definitions']=[dict(id='o',kind='track_obstruction',reaction_seconds=1.5,trigger={'type':'time','seconds':0})]
            g=create_game(d,mode='classic');g.s=700;g.v=20;g.t=1;self.assertEqual(lights(g)['gate']['aspect'],'green')
            g.incidents.update();out=lights(g)
            self.assertEqual(out['gate']['aspect'],'red');self.assertEqual(out['previous']['aspect'],'yellow')
            self.assertIn('軌道異物',out['gate']['aspect_reason'])
            g.t=10;g.s=710;g.v=0;g.incidents.update()
            self.assertEqual(lights(g)['gate']['aspect'],'green');self.assertEqual(g.incidents.records[0]['status'],'completed')

    def test_skip_stop_refreshes_cached_station_binding_both_directions(self):
        for direction in ('forward','backward'):
            d=station_route('both');sid=d['stations'][0]['id']
            d['event_definitions']=[dict(id='skip',kind='skip_stop',station_id=sid,trigger={'type':'time','seconds':0})]
            g=create_game(d,direction=direction);g.t=1
            st=g.incidents.runtime_stations[sid];g.s=st['center']-300
            # Use a correctly positioned departure head in each service direction.
            canonical=g.route.length-(st['center']+140) if direction=='backward' else st['center']+140
            d['objects']=[dict(id='exit',name='出發',kind='signal',type='departure',s=canonical,control='automatic',aspect='green',direction=direction,linked_station_id=sid)]
            g=create_game(d,direction=direction);g.t=1;g.s=st['center']-300
            self.assertEqual(lights(g)['exit']['aspect'],'red');g.incidents.update();out=lights(g)['exit']
            self.assertEqual(out['aspect'],'green');self.assertIn('臨時不停靠',out['aspect_reason'])
            self.assertFalse(g.incidents.runtime_stations[sid]['stop_enabled'])

    def test_extended_dwell_restricts_departure_through_extra_wait_until_doors_close(self):
        for control in ('automatic','manual','fixed'):
            d=station_route();d['objects']=[next(o for o in d['objects'] if o['id']=='exit')];d['objects'][0]['control']=control
            d['event_definitions']=[dict(id='dwell',kind='extended_dwell',station_id=d['stations'][0]['id'],extra_dwell_seconds=30,trigger={'type':'time','seconds':10})]
            g=create_game(d);lights(g);g.paused=False;g.s=g.target()['stop'];g.t=10;g.incidents.update();g.t=200;g.station_action()
            self.assertEqual(g.release,250)  # station fixture has 20 seconds normal dwell.
            self.assertEqual(lights(g)['exit']['aspect'],'red');self.assertIn('延長停留',lights(g)['exit']['aspect_reason'])
            g.t=251;self.assertEqual(lights(g)['exit']['aspect'],'red')
            g.command('doors');self.assertEqual(lights(g)['exit']['aspect'],'green')
            self.assertEqual(g._signal_controller._live_station(g._signal_controller.signals[0])['dwell'],50)

    def test_explicit_change_fault_and_section_fault_on_fixed_manual_auto(self):
        for control in ('automatic','manual','fixed'):
            for kind in ('signal_change','signal_fault','signal_section_fault'):
                d=signal_route(control)
                e=dict(id='explicit',kind=kind,signal_id='gate',aspect='red',start_s=1100,end_s=1600,announce_m=500,trigger={'type':'time','seconds':0})
                d['event_definitions']=[e];g=create_game(d);g.s=700;g.t=.1;g.incidents.update()
                out=lights(g);self.assertEqual(out['gate']['aspect'],'red' if kind=='signal_change' else 'off')
                if kind=='signal_section_fault':self.assertEqual(out['inside']['aspect'],'off')

    def test_fault_wins_over_overlapping_green_change_independent_of_order(self):
        a=dict(id='fault',kind='signal_fault',signal_id='gate',announce_m=1000,trigger={'type':'time','seconds':0})
        b=dict(id='green',kind='signal_change',signal_id='gate',aspect='green',announce_m=1000,trigger={'type':'time','seconds':0})
        for rows in ([a,b],[b,a]):
            d=signal_route();d['event_definitions']=rows;g=create_game(d);g.s=700;g.t=1;g.incidents.update()
            self.assertEqual(lights(g)['gate']['aspect'],'off')
            g.s=1100;g.incidents.update();self.assertNotEqual(lights(g)['gate']['aspect_source'],'incident')

    def test_backward_slow_interval_and_other_direction_exclusion(self):
        d=signal_route();d['event_definitions']=[slow(announce_m=600)]
        d['objects'].append(dict(d['objects'][0],id='other_direction',direction='forward'))
        g=create_game(d,direction='backward');g.s=7670;g.t=1
        g.incidents.update();out=lights(g)
        self.assertEqual(out['after']['aspect'],'yellow')
        self.assertNotIn('other_direction',out)
        self.assertEqual(g.route.data['objects'][0]['s'],800)

    def test_no_signal_route_has_no_phantom_heads_or_extra_physics_effects(self):
        d=signal_route();d['event_definitions']=[slow()];empty=copy.deepcopy(d);empty['objects']=[]
        a=create_game(d);b=create_game(empty)
        for g in (a,b):g.s=700;g.t=1;g.v=10;g.paused=False;g.incidents.update();g.notch=0
        for _ in range(20):a.tick(.01);a.state();b.tick(.01);b.state()
        for attr in ('s','v','t','overspeed','emergencies','results'):self.assertEqual(getattr(a,attr),getattr(b,attr))
        self.assertEqual(b.state()['wayside'],[])

    def test_engine_render_fixture_has_live_green_yellow_green_off_red(self):
        f=render_fixture()
        self.assertEqual([f[k]['wayside'][0]['aspect'] for k in ('before','active','restored','fault','obstacle')],['green','yellow','green','off','red'])

    def test_http_state_exposes_actual_incident_aspect_and_reason(self):
        d=signal_route();d['event_definitions']=[slow()];app.GAME=create_game(d);app.GAME.s=700;app.GAME.t=1
        # Prime the same controller an existing browser session already uses.
        app.GAME.state();app.GAME.incidents.update()
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with urllib.request.urlopen('http://127.0.0.1:'+str(server.server_port)+'/api/state') as r:state=json.load(r)
            head=next(o for o in state['wayside'] if o['id']=='gate')
            self.assertEqual(head['aspect'],'yellow');self.assertEqual(head['aspect_source'],'incident')
            self.assertIn('限速 40',head['aspect_reason'])
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':
    if '--render-fixture' in sys.argv:print(json.dumps(render_fixture(),ensure_ascii=False))
    else:unittest.main()
