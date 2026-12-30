"""HTTP lifecycle for obstruction outcomes and private pre-start state."""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
from test_v026 import route

class HTTP0261(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def post(self,path,data):
        req=urllib.request.Request(self.base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':self.base})
        return json.load(urllib.request.urlopen(req))
    def get(self,path):return json.load(urllib.request.urlopen(self.base+path))
    def setUp(self):
        self.data=route();self.data['event_definitions']=[dict(id='o',kind='track_obstruction',reaction_seconds=1.5,trigger=dict(type='time',seconds=0))]
        self.loaded=self.post('/api/load',{'route':self.data})
    def test_startup_hidden_and_no_journal_incident(self):
        s=self.loaded['state'];self.assertEqual(s['operational_events']['events'],[])
        events=self.get('/api/events?session_id='+s['session_id']+'&after=0')['events'];self.assertFalse(any(e['type'].startswith('incident.') for e in events))
    def test_collision_continue_command_preserves_session_score_schedule(self):
        g=app.GAME;g.paused=False;g.t=1;g.s=1000;g.v=20;g.incidents.update();e=g.incidents.records[0]
        g.s=e['obstruction_s'];g.incidents.update();before=self.get('/api/state')
        self.assertTrue(before['can_resume_obstruction']);self.assertEqual(before['incident_score'],-20)
        after=self.post('/api/command',{'command':'resume_obstruction'})
        self.assertFalse(after['can_resume_obstruction']);self.assertIsNone(after['failure']);self.assertTrue(after['paused'])
        for key in ('session_id','s','elapsed','schedule','incident_score'):self.assertEqual(before[key],after[key])
        self.assertEqual(after['operational_events']['active'],[])
    def test_success_updates_timetable_through_api(self):
        g=app.GAME;g.paused=False;g.t=1;g.s=1000;g.v=20;g.incidents.update();g.t=20;g.s+=50;g.v=0;g.incidents.update()
        state=self.get('/api/state');self.assertEqual(state['incident_score'],10);self.assertGreater(state['target']['predicted_arrival'],200)
        self.assertTrue(state['service_station_updates']);self.assertFalse(state['done'])
        self.assertEqual(state['operational_events']['active'],[])
if __name__=='__main__':unittest.main()
