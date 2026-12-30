"""Real HTTP checks for mode gating, state updates and scored CSV exports."""
import csv
import io
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from engine import create_game


class HTTP023Tests(unittest.TestCase):
    def test_mode_gate_and_real_result_export(self):
        game=create_game(json.loads((app.ROOT/'routes/example/demo.json').read_text()))
        original=app.GAME
        app.GAME=game
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def get(path):
            with urllib.request.urlopen(base+path,timeout=3) as r:return r.read()
        def mode(value):
            req=urllib.request.Request(base+'/api/mode',json.dumps({'mode':value}).encode(),{'Content-Type':'application/json','Origin':base})
            with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
        try:
            self.assertIsNotNone(json.loads(get('/api/state'))['assistance'])
            self.assertIsNone(mode('classic')['assistance'])
            self.assertIsNone(json.loads(get('/api/state'))['assistance'])
            self.assertIsNotNone(mode('simple')['assistance'])
            game.s=game.target()['stop'];game.paused=False;game.command('doors')
            self.assertEqual(len(game.results),1)
            raw=get('/api/results')
            rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
            self.assertEqual(rows[0]['door_side'],'right')
            self.assertEqual(rows[0]['station'],game.results[0]['station'])
            self.assertEqual(json.loads(get('/api/state'))['service_index'],1)
            self.assertIn('智慧煞車',get('/').decode())
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2);app.GAME=original


if __name__=='__main__':unittest.main()
