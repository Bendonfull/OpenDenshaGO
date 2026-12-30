import copy, json, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
import app
from engine import create_game

class UsageHTTP0323b(unittest.TestCase):
    def test_saved_roles_runtime_switches_and_failed_load_are_atomic(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'routes/example/車站與月台/月台與過站軌道用途.json').read_text())
        app.GAME=create_game(data);server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        def request(path,body=None):
            req=urllib.request.Request(base+'/api/'+path,json.dumps(body).encode() if body is not None else None,{'Origin':base,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)
        try:
            loaded=request('load',dict(route=data))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            self.assertEqual(loaded['route']['stations'][0]['station_scene']['tracks'][1]['usage'],'pass')
            self.assertEqual(loaded['state']['target']['station_scene']['resolved_tracks']['forward'],'T2')
            g=app.GAME;g.s=500;g.t=1;g.v=0;g.incidents.update();state=request('state')
            self.assertTrue(state['target']['stop_enabled'])
            self.assertEqual(state['target']['station_scene']['resolved_tracks']['forward'],'T0')
            update=next(u for u in state['service_station_updates'] if u['center']==2000)
            self.assertEqual(update['station_scene']['resolved_tracks']['forward'],'T0')
            request('load',dict(route=data));g=app.GAME;g.index=1;g.s=2700;g.t=1;g.v=0;g.incidents.update();state=request('state')
            self.assertFalse(state['target']['stop_enabled'])
            self.assertEqual(state['target']['station_scene']['resolved_tracks']['forward'],'T2')
            bad=copy.deepcopy(data);bad['stations'][0]['station_scene']['stopping_tracks']['forward']=['T0']
            with self.assertRaises(urllib.error.HTTPError) as error:request('load',dict(route=bad))
            self.assertEqual(error.exception.code,400);self.assertIs(app.GAME,g)
        finally:server.shutdown();server.server_close();thread.join(timeout=3)
