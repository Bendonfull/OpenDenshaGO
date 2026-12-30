"""Real loopback HTTP against the production handler, no browser dependencies."""
import json
import threading
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer
import app
from engine import create_game
from test_v026 import route

class HTTP026(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def setUp(self):app.GAME=create_game(route())
    def get(self,path):return json.load(urllib.request.urlopen(self.base+path))
    def post(self,path,data):
        req=urllib.request.Request(self.base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':self.base})
        return json.load(urllib.request.urlopen(req))
    def test_assets_and_random_session_survives_repeated_init(self):
        for path in ['/subtitle.js','/event_editor.js','/']:
            with urllib.request.urlopen(self.base+path) as r:self.assertEqual(r.status,200)
        d=route();d['operational_events']=dict(random_enabled=True,probability_percent=100)
        j=self.post('/api/load',dict(route=d));self.assertTrue(j['state']['operational_events']['random_selected']);session=j['state']['session_id']
        for _ in range(5):self.assertEqual(self.get('/api/init')['state']['session_id'],session)
        self.assertEqual(sum(e['random'] for e in app.GAME.incidents.records),1)
    def test_invalid_probability_rejected_atomically(self):
        previous=app.GAME;d=route();d['operational_events']=dict(random_enabled=True,probability_percent=0)
        with self.assertRaises(urllib.error.HTTPError) as ctx:self.post('/api/load',dict(route=d))
        self.assertEqual(ctx.exception.code,400);self.assertIs(app.GAME,previous)
    def test_real_natural_wait_and_incident_journal(self):
        d=route();d['event_definitions']=[dict(id='long_dwell',kind='extended_dwell',station_id=d['stations'][0]['id'],extra_dwell_seconds=2,trigger=dict(type='time',seconds=0))]
        self.post('/api/load',dict(route=d));g=app.GAME;g.paused=False;g.incidents.update();g.s=g.target()['stop'];g.t=200;g.station_action()
        g.tick(7);s=self.get('/api/state');self.assertEqual(s['wait'],5);self.assertFalse(s['skipped_dwell']);g.tick(5);self.assertEqual(self.get('/api/state')['wait'],0)
        events=self.get('/api/events?session_id='+s['session_id']+'&after=0')['events'];self.assertTrue(any(e['type']=='incident.started' for e in events))
    def test_event_updates_and_results_csv(self):
        d=route();d['event_definitions']=[dict(id='skip',kind='skip_stop',station_id=d['stations'][0]['id'],trigger=dict(type='time',seconds=0))]
        self.post('/api/load',dict(route=d));g=app.GAME;g.paused=False;g.incidents.update();g.s=g.target()['stop'];g.v=2;g.tick(.01)
        s=self.get('/api/state');self.assertFalse(s['service_station_updates'][0]['stop_enabled'])
        with urllib.request.urlopen(self.base+'/api/results') as r:self.assertIn('中途',r.read().decode('utf-8-sig'))

if __name__=='__main__':unittest.main()
