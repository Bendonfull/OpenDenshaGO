"""Storage-track boundary edits survive real loads and reject invalid updates."""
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
from route_objects import remap_objects


class BoundaryHTTP0322d(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((Path(__file__).resolve().parents[1]/'routes/example/軌道與銜接/兩線三線中央儲車軌.json').read_text())
        start=cls.data['segments'][0]['length']
        cls.data['track_boundary_overrides']={
            'B:s30:s31:start:forward':dict(disabled=False,s=start+10,length_m=60,from_track='L3',to_track='L2',double=True),
            'B:s30:s31:end:backward':dict(disabled=True)}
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

    def test_forward_reverse_reload_preserves_edits_and_deletions(self):
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=self.data,direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            self.assertEqual(loaded['route']['track_boundary_overrides'],self.data['track_boundary_overrides'])
            self.assertEqual(self.request('init')['route']['track_boundary_overrides'],self.data['track_boundary_overrides'])

    def test_invalid_edit_rejection_is_atomic(self):
        for updates in (dict(s=0),dict(length_m=5000),dict(to_track='L4'),dict(length_m=float('nan')),dict(double='yes')):
            with self.subTest(updates=updates):
                data=copy.deepcopy(self.data);data['track_boundary_overrides']['B:s30:s31:start:forward'].update(updates)
                before=self.request('init')['route']
                with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
                self.assertEqual(self.request('init')['route'],before)

    def test_malformed_overrides_rejected(self):
        for value in ([],{'bad':dict(disabled=True)},{'B:s30:s31:start:forward':dict(disabled=False)}):
            data=copy.deepcopy(self.data);data['track_boundary_overrides']=value
            with self.subTest(value=value),self.assertRaises(ValueError):create_game(data)

    def test_remap_updates_both_ends_and_keeps_deleted_markers(self):
        data=copy.deepcopy(self.data);old=data['track_boundary_overrides']['B:s30:s31:start:forward']
        start=old['s'];remap_objects(data,lambda s:s*1.1+30)
        changed=data['track_boundary_overrides']['B:s30:s31:start:forward']
        self.assertAlmostEqual(changed['s'],start*1.1+30);self.assertAlmostEqual(changed['length_m'],66)
        self.assertEqual(data['track_boundary_overrides']['B:s30:s31:end:backward'],dict(disabled=True))

    def test_restoring_defaults_removes_only_override_data(self):
        data=copy.deepcopy(self.data);data.pop('track_boundary_overrides')
        loaded=self.request('load',dict(route=data))
        self.assertNotIn('track_boundary_overrides',loaded['route'])
        self.assertEqual(loaded['route']['segments'][1]['track_layout']['count'],3)


if __name__=='__main__':unittest.main()
