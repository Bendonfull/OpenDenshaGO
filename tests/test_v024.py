"""Event boundaries and backward compatibility; no route-scale simulations."""
import copy
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import create_game, continue_service, Route
from events import EventJournal
import app

def route():
    return dict(name='廣播測試',terrain=[[0,0],[4000,0]],segments=[dict(length=4000,radius=0,mode='ground')],
        start_station=dict(name='起站',center=300),stations=[dict(name='A',center=1500,arrival=120,dwell=20,platform_side_forward='left',platform_side_backward='right'),dict(name='B',center=3500,arrival=260,dwell=10)])
def kinds(g): return [e['type'] for e in g.journal.events]
class EventTests(unittest.TestCase):
    def test_bounded_cursor_and_immutable_reads(self):
        j=EventJournal(3)
        for i in range(5):j.emit('test',i,i)
        self.assertEqual(len(j.events),3)
        batch=j.read(j.session_id,3);self.assertEqual([e['seq'] for e in batch['events']],[4,5])
        batch['events'][0]['type']='changed';self.assertEqual(j.events[1]['type'],'test')
        self.assertTrue(j.read(j.session_id,0)['dropped']);self.assertEqual(j.read(j.session_id,0)['events'],[])
        self.assertTrue(j.read('old',0)['reset']);self.assertEqual(j.read('old',0)['events'],[])
        self.assertEqual(j.read(j.session_id,5)['events'],[])
        self.assertTrue(j.read(j.session_id,99)['reset'])
    def test_departure_and_approach_once_per_leg(self):
        g=create_game(route());g.paused=False;g.notch=1;g.tick(.2)
        self.assertEqual(kinds(g),['train.departed']);g.s=g.target()['stop']-200;g.v=5
        for _ in range(5):g.tick(.01)
        self.assertEqual(kinds(g).count('station.approaching'),1);self.assertEqual(kinds(g).count('train.departed'),1)
        e=g.journal.events[-1];self.assertEqual(e['door_side'],'left');self.assertEqual(e['station_id'],0)
    def test_invalid_open_and_pause_do_not_create_station_events(self):
        g=create_game(route());g.command('doors');self.assertEqual(kinds(g),[])
        for _ in range(5):g.tick(.1)
        self.assertEqual(kinds(g),[]);g.paused=False;g.station_action();self.assertEqual(kinds(g),[])
    def test_door_cycle_and_next_departure(self):
        g=create_game(route());g.paused=False;g.s=g.target()['stop'];g.station_action();
        self.assertEqual(kinds(g),['station.arrived','doors.opened'])
        for _ in range(3):g.command('doors')
        self.assertNotIn('doors.closed',kinds(g));g.t=g.release;g.command('doors');g.command('power');g.command('power');g.command('power');g.tick(.2)
        self.assertEqual(kinds(g).count('doors.closed'),1);self.assertEqual(kinds(g).count('train.departed'),1)
        departed=next(e for e in g.journal.events if e['type']=='train.departed');self.assertEqual(departed['station'],'A');self.assertEqual(departed['next_station'],'B')
    def test_notch_actual_changes_and_repeated_eb(self):
        g=create_game(route())
        for _ in range(8):g.command('power')
        self.assertEqual(kinds(g).count('train.notch_changed'),5)
        g.command('emergency');g.command('emergency');self.assertEqual(kinds(g).count('train.emergency_brake'),1)
        g.command('release');g.command('emergency');self.assertEqual(kinds(g).count('train.emergency_brake'),2)
    def test_horn_is_one_event_per_command(self):
        g=create_game(route());g.command('horn');g.state();g.state();self.assertEqual(kinds(g),['train.horn'])
    def test_pass_and_miss_are_separate_once(self):
        d=route();d['stations'][0]['stop_enabled']=False;g=create_game(d);g.paused=False;g.v=5;g.s=g.target()['stop']-.01;g.tick(.01);g.tick(.01)
        self.assertEqual(kinds(g).count('station.passed'),1);self.assertNotIn('station.missed',kinds(g));self.assertFalse(g.doors)
        self.assertEqual(next(e for e in g.journal.events if e['type']=='train.departed')['next_station'],'B')
        g=create_game(route());g.paused=False;g.v=5;g.s=g.target()['stop']+51;g.tick(.01);g.tick(.01)
        self.assertEqual(kinds(g).count('station.missed'),1);self.assertNotIn('station.arrived',kinds(g))
    def test_reverse_and_station_recording_mapping(self):
        d=route();d['stations'][0]['announcements']={'messages':{'arrived':{'text':'{station}到站','audio':'audio/a.wav'}}};original=copy.deepcopy(d)
        g=create_game(d,direction='backward');g.paused=False;g.s=g.target()['stop'];g.station_action();e=g.journal.events[0]
        self.assertEqual(e['station'],'A');self.assertEqual(e['door_side'],'right');self.assertEqual(e['station_id'],0)
        self.assertEqual(e['station_announcements']['messages']['arrived']['audio'],'audio/a.wav');self.assertEqual(d,original)
    def test_complete_turnback_new_session_and_scores(self):
        g=create_game(route());g.paused=False;g.index=1;g.s=g.target()['stop'];g.station_action();g.command('doors');g.tick(.1)
        self.assertEqual(kinds(g).count('service.completed'),1);self.assertTrue(g.done)
        new=continue_service(g);self.assertNotEqual(new.journal.session_id,g.journal.session_id);self.assertEqual(kinds(new),[]);self.assertEqual(new.results,g.results)
        new.paused=False;new.notch=1;new.tick(.2);self.assertEqual(new.journal.events[0]['direction'],'backward')
    def test_failure_once_and_new_restart(self):
        g=create_game(route());g.fail('test','測試中止');g.fail('test','測試中止');self.assertEqual(kinds(g),['service.failed'])
        self.assertEqual(g.journal.events[0]['message'],'測試中止');self.assertNotEqual(g.journal.session_id,create_game(route()).journal.session_id)
    def test_audio_does_not_change_motion_or_scoring(self):
        d=route();d['announcements']={'enabled':False,'approach_distance_m':1234};a=create_game(route(),mode='classic');b=create_game(d,mode='classic')
        for g in (a,b):g.paused=False;g.command('power')
        for _ in range(10):a.tick(.1);b.tick(.1)
        for key in ('s','speed','notch','score','overspeed'):self.assertEqual(a.state()[key],b.state()[key])
    def test_validation_and_legacy_defaults(self):
        d=route();self.assertEqual(create_game(d).route.announcements,{})
        for bad in ({'approach_distance_m':0},{'language':'xx'},{'messages':{'arrived':{'audio':'../private.wav'}}},{'messages':{'arrived':{'audio':'https://example.com/a.wav'}}},{'messages':{'arrived':{'text':'x'*501}}}):
            d=route();d['announcements']=bad
            with self.assertRaises(ValueError):Route(d,editing=True)
    def test_http_incremental_and_reload_no_replay(self):
        original=app.GAME;app.GAME=create_game(route(),mode='classic');g=app.GAME
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def get(path):
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}'+path,timeout=3) as r:return json.load(r)
        try:
            g.command('horn');batch=get('/api/events?session_id='+g.journal.session_id+'&after=0');self.assertEqual(batch['events'][0]['type'],'train.horn')
            self.assertEqual(get('/api/events?session_id='+g.journal.session_id+'&after=1')['events'],[])
            self.assertEqual(get('/api/events')['events'],[]);self.assertEqual(get('/api/state')['event_seq'],1)
        finally:server.shutdown();server.server_close();thread.join();app.GAME=original
if __name__=='__main__':unittest.main()
