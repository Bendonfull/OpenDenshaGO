"""Disconnected endpoint persistence, mainline service selection and validation."""
import copy
import json
from pathlib import Path
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
from station_scenery import validate_station_scene, resolve_stopping_track


class DisconnectedHTTP0322f(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((Path(__file__).resolve().parents[1]/'routes/example/軌道與銜接/本線與他線不連接.json').read_text())
        app.GAME=create_game(cls.data)
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self,path,data=None):
        req=urllib.request.Request(self.base+'/api/'+path,json.dumps(data).encode() if data is not None else None,{'Origin':self.base,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)

    def test_endpoints_roundtrip_and_reverse_keep_canonical_sides(self):
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=self.data,direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            links=loaded['route']['stations'][0]['station_scene']['mainline_connections']['track_links']
            self.assertEqual(links,self.data['stations'][0]['station_scene']['mainline_connections']['track_links'])
            self.assertEqual(links['T1'],dict(start='none',end='none'))
            self.assertEqual(self.request('init')['route']['stations'][0]['station_scene']['mainline_connections']['track_links'],links)

    def test_none_is_valid_but_not_null_empty_or_lookalike_sentinels(self):
        cfg=self.data['stations'][0]['station_scene']
        self.assertEqual(validate_station_scene(cfg)['mainline_connections']['track_links']['T3'],dict(start='none',end='none'))
        for value in (None,False,0,'','None','null','L0'):
            bad=copy.deepcopy(cfg);bad['mainline_connections']['track_links']['T1']['start']=value
            with self.subTest(value=value),self.assertRaises(ValueError):validate_station_scene(bad)

    def test_single_disconnected_endpoint_is_independent(self):
        data=copy.deepcopy(self.data);link=data['stations'][0]['station_scene']['mainline_connections']['track_links']['T1']
        link['end']='L2'
        for direction in ('forward','backward'):
            result=self.request('load',dict(route=data,direction=direction))
            self.assertEqual(result['route']['stations'][0]['station_scene']['mainline_connections']['track_links']['T1'],dict(start='none',end='L2'))

    def test_random_selection_filters_other_lines_without_changing_saved_candidates(self):
        scene=copy.deepcopy(self.data['stations'][0]['station_scene'])
        scene['stopping_tracks']['forward']=['T1','T2','T3'];scene['active_tracks']['forward']='random'
        for _ in range(20):self.assertEqual(resolve_stopping_track(scene,'forward'),'T2')
        self.assertEqual(scene['active_tracks']['forward'],'random')
        self.assertEqual(scene['stopping_tracks']['forward'],['T1','T2','T3'])

    def test_other_line_as_through_service_stop_is_rejected_atomically(self):
        data=copy.deepcopy(self.data);scene=data['stations'][0]['station_scene']
        scene['stopping_tracks']['forward']=['T1'];scene['active_tracks']['forward']='T1'
        before=self.request('init')['route']
        with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data,direction='forward'))
        self.assertEqual(self.request('init')['route'],before)
        scene['active_tracks']['forward']='random'
        with self.assertRaisesRegex(ValueError,'沒有可連通'):create_game(data)

    def test_origin_and_terminal_only_require_the_ends_used_by_the_service(self):
        data=copy.deepcopy(self.data);origin=copy.deepcopy(data['stations'][0]['station_scene']);terminal=copy.deepcopy(origin)
        origin['mainline_connections']['track_links']['T2']=dict(start='none',end='L2')
        origin['mainline_connections']['track_links']['T0']=dict(start='none',end='L1')
        terminal['mainline_connections']['track_links']['T2']=dict(start='L2',end='none')
        terminal['mainline_connections']['track_links']['T0']=dict(start='L1',end='none')
        data['start_station']['station_scene']=origin;data['stations'][-1]['station_scene']=terminal
        for direction in ('forward','backward'):
            game=create_game(data,direction=direction)
            self.assertEqual(game.route.origin['station_scene']['resolved_tracks'][direction],'T2' if direction=='forward' else 'T0')

    def test_role_sensitive_random_selection_respects_reversed_ends(self):
        scene=copy.deepcopy(self.data['stations'][0]['station_scene'])
        scene['mainline_connections']['track_links']['T2']=dict(start='none',end='L2')
        scene['active_tracks']['forward']='random'
        self.assertEqual(resolve_stopping_track(scene,'forward',entry=False,exit=True),'T2')
        with self.assertRaisesRegex(ValueError,'沒有可連通'):resolve_stopping_track(scene,'forward')
        scene['stopping_tracks']['backward']=['T2'];scene['active_tracks']['backward']='random'
        self.assertEqual(resolve_stopping_track(scene,'backward',entry=True,exit=False),'T2')
        with self.assertRaisesRegex(ValueError,'沒有可連通'):resolve_stopping_track(scene,'backward',entry=False,exit=True)


if __name__=='__main__':unittest.main()
