"""Persist explicit T-to-L endpoints and reference train without partial invalid loads."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
import test_v0322a as fixtures


class EndpointHTTP0322a(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=fixtures.Endpoints0322a().route()
        app.GAME=create_game(cls.data)
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self,path,data=None):
        req=urllib.request.Request(self.base+'/api/'+path,json.dumps(data).encode() if data is not None else None,{'Origin':self.base,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=15) as response:return json.load(response)

    def test_endpoint_choices_roundtrip_in_both_directions(self):
        data=json.loads(json.dumps(self.data));data['connection_guidance']=dict(train_id='n700s',speed_kmh=80)
        for direction in ['forward','backward']:
            result=self.request('load',dict(route=data,direction=direction))
            self.assertEqual(result['route']['version'],'0.4.2.1')
            self.assertEqual(result['route']['connection_guidance'],data['connection_guidance'])
            runtime=next(s for s in result['state']['service_stations'] if s['name']=='第一站')
            self.assertEqual(runtime['station_scene']['mainline_connections']['track_links']['T0'],dict(start='L1',end='L2'))
            data=result['route']

    def test_missing_line_rejects_load_atomically(self):
        before=self.request('init')['route'];data=json.loads(json.dumps(self.data))
        data['stations'][0]['station_scene']['mainline_connections']['track_links']['T1']['end']='L3'
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
        self.assertEqual(self.request('init')['route'],before)

    def test_missing_reference_vehicle_rejects_load_atomically(self):
        before=self.request('init')['route'];data=json.loads(json.dumps(self.data));data['connection_guidance']=dict(train_id='missing')
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
        self.assertEqual(self.request('init')['route'],before)


if __name__=='__main__':unittest.main()
