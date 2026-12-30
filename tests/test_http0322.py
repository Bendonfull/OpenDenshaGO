"""Atomic multitrack loads, bidirectional state and geometry-edit round trips."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import app
from engine import create_game
from test_v0322 import network_route


class NetworkHTTP0322(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.GAME = create_game(network_route())
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self, path, data=None):
        req = urllib.request.Request(self.base+'/api/'+path,
            json.dumps(data).encode() if data is not None else None,
            {'Origin': self.base, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as response:return json.load(response)

    def test_json_roundtrip_and_directional_runtime_mains(self):
        data = network_route()
        for direction, track in [('forward', 'L2'), ('backward', 'L3')]:
            loaded = self.request('load', dict(route=data, direction=direction))
            self.assertEqual(loaded['route']['version'], '0.4.2.1')
            self.assertEqual(loaded['route']['track_layout'], data['track_layout'])
            self.assertEqual(loaded['route']['track_crossovers'], data['track_crossovers'])
            self.assertEqual(loaded['state']['mainline']['active_track'], track)
            data = loaded['route']

    def test_bad_crossover_does_not_replace_current_game(self):
        before = self.request('init')['route'];data = network_route()
        data['track_crossovers'][0]['to_track'] = 'L20'
        with self.assertRaises(urllib.error.HTTPError):self.request('load', dict(route=data))
        self.assertEqual(self.request('init')['route'], before)

    def test_split_api_preserves_counts_and_crossover_ids(self):
        data = network_route();data['segments'][0]['track_layout'] = dict(count=3, forward_track='L2', backward_track='L3')
        split = self.request('split', dict(route=data, position=1500))['route']
        self.assertEqual(split['segments'][0]['track_layout'], split['segments'][1]['track_layout'])
        self.assertEqual(split['track_crossovers'], data['track_crossovers'])
        self.assertEqual(self.request('load', dict(route=split))['route']['track_layout'], data['track_layout'])


if __name__ == '__main__':unittest.main()
