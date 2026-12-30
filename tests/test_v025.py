"""Object identity, geometry mapping, compatibility and real HTTP integration."""
import copy
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_v024 import route
from engine import Route, create_game, split_route, automatic_schedule
from route_simplify import simplify_route
from route_objects import migrate, anchor_at, object_issues, inspect_route, service_objects, SIGNALS, SIGNS, ASPECTS
import app

def fixture():
    d=migrate(route())
    d['objects']=[dict(id='signal_A',kind='signal',type='departure',name='起站出發',s=900,
        direction='both',side='left',height=3,control='manual',aspect='red'),
        dict(id='sign_A',kind='sign',type='speed_warning',name='預告60',s=1800,direction='forward',side='right',height=2,value=60)]
    return migrate(d)

class WaysideTests(unittest.TestCase):
    def test_legacy_migration_preserves_content_and_no_input_mutation(self):
        d=route();old=copy.deepcopy(d);out=migrate(d)
        self.assertEqual(d,old);self.assertEqual(out['schema_version'],2)
        self.assertEqual(out['objects'],[]);self.assertEqual(out['stations'][0]['name'],d['stations'][0]['name'])
        self.assertEqual(out,migrate(out))

    def test_reject_future_schema_and_duplicate_identifiers(self):
        d=fixture();d['schema_version']=3
        with self.assertRaises(ValueError):Route(d,editing=True)
        d=fixture();d['objects'][0]['id']=d['segments'][0]['id']
        self.assertFalse(inspect_route(d)['ok'])

    def test_all_types_aspects_and_event_reservation_roundtrip(self):
        d=fixture();d['event_definitions']=[{'id':'future','trigger':{'s':1000},'action':{'kind':'temporary_limit','kmh':40},'enabled':False}]
        for kind,types in [('signal',SIGNALS),('sign',SIGNS)]:
            for t in types:
                o=copy.deepcopy(fixture()['objects'][0 if kind=='signal' else 1]);o['type']=t;o['kind']=kind;o['anchor']=anchor_at(d,o['s'])
                d['objects']=[o];self.assertEqual(Route(json.loads(json.dumps(d))).data['event_definitions'],d['event_definitions'])
        for aspect in ASPECTS:
            d=fixture();d['objects'][0]['aspect']=aspect;self.assertEqual(Route(d).objects[0]['aspect'],aspect)

    def test_invalid_numeric_enum_and_speed_signs_rejected(self):
        for key,value in [('s',float('nan')),('s',-1),('height',20),('aspect','blue'),('control','unsupported'),('direction','sideways'),('side','up')]:
            d=fixture();d['objects'][0][key]=value
            with self.assertRaises((ValueError,TypeError),msg=key):Route(d,editing=True)
        for value in [None,0,401]:
            d=fixture();d['objects'][1]['value']=value
            with self.assertRaises((ValueError,TypeError)):Route(d,editing=True)

    def test_split_keeps_chainage_object_ids_and_reanchors_both_sides(self):
        d=fixture();result=split_route(d,1200)['route']
        self.assertEqual([o['id'] for o in result['objects']],['signal_A','sign_A'])
        self.assertEqual([o['s'] for o in result['objects']],[900,1800])
        self.assertNotEqual(result['objects'][0]['anchor']['segment_id'],result['objects'][1]['anchor']['segment_id'])
        self.assertEqual(object_issues(result),[]);self.assertEqual(d['segments'][0]['length'],4000)

    def test_split_exact_object_boundary_and_repeated_split(self):
        d=split_route(fixture(),900)['route'];a=d['objects'][0]['anchor']
        self.assertEqual(a['segment_id'],d['segments'][1]['id']);self.assertEqual(a['offset_m'],0)
        d=split_route(d,1800)['route'];self.assertEqual(object_issues(d),[])
        self.assertEqual(d['objects'][1]['anchor']['offset_m'],0)

    def test_simplification_maps_objects_and_preserves_operational_data(self):
        d=fixture();d['segments']=[dict(id='s'+str(i),length=100,radius=0,mode='ground') for i in range(40)]
        for o in d['objects']:o['anchor']=anchor_at(d,o['s'])
        d['announcements']={'messages':{'departed':{'text':'開往 {terminal_station}'}}}
        out=simplify_route(d,5);self.assertTrue(out['changed']);r=out['route']
        self.assertEqual(object_issues(r),[]);self.assertEqual([o['id'] for o in r['objects']],['signal_A','sign_A'])
        self.assertEqual(r['announcements'],d['announcements'])
        for a,b in zip(d['objects'],r['objects']):
            self.assertAlmostEqual(a['s'],b['s']);self.assertEqual(a['aspect'] if a['kind']=='signal' else a['value'],b['aspect'] if b['kind']=='signal' else b['value'])

    def test_direction_filter_side_and_chainage(self):
        d=fixture();back=service_objects(d,'backward');self.assertEqual(len(back),1)
        self.assertEqual(back[0]['s'],3100);self.assertEqual(back[0]['side'],'right')
        self.assertEqual(d['objects'][0]['s'],900)

    def test_orphan_and_out_of_range_remain_editable_but_cannot_drive(self):
        d=fixture();d['objects'][0]['anchor']['segment_id']='deleted'
        self.assertTrue(Route(d,editing=True).warnings);self.assertFalse(inspect_route(d)['ok'])
        with self.assertRaises(ValueError):create_game(d)
        with self.assertRaises(ValueError):split_route(d,1500)
        d=fixture();d['objects'][0]['s']=5000
        self.assertFalse(inspect_route(d)['ok'])

    def test_duplicate_positions_warn_but_allow_driving(self):
        d=fixture();o=copy.deepcopy(d['objects'][0]);o['id']='other';d['objects'].append(o)
        result=inspect_route(d);self.assertTrue(result['ok']);self.assertTrue(any(i['severity']=='warning' for i in result['issues']))
        # Duplicate display objects are not an operational safety error.
        create_game(d)

    def test_signals_do_not_change_physics_limits_or_scoring(self):
        d=fixture();a=create_game(d);d['objects'][0]['aspect']='green';b=create_game(d)
        for g in (a,b):g.paused=False;g.notch=3
        for _ in range(100):a.tick(.01);b.tick(.01)
        self.assertEqual((a.s,a.v,a.limit(),a.state()['score']),(b.s,b.v,b.limit(),b.state()['score']))
        b.signal_overrides={'signal_A':'red'};self.assertEqual(b.state()['wayside'][0]['aspect'],'red')
        self.assertEqual(b.route.data['objects'][0]['aspect'],'green')

    def test_manual_override_not_persisted_in_route_and_resets_on_new_service(self):
        g=create_game(fixture());g.signal_overrides={'signal_A':'green'}
        self.assertEqual(g.state()['wayside'][0]['aspect'],'green')
        self.assertEqual(create_game(g.route.data).state()['wayside'][0]['aspect'],'red')

    def test_checker_covers_track_station_and_timetable(self):
        d=fixture();d['stations'][0]['platform']=20;d['stations'][0]['arrival']=None
        result=inspect_route(d);self.assertTrue(result['ok']);self.assertGreaterEqual(len(result['issues']),2)
        d['segments'][0].update(mode='absolute',z_start=0,z_end=0)
        d['segments'].append(dict(id='disjoint',length=100,radius=0,mode='absolute',z_start=10,z_end=10))
        self.assertFalse(inspect_route(d)['ok'])

    def test_http_check_manual_session_guard_fixed_signal_and_export(self):
        app.GAME=create_game(fixture());server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(server.server_port)
        def post(path,data):
            req=urllib.request.Request(base+'/api/'+path,json.dumps(data).encode(),{'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
        try:
            sid=app.GAME.journal.session_id
            self.assertTrue(post('check-route',{'route':fixture()})['ok'])
            changed=post('signal',{'id':'signal_A','aspect':'green','session_id':sid})
            self.assertEqual(changed['wayside'][0]['aspect'],'green')
            with self.assertRaises(urllib.error.HTTPError):post('signal',{'id':'signal_A','aspect':'red','session_id':'stale'})
            with self.assertRaises(urllib.error.HTTPError):post('signal',{'id':'signal_A','aspect':'blue','session_id':sid})
            with urllib.request.urlopen(base+'/api/init') as r:first=json.load(r)
            with urllib.request.urlopen(base+'/api/init') as r:second=json.load(r)
            self.assertEqual(first['route'],second['route']);self.assertEqual(first['route']['objects'][0]['aspect'],'red')
            d=fixture();d['objects'][0]['control']='fixed';post('load',{'route':d})
            with self.assertRaises(urllib.error.HTTPError):post('signal',{'id':'signal_A','aspect':'green','session_id':app.GAME.journal.session_id})
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
