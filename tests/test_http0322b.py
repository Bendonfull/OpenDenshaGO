"""Automatic crossover overrides survive real API loads; bad loads are atomic."""
import copy
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
import test_v0322b as fixtures


class AutomaticCrossoverHTTP0322b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=fixtures.route();app.GAME=create_game(cls.data)
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self,path,data=None):
        req=urllib.request.Request(self.base+'/api/'+path,json.dumps(data).encode() if data is not None else None,{'Origin':self.base,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=15) as response:return json.load(response)

    def test_modified_and_deleted_rows_survive_reverse_reload(self):
        data=copy.deepcopy(self.data)
        for direction in ('forward','backward'):
            result=self.request('load',dict(route=data,direction=direction))
            self.assertEqual(result['route']['version'],'0.4.2.1')
            expected=data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']
            self.assertEqual(result['route']['stations'][0]['station_scene']['mainline_connections']['crossover_overrides'],expected)
            runtime=next(s for s in result['state']['service_stations'] if s['name']=='第一站')
            self.assertEqual(runtime['station_scene']['mainline_connections']['crossover_overrides'],expected)
            data=self.request('init')['route']

    def test_invalid_override_does_not_replace_game(self):
        before=self.request('init')['route'];data=copy.deepcopy(self.data)
        data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']['start:L1:L2']['to_track']='L8'
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
        self.assertEqual(self.request('init')['route'],before)

    def test_restore_derived_settings_omits_overrides(self):
        data=copy.deepcopy(self.data);del data['stations'][0]['station_scene']['mainline_connections']['crossover_overrides']
        result=self.request('load',dict(route=data))
        self.assertNotIn('crossover_overrides',result['route']['stations'][0]['station_scene']['mainline_connections'])


if __name__=='__main__':unittest.main()
