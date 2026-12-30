import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import unittest
from urllib.request import Request, urlopen

import app
from engine import TRAINS, continue_service, create_game

ROOT = Path(__file__).resolve().parents[1]
RED_LINE = ROOT / 'routes' / '高雄捷運_紅線_小港至岡山.json'


class KaohsiungMetroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.route = json.loads(RED_LINE.read_text(encoding='utf-8'))

    def test_three_car_train_and_route_preference(self):
        self.assertEqual(self.route['recommended_train'], 'krtc')
        train = TRAINS['krtc']
        self.assertEqual(train['cars'], 3)
        self.assertEqual(train['length'], 65.45)
        self.assertEqual(train['doors_per_side'], 12)
        self.assertEqual(train['vmax'], 80)
        self.assertEqual(train['sound_profile'], 'krtc')
        self.assertEqual(TRAINS['metro']['length'], 141)

    def test_all_red_line_stops_accept_both_directions_and_modes(self):
        for mode in ('simple', 'classic'):
            for direction in ('forward', 'backward'):
                with self.subTest(mode=mode, direction=direction):
                    # Check the scheduled all-stop service. A random skip-stop
                    # incident intentionally prevents opening the doors.
                    base = dict(self.route, operational_events=dict(self.route['operational_events'], random_enabled=False))
                    game = create_game(base, 'krtc', mode, direction)
                    self.assertEqual(game.platform_warnings(), [])
                    self.assertEqual(len(game.route.stations), 24)
                    game.paused = False
                    while (station := game.target()) is not None:
                        game.s = station['stop'] + 5
                        game.t = max(game.t, station['arrival'])
                        game.command('doors')
                        self.assertTrue(game.doors, game.message)
                        self.assertEqual(game.door_side, station['platform_side'])
                        if game.done:
                            break
                        game.t = game.release
                        game.command('doors')
                        self.assertFalse(game.doors)
                    self.assertTrue(game.done)
                    self.assertEqual(len(game.results), 24)
                    self.assertEqual(continue_service(game).train_id, 'krtc')

    def test_old_141m_train_still_fails_short_berth(self):
        # The current pack uses 141 m platforms. Recreate the original 85 m berth.
        short = dict(self.route, stations=[dict(st, platform=85) for st in self.route['stations']])
        game = create_game(short, 'metro')
        self.assertTrue(game.platform_warnings())
        game.paused = False
        game.s = game.target()['stop']
        game.command('doors')
        self.assertFalse(game.doors)
        self.assertIn('未完整進入月台', game.message)

    def test_http_load_uses_route_train_and_accepts_explicit_override(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), app.Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f'http://127.0.0.1:{server.server_port}/api/load'
                for params, profile in [({}, 'krtc'), ({'train': 'metro'}, 'c381')]:
                    request = Request(endpoint, json.dumps(dict(route=self.route, **params)).encode(),
                                      {'Content-Type': 'application/json'})
                    with urlopen(request, timeout=15) as response:
                        payload = json.load(response)
                    self.assertEqual(payload['state']['train']['sound_profile'], profile)
                    self.assertEqual(payload['route']['version'], '0.4.2.1')
            finally:
                server.shutdown()
                thread.join()
