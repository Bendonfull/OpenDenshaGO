"""Automatic wayside generation, editing compatibility and real API isolation."""
import copy, json, sys, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import TRAINS, Route, create_game
from route_objects import migrate, object_issues, anchor_at
from wayside_generator import generate_objects, _view
import app

def fixture():
    return dict(name='自動配置測試',lat=25,lon=121,heading=0,terrain=[[0,0],[10000,0]],
        start_station=dict(name='起站',center=500,platform=None),
        stations=[dict(name='中站',center=4000,platform=None,arrival=300,dwell=20),dict(name='終站',center=9500,platform=None,arrival=700,dwell=20)],
        segments=[dict(length=3000,radius=0,mode='ground',limit=120),dict(length=1500,radius=0,mode='ground',limit=50),dict(length=5500,radius=0,mode='ground',limit=120)],
        announcements={'messages':{'departed':{'text':'前往 {terminal_station}'}}},event_definitions=[{'id':'future','enabled':False,'s':2000}])

class AutomaticWaysideTests(unittest.TestCase):
    def test_preview_is_pure_and_serializable_with_valid_anchors(self):
        d=fixture();before=copy.deepcopy(d);r=generate_objects(d)
        self.assertEqual(d,before);out=json.loads(json.dumps(r['route']))
        self.assertEqual(out['version'],json.loads((Path(__file__).resolve().parents[1]/'package.json').read_text())['version']);self.assertEqual(out['schema_version'],2)
        self.assertEqual(out['announcements'],d['announcements']);self.assertEqual(out['event_definitions'],d['event_definitions'])
        self.assertGreater(r['stats']['generated'],10);self.assertEqual(object_issues(out),[]);self.assertEqual(out,migrate(out))

    def test_selected_train_changes_block_spacing_and_stop_position(self):
        a=generate_objects(fixture(),'metro');b=generate_objects(fixture(),'shinkansen')
        self.assertGreater(b['stats']['recommended_spacing_m'],a['stats']['recommended_spacing_m'])
        for result,key in [(a,'metro'),(b,'shinkansen')]:
            signs=[o for o in result['route']['objects'] if o['type']=='stop_position' and o['direction']=='forward']
            self.assertEqual(signs[0]['s'],500+TRAINS[key]['length']/2)
            self.assertTrue(all(o['generated']['train_id']==key for o in result['route']['objects']))

    def test_warnings_respect_grade_both_directions(self):
        def warning(d,direction):
            r=generate_objects(d,'shinkansen',dict(direction=direction,signals=False,station_signs=False,kilometers=False))
            return next(o['s'] for o in r['route']['objects'] if o['type']=='speed_warning')
        flat=fixture();down=fixture();up=fixture()
        down['terrain']=[[0,200],[10000,0]];up['terrain']=[[0,0],[10000,200]]
        self.assertLess(warning(down,'forward'),warning(flat,'forward'));self.assertLess(warning(flat,'forward'),warning(up,'forward'))
        self.assertLess(warning(down,'backward'),warning(flat,'backward'));self.assertLess(warning(flat,'backward'),warning(up,'backward'))

    def test_effective_limits_use_full_train_release_and_curves(self):
        d=fixture();d['segments'][1].update(length=300,radius=200);d['segments'][2]['length']=6700
        out=generate_objects(d,'metro')['route'];route=Route(out,editing=True)
        for direction in ('forward','backward'):
            events=_view(route,direction).speed_events(TRAINS['metro'])
            signs=[o for o in out['objects'] if o['direction']==direction and o['type'] in ('speed_release','speed_limit')]
            for e in events:
                x=e['s'] if direction=='forward' else route.length-e['s']
                self.assertTrue(any(abs(o['s']-x)<1e-5 and o['value']==e['limit'] for o in signs))

    def test_manual_station_limit_starts_at_its_own_boundary_in_both_directions(self):
        d = fixture()
        d['global_limit'] = 300
        d['segments'] = [dict(length=length, radius=200000, mode='ground', limit=limit)
                         for length, limit in [(4000.1234567, None), (1800.75, 120),
                                               (800, 120), (3399.1265433, None)]]
        start = d['segments'][0]['length']
        end = sum(seg['length'] for seg in d['segments'][:3])
        out = generate_objects(d, 'hsr', {'signals': False, 'kilometers': False})['route']
        route = Route(out, editing=True)
        for direction, edge, release in [('forward', start, end + TRAINS['hsr']['length']),
                                          ('backward', end, start - TRAINS['hsr']['length'])]:
            signs = [obj for obj in out['objects'] if obj['direction'] == direction]
            limits = [obj for obj in signs if obj['type'] == 'speed_limit' and obj['value'] == 120]
            self.assertEqual(len(limits), 1)
            self.assertEqual(limits[0]['s'], edge)
            self.assertEqual(limits[0]['anchor']['offset_m'], 0.)
            advance = next(obj for obj in signs if obj['type'] == 'speed_warning' and obj['value'] == 120)
            self.assertGreater((edge - advance['s']) * (1 if direction == 'forward' else -1), 0)
            self.assertAlmostEqual(next(obj['s'] for obj in signs if obj['type'] == 'speed_release'), release)
            view = _view(route, direction)
            service_edge = edge if direction == 'forward' else route.length - edge
            self.assertEqual(view.permanent_train_speed_limit(service_edge - .01, TRAINS['hsr']), 300)
            self.assertEqual(view.permanent_train_speed_limit(service_edge, TRAINS['hsr']), 120)

    def test_reverse_direction_and_side_use_canonical_chainage(self):
        out=generate_objects(fixture(),'metro',dict(direction='backward',side='left'))['route']
        signals=[o for o in out['objects'] if o['kind']=='signal']
        self.assertTrue(signals);self.assertTrue(all(o['direction']=='backward' and o['side']=='right' for o in signals))
        stop=next(o for o in out['objects'] if o['type']=='stop_position' and '中站' in o['name'])
        self.assertEqual(stop['s'],4000-TRAINS['metro']['length']/2)

    def test_unfinished_route_without_stations_supports_both_directions(self):
        d=fixture();d.pop('start_station');d['stations']=[];out=generate_objects(d)['route']
        self.assertEqual(object_issues(out),[])
        self.assertEqual({o['direction'] for o in out['objects'] if o['kind']=='signal'},{'forward','backward'})

    def test_refresh_is_idempotent_with_stable_ids(self):
        a=generate_objects(fixture())['route'];b=generate_objects(a)['route'];self.assertEqual(a,b)
        append=generate_objects(b,options={'mode':'append'})
        self.assertEqual(append['stats']['generated'],0);self.assertEqual(append['route']['objects'],b['objects'])

    def test_preserves_manual_and_edited_auto_objects_on_refresh(self):
        d=generate_objects(fixture())['route'];edited=d['objects'][0];edited['name']='我手動修改';edited['generated']['edited']=True
        manual=copy.deepcopy(edited);manual.pop('generated');manual['id']='manual_one';manual['s']+=2
        manual['anchor']=anchor_at(d,manual['s']);d['objects'].append(manual)
        result=generate_objects(d,'shinkansen')['route']
        self.assertEqual(next(o for o in result['objects'] if o['id']==edited['id']),edited)
        self.assertEqual(next(o for o in result['objects'] if o['id']=='manual_one'),manual)
        self.assertEqual(sum(o.get('generated',{}).get('key')==edited['generated']['key'] for o in result['objects']),1)

    def test_refresh_only_replaces_selected_direction_and_categories(self):
        d=generate_objects(fixture())['route'];kept=[o for o in d['objects'] if o['direction']=='backward' or o['kind']=='sign']
        out=generate_objects(d,'shinkansen',dict(direction='forward',speed_signs=False,station_signs=False,kilometers=False))['route']
        for obj in kept:self.assertIn(obj,out['objects'])

    def test_station_boundaries_stop_flags_and_block_exclusions(self):
        d=fixture();d['stations'][0]['stop_enabled']=False;r=generate_objects(d,options={'block_spacing_m':100});out=r['route']
        self.assertFalse(any(o['type']=='stop_position' and '中站' in o['name'] for o in out['objects']))
        for o in out['objects']:
            if o['type']=='block':
                for center in [500,4000,9500]:self.assertGreater(abs(o['s']-center),TRAINS['metro']['length']/2+20)
        self.assertTrue(any('建議值' in w for w in r['warnings']))

    def test_outside_platform_markers_are_skipped_not_clamped(self):
        d=fixture();d['start_station']['center']=10;d['stations'][-1]['center']=9990;r=generate_objects(d,'shinkansen')
        self.assertTrue(any('路線邊界' in w for w in r['warnings']))
        self.assertTrue(all(0<=o['s']<=10000 for o in r['route']['objects']));self.assertEqual(object_issues(r['route']),[])

    def test_invalid_options_and_unknown_train_are_rejected(self):
        for options in [{'direction':'up'},{'side':'up'},{'mode':'replace-all'},{'block_spacing_m':float('nan')},{'block_spacing_m':True},{'block_spacing_m':99},{'signals':'yes'},dict(signals=False,speed_signs=False,station_signs=False,kilometers=False),[]]:
            with self.assertRaises((ValueError,TypeError)):generate_objects(fixture(),options=options)
        with self.assertRaises(ValueError):generate_objects(fixture(),'unknown')

    def test_all_train_models_and_existing_routes(self):
        for key in TRAINS:self.assertEqual(object_issues(generate_objects(fixture(),key)['route']),[],key)
        root=Path(__file__).resolve().parents[1]
        for name in ['routes/example/demo.json','tests/fixtures/legacy_routes/osm/高雄捷運紅線.json','tests/fixtures/legacy_routes/osm/台灣高鐵_台中至南港.json']:
            self.assertEqual(object_issues(generate_objects(json.loads((root/name).read_text()),'metro')['route']),[],name)

    def test_http_generation_does_not_replace_live_game(self):
        app.GAME=create_game(fixture());session=app.GAME.journal.session_id;before=copy.deepcopy(app.GAME.route.data)
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}/api/generate-objects'
        try:
            req=urllib.request.Request(url,json.dumps({'route':fixture(),'train':'metro'}).encode(),{'Content-Type':'application/json'})
            with urllib.request.urlopen(req) as response:result=json.load(response)
            self.assertGreater(result['stats']['generated'],0);self.assertEqual(app.GAME.journal.session_id,session);self.assertEqual(app.GAME.route.data,before)
            req=urllib.request.Request(url,json.dumps({'route':fixture(),'train':'unknown'}).encode(),{'Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(req)
            self.assertEqual(err.exception.code,400)
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
