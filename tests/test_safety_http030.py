import copy
import json
from pathlib import Path
import sys
import threading
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from engine import create_game
from test_safety030 import route


class SafetyHTTP030(unittest.TestCase):
    def setUp(self):
        app.GAME=create_game(route('off'))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()

    def post(self,path,data):
        req=urllib.request.Request(self.url+'/api/'+path,json.dumps(data).encode(),{'Content-Type':'application/json','Origin':self.url})
        with urllib.request.urlopen(req,timeout=5) as r:return json.load(r)

    def test_preview_isolated_and_supports_all_profiles_and_direction(self):
        current=app.GAME;before=copy.deepcopy(current.route.data)
        for system in ['ATS-S','ATS-P','ATC','ATP']:
            for direction in ['forward','backward']:
                p=self.post('safety-preview',dict(route=route(system),train='metro',direction=direction,position=1900 if direction=='forward' else 7900,speed=60))
                self.assertEqual(p['safety']['system'],system);self.assertEqual(p['safety']['target']['speed'],0);self.assertTrue(p['safety']['curve'])
        self.assertIs(app.GAME,current);self.assertEqual(current.route.data,before);self.assertEqual(current.t,0)

    def test_load_confirm_state_mode_and_new_resources(self):
        loaded=self.post('load',dict(route=route('ATP'),train='metro'));self.assertEqual(loaded['route']['safety']['system'],'ATP')
        g=app.GAME;g.s=1900;g.v=60/3.6;g.paused=False;g.tick(.01)
        self.assertTrue(g.safety.emergency)
        result=self.post('command',{'command':'release'});self.assertTrue(result['safety_emergency'])
        g.v=0;g.notch=0
        result=self.post('command',{'command':'safety_confirm'});self.assertFalse(result['safety_emergency'])
        result=self.post('mode',{'mode':'classic'});self.assertEqual(result['safety']['curve'],[])
        for path,content in [('/',b'safetyPanel'),('/safety.js',b'updateSafety')]:
            with urllib.request.urlopen(self.url+path) as r:self.assertIn(content,r.read())

    def test_invalid_preview_does_not_replace_game(self):
        g=app.GAME;d=route();d['safety']['system']='ATO'
        for data in [dict(route=d),dict(route=route(),position=-5),dict(route=route(),speed=float('inf'))]:
            with self.assertRaises(urllib.error.HTTPError) as exc:self.post('safety-preview',data)
            self.assertEqual(exc.exception.code,400);self.assertIs(app.GAME,g)

if __name__=='__main__':unittest.main()
