"""HTTP round-trip and atomic invalid-load checks for station stopping rails."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
from test_v032 import example
from test_v0321 import layout
from test_v0321a import random_layout


class StationRailHTTP0321(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.GAME=create_game(example())
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self,path,data=None):
        request=urllib.request.Request(self.base+'/api/'+path,
            json.dumps(data).encode() if data is not None else None,
            {'Origin':self.base,'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)

    def test_saved_route_reloads_with_directional_rail_metadata(self):
        data=example();data['stations'][0]['station_scene']=layout()
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=data,direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            cfg=loaded['route']['stations'][0]['station_scene']
            self.assertEqual(cfg['stopping_tracks']['forward'],['T0','T1'])
            station=next(s for s in loaded['state']['service_stations'] if s['name']=='第一站')
            self.assertEqual(station['platform_side'],'right')
            data=json.loads(json.dumps(loaded['route']))

    def test_invalid_track_references_do_not_replace_current_game(self):
        before=self.request('init')['route'];data=example()
        data['stations'][0]['station_scene']=layout()
        data['stations'][0]['station_scene']['active_tracks']['forward']='missing'
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
        self.assertEqual(self.request('init')['route'],before)

    def test_random_settings_and_runtime_selection_survive_http(self):
        data=example();data['stations'][0]['station_scene']=random_layout()
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=data,direction=direction))
            canonical=loaded['route']['stations'][0]['station_scene']
            self.assertEqual(canonical['active_tracks'][direction],'random')
            self.assertNotIn('resolved_tracks',canonical)
            runtime=next(s for s in loaded['state']['service_stations'] if s['name']=='第一站')
            chosen=runtime['station_scene']['resolved_tracks'][direction]
            self.assertIn(chosen,['T0','T1'])
            for _ in range(3):
                self.request('state')
                # Init carries the full stable service station list; polling uses lightweight state.
                current=next(s for s in self.request('init')['state']['service_stations'] if s['name']=='第一站')
                self.assertEqual(current['station_scene']['resolved_tracks'][direction],chosen)
            data=loaded['route']

    def test_bad_mainline_endpoint_is_atomic(self):
        before=self.request('init')['route'];data=example()
        data['stations'][0]['station_scene']=random_layout()
        data['stations'][0]['station_scene']['mainline_connections']['end_track']='missing'
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
        self.assertEqual(self.request('init')['route'],before)

    def test_manual_side_and_rail_candidates_survive_paused_link(self):
        data=example();cfg=layout();cfg['link_sides']=False
        data['stations'][0].update(station_scene=cfg,platform_side_forward='both')
        loaded=self.request('load',dict(route=data))
        station=next(s for s in loaded['state']['service_stations'] if s['name']=='第一站')
        self.assertEqual(station['platform_side'],'both')
        self.assertEqual(station['station_scene']['stopping_tracks']['forward'],['T0','T1'])

if __name__=='__main__':unittest.main()
