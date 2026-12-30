"""Dynamic signal lifecycle and per-session overrides, without train-control changes."""
import copy,json,sys,threading,unittest,urllib.error,urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_v024 import route
from engine import create_game,continue_service
from route_objects import migrate,object_issues
from dynamic_signals import set_signal
from wayside_generator import generate_objects
import app

def fixture(direction='forward'):
    d=migrate(route());A=d['stations'][0]['id'];B=d['stations'][1]['id'];origin=d['start_station']['id']
    for name,typ,pos,linked in [('origin','departure',410,origin),('distant','distant',1000,A),('entry','entry',1320,A),('exit','departure',1640,A),('block','block',2300,None),('end_entry','entry',3320,B),('end_exit','departure',3640,B)]:
        obj=dict(id=name,kind='signal',type=typ,name=name,s=pos,direction=direction,side='left',height=3,aspect='green',control='automatic')
        if linked:obj['linked_station_id']=linked
        d['objects'].append(obj)
    return migrate(d)

def game(d=None,direction='forward'):return create_game(d or fixture(),mode='classic',direction=direction)
def signal(g,key):return next(o for o in g.state()['wayside'] if o['id']==key)
def arrive(g):
    g.paused=False;g.v=0;g.s=g.target()['stop'];g.t=g.target()['arrival'];g.command('doors')

class DynamicSignalTests(unittest.TestCase):
    def test_legacy_fixed_controls_and_new_auto_roundtrip(self):
        d=fixture();d['objects'][0].pop('control');out=migrate(d)
        self.assertEqual(out['objects'][0]['control'],'fixed');self.assertEqual(out,migrate(json.loads(json.dumps(out))))
        d['objects'][0]['linked_station_id']=True
        with self.assertRaises(ValueError):migrate(d)

    def test_generated_signals_default_to_automatic_and_link_stations(self):
        out=generate_objects(route())['route'];signals=[o for o in out['objects'] if o['kind']=='signal']
        self.assertTrue(signals);self.assertTrue(all(o['control']=='automatic' for o in signals))
        self.assertTrue(all(o.get('linked_station_id') for o in signals if o['type'] in ('entry','departure','distant')))
        self.assertEqual(object_issues(out),[])

    def test_departure_red_during_stop_and_doors_until_close(self):
        g=game();self.assertEqual(signal(g,'exit')['aspect'],'red');arrive(g)
        self.assertTrue(g.doors);self.assertEqual(signal(g,'exit')['aspect'],'red')
        g.t=g.release-1;g.command('doors');self.assertTrue(g.doors)
        g.t=g.release;self.assertEqual(signal(g,'exit')['aspect'],'red')
        g.command('doors');self.assertFalse(g.doors);self.assertNotEqual(signal(g,'exit')['aspect'],'red')

    def test_terminal_departure_stays_red_after_completion(self):
        g=game();arrive(g);g.t=g.release;g.command('doors');arrive(g)
        self.assertTrue(g.done);self.assertEqual(signal(g,'end_exit')['aspect'],'red')

    def test_pass_station_does_not_hold_departure_for_dwell(self):
        d=fixture();d['stations'][0]['stop_enabled']=False;g=game(d)
        self.assertNotEqual(signal(g,'exit')['aspect'],'red');self.assertNotIn('尚未完成',signal(g,'exit')['aspect_reason'])

    def test_position_pairing_without_links_or_generated_metadata(self):
        d=fixture()
        for o in d['objects']:o.pop('linked_station_id',None)
        g=game(d);self.assertEqual(signal(g,'exit')['station_name'],'A');arrive(g)
        self.assertEqual(signal(g,'exit')['aspect'],'red')

    def test_reverse_service_resolves_canonical_station_ids(self):
        d=fixture();A=d['stations'][0]['id'];d['objects']=[dict(id='reverse_exit',kind='signal',type='departure',name='逆向A出發',s=1380,direction='backward',side='right',height=3,aspect='green',control='automatic',linked_station_id=A)]
        g=game(d,'backward');self.assertEqual(signal(g,'reverse_exit')['station_name'],'A')
        self.assertEqual(signal(g,'reverse_exit')['s'],2620);arrive(g)
        self.assertEqual(signal(g,'reverse_exit')['aspect'],'red');g.t=g.release;g.command('doors')
        self.assertNotEqual(signal(g,'reverse_exit')['aspect'],'red')

    def test_main_signal_occupancy_uses_train_rear_and_next_boundary(self):
        g=game();g.s=2330;self.assertEqual(signal(g,'block')['aspect'],'red')
        g.s=3360;g.state();obj=next(o for o in g._signal_controller.main if o['id']=='block');horizon,target=g._signal_controller._context(g)
        self.assertEqual(g._signal_controller._base(obj,g,horizon,target)[0],'red')
        g.s=3500;self.assertNotEqual(g._signal_controller._base(obj,g,horizon,target)[0],'red')

    def test_preceding_signals_warn_of_live_restrictive_signal(self):
        g=game();self.assertEqual(signal(g,'exit')['aspect'],'red');self.assertEqual(signal(g,'entry')['aspect'],'double_yellow')
        self.assertEqual(signal(g,'origin')['aspect'],'green');self.assertEqual(signal(g,'distant')['aspect'],'green')

    def test_entry_approach_uses_train_station_plan_and_remains_stable_when_slowing(self):
        d=fixture();d['objects']=[next(o for o in d['objects'] if o['id']=='entry')];d['objects'][0]['s']=1490;d['objects'][0].pop('anchor');d=migrate(d)
        g=game(d);g.s=500;g.v=0;self.assertEqual(signal(g,'entry')['aspect'],'yellow')
        g.v=25;self.assertEqual(signal(g,'entry')['aspect'],'yellow')
        g.s=1470;self.assertEqual(signal(g,'entry')['aspect'],'yellow')

    def test_emergency_red_and_release_restore_dynamic_aspects(self):
        g=game();before=signal(g,'entry')['aspect'];g.command('emergency');self.assertEqual(signal(g,'entry')['aspect'],'red')
        g.command('release');self.assertEqual(signal(g,'entry')['aspect'],before)

    def test_failure_makes_automatic_indications_red(self):
        g=game();g.fail('test','中止');self.assertTrue(all(o['aspect']=='red' for o in g.state()['wayside'] if o['kind']=='signal'))

    def test_shunting_white_only_during_low_speed_reverse(self):
        d=fixture();d['objects'][0]['type']='shunting';g=game(d);self.assertEqual(signal(g,'origin')['aspect'],'red')
        g.command('reverse');self.assertEqual(signal(g,'origin')['aspect'],'white');g.v=2;self.assertEqual(signal(g,'origin')['aspect'],'red')

    def test_auto_override_expires_in_simulation_time_and_pause_freezes_it(self):
        g=game();original=signal(g,'exit')['aspect'];set_signal(g,'exit','green',10)
        self.assertEqual(signal(g,'exit')['aspect'],'green');self.assertEqual(signal(g,'exit')['aspect_source'],'override')
        g.tick(20);self.assertEqual(signal(g,'exit')['override_remaining'],10);g.paused=False;g.tick(10)
        self.assertEqual(signal(g,'exit')['aspect'],original);self.assertNotIn('exit',g.signal_overrides)

    def test_override_propagates_to_distant_signal_and_reset_recomputes(self):
        g=game();set_signal(g,'entry','red',30);self.assertEqual(signal(g,'distant')['aspect'],'yellow');set_signal(g,'entry',reset=True)
        self.assertEqual(signal(g,'entry')['aspect'],'double_yellow');self.assertEqual(signal(g,'distant')['aspect'],'green')

    def test_manual_override_is_persistent_for_service_and_fixed_rejected(self):
        d=fixture();d['objects'][2]['control']='manual';d['objects'][0]['control']='fixed';g=game(d)
        set_signal(g,'entry','white',2);g.t=100;self.assertEqual(signal(g,'entry')['aspect'],'white')
        set_signal(g,'entry',reset=True);self.assertEqual(signal(g,'entry')['aspect'],'green')
        with self.assertRaises(ValueError):set_signal(g,'origin','green')

    def test_invalid_override_rejected_without_partial_runtime_mutation(self):
        g=game();set_signal(g,'exit','yellow',10);before=copy.deepcopy(g.signal_overrides)
        for seconds in [0,601,True,float('nan')]:
            with self.assertRaises(ValueError):set_signal(g,'exit','green',seconds)
        with self.assertRaises(ValueError):set_signal(g,'exit','blue')
        with self.assertRaises(ValueError):set_signal(g,'exit','green',reset='yes')
        self.assertEqual(g.signal_overrides,before)

    def test_session_signals_do_not_rewrite_json_or_pending_initial_aspects(self):
        g=game();before=copy.deepcopy(g.route.data);set_signal(g,'entry','red',30);g.state();arrive(g);g.state()
        self.assertEqual(g.route.data,before);self.assertTrue(all(o['aspect']=='green' for o in g.route.data['objects']))
        self.assertEqual(game(before).state()['signal_overrides'],{})

    def test_turnback_clears_temporary_states_and_rebinds_direction(self):
        d=fixture()
        for o in d['objects']:o['direction']='both'
        g=game(d);set_signal(g,'entry','red',100);arrive(g);g.t=g.release;g.command('doors');arrive(g)
        turn=continue_service(g);self.assertEqual(turn.route.direction,'backward');self.assertEqual(turn.state()['signal_overrides'],{})

    def test_deleted_station_binding_warns_and_falls_back_to_position(self):
        d=fixture();d['objects'][2]['linked_station_id']='removed'
        self.assertTrue(any('關聯車站' in i['message'] for i in object_issues(d)));self.assertEqual(signal(game(d),'entry')['station_name'],'A')

    def test_no_physics_score_or_event_effect_and_repeated_states_are_stable(self):
        a=game();b=game({**fixture(),'objects':[]});a.paused=b.paused=False;a.notch=b.notch=1
        for i in range(20):a.tick(.1);a.state();b.tick(.1);b.state()
        for key in ['s','v','t','overspeed','emergencies','results']:self.assertEqual(getattr(a,key),getattr(b,key))
        self.assertEqual(a.state(),a.state());self.assertEqual(a.journal.seq,b.journal.seq)

    def test_http_temporary_override_reset_and_stale_session_guard(self):
        app.GAME=game();server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}/api/signal'
        def post(data):
            request=urllib.request.Request(url,json.dumps(data).encode(),{'Content-Type':'application/json'})
            with urllib.request.urlopen(request) as response:return json.load(response)
        try:
            data=dict(id='exit',aspect='green',seconds=5,session_id=app.GAME.journal.session_id);result=post(data)
            self.assertEqual(result['signal_overrides']['exit'],'green');self.assertEqual(result['signal_override_until']['exit'],5)
            self.assertNotIn('exit',post({**data,'reset':True})['signal_overrides'])
            with self.assertRaises(urllib.error.HTTPError):post({**data,'seconds':0})
            with self.assertRaises(urllib.error.HTTPError):post({**data,'session_id':'stale'})
            self.assertEqual(app.GAME.state()['signal_overrides'],{})
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
