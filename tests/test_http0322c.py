"""Real API roundtrips for complete multitrack and stacked-platform routes."""
import copy
import json
from pathlib import Path
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game, TRAINS


class MultitrackStackedHTTP0322c(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path(__file__).resolve().parents[1]/'routes/example/軌道與銜接/多線與疊側分層銜接.json'
        cls.data=json.loads(path.read_text(encoding='utf-8'))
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

    def test_three_four_six_track_segments_and_stacked_floors_in_both_services(self):
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=self.data,direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            self.assertGreater(len(loaded['profile']),800)
            for s,count in ((1500,3),(4500,4),(7500,6)):
                app.GAME.s=s if direction=='forward' else 9000-s
                self.assertEqual(self.request('state')['mainline']['count'],count)
            st=next(st for st in loaded['state']['service_stations'] if st['name']=='四線疊側站')
            self.assertEqual(st['station_scene']['main_track']['level_m'],0)
            self.assertEqual(st['station_scene']['tracks'][0]['level_m'],6)
            self.assertEqual(st['station_scene']['active_tracks'][direction],'T0' if direction=='forward' else 'T1')
            self.assertEqual(self.request('init')['route']['stations'][1]['station_scene'],self.data['stations'][1]['station_scene'])

    def test_all_train_types_accept_the_new_demo_in_both_directions(self):
        for train in TRAINS:
            for direction in ('forward','backward'):
                with self.subTest(train=train,direction=direction):
                    game=create_game(self.data,train,direction=direction)
                    self.assertEqual(game.route.data['track_layout']['count'],3)

    def test_old_shared_floor_endpoint_is_preserved(self):
        data=copy.deepcopy(self.data)
        links=data['stations'][1]['station_scene']['mainline_connections']['track_links']
        links['T1']=dict(start='L1',end='L1')
        for count in (3,4,6,8,64):
            data['track_layout']['count']=count
            for seg in data['segments']:seg.pop('track_layout',None)
            # Keep other stations valid when reducing the global rail count.
            data['stations']=data['stations'][:2]
            result=self.request('load',dict(route=data))
            self.assertEqual(result['state']['mainline']['count'],count)
            self.assertEqual(result['route']['stations'][1]['station_scene']['mainline_connections']['track_links'],links)


if __name__=='__main__':unittest.main()
