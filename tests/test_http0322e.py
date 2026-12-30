"""Horizontal anchor/shift data, server validation and directional positions."""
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
from track_layout import settings, lateral_offset


class AlignmentHTTP0322e(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((Path(__file__).resolve().parents[1]/'routes/example/軌道與銜接/軌道水平基準與緩和銜接.json').read_text())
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

    def test_centered_defaults_and_any_zero_rail_one_through_64(self):
        for count in (1,2,3,4,8,64):
            for reference in ('center','L1',f'L{count}'):
                for shift in (-12.5,0,7.25):
                    cfg=settings(dict(count=count,reference_track=reference,shift_m=shift))
                    values=[lateral_offset(cfg,f'L{i+1}') for i in range(count)]
                    self.assertAlmostEqual(sum(values)/count if reference=='center' else values[int(reference[1:])-1],shift)
                    for i in range(1,count):self.assertAlmostEqual(values[i]-values[i-1],4.5)

    def test_segment_inherits_global_reference_and_clamps_a_removed_rail(self):
        cfg=settings(dict(count=2),settings(dict(count=4,reference_track='L4',shift_m=3)))
        self.assertEqual(cfg['reference_track'],'L2');self.assertEqual(cfg['shift_m'],3)
        self.assertEqual(lateral_offset(cfg,'L2'),3)

    def test_real_forward_backward_state_positions_and_roundtrip(self):
        expected={'forward':(4.5,0,9,10.5,-1.5),'backward':(4.5,9,0,-1.5,10.5)}
        for direction in ('forward','backward'):
            loaded=self.request('load',dict(route=self.data,direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            self.assertEqual(loaded['route']['track_layout'],self.data['track_layout'])
            for i,value in enumerate(expected[direction]):
                original=600+i*1200;app.GAME.s=original if direction=='forward' else 6000-original
                self.assertAlmostEqual(self.request('state')['mainline']['offset_m'],value)
            reread=self.request('init')['route']
            self.assertEqual([s.get('track_layout') for s in reread['segments']],[s.get('track_layout') for s in self.data['segments']])

    def test_bad_alignment_loads_are_rejected_atomically(self):
        for config in (dict(reference_track='L4'),dict(reference_track='L0'),dict(reference_track=None),dict(shift_m=1001),dict(shift_m=-1001),dict(shift_m=float('nan')),dict(shift_m=True)):
            with self.subTest(config=config):
                data=copy.deepcopy(self.data);data['segments'][1]['track_layout'].update(config)
                before=self.request('init')['route']
                with self.assertRaises(urllib.error.HTTPError):self.request('load',dict(route=data))
                self.assertEqual(self.request('init')['route'],before)

    def test_old_json_retains_centered_behavior_without_rewriting_placement(self):
        data=copy.deepcopy(self.data)
        for cfg in [data['track_layout']]+[s['track_layout'] for s in data['segments'] if s.get('track_layout')]:
            cfg.pop('reference_track',None);cfg.pop('shift_m',None)
        loaded=self.request('load',dict(route=data,direction='forward'))
        self.assertNotIn('reference_track',loaded['route']['track_layout'])
        self.assertNotIn('shift_m',loaded['route']['track_layout'])
        for s in (600,1800,3000,4200,5400):
            app.GAME.s=s;self.assertEqual(self.request('state')['mainline']['offset_m'],4.5)


if __name__=='__main__':unittest.main()
