"""Template JSON round-tripping and added runtime states only."""
import copy
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import create_game, Route
from events import validate_announcements
from test_v024 import route
import app

KINDS=('departed','approaching','approaching_pass','arrived','passed','missed','closed','completed','failed','emergency')
def custom_route():
    data=route()
    data['announcements']={'enabled':True,'language':'zh-TW','messages':{key:{'text':key+' 自訂 {station} {next_station} {door_side}'} for key in KINDS}}
    data['stations'][0]['announcements']={'messages':{key:{'text':'本站 '+key,'audio':'audio/'+key+'.wav'} for key in KINDS}}
    return data

class TemplateTests(unittest.TestCase):
    def test_all_state_text_and_recordings_survive_json_reload(self):
        data=custom_route();saved=json.loads(json.dumps(data,ensure_ascii=False));game=create_game(saved)
        self.assertEqual(game.route.announcements,data['announcements'])
        self.assertEqual(game.target()['announcements'],data['stations'][0]['announcements'])
        self.assertEqual(game.route.data,data)
        reverse=create_game(saved,direction='backward')
        self.assertEqual(reverse.target()['announcements'],data['stations'][0]['announcements'])
    def test_new_states_keep_validation_and_old_route_compatibility(self):
        self.assertEqual(create_game(route()).route.announcements,{})
        old=route();old['announcements']={'messages':{'approaching':{'text':'舊版台詞'}}}
        self.assertEqual(create_game(old).route.announcements['messages']['approaching']['text'],'舊版台詞')
        for key in ('approaching_pass','emergency'):
            self.assertEqual(validate_announcements({'messages':{key:{'text':'自訂'}}})['messages'][key]['text'],'自訂')
            for item in ({'text':'x'*501},{'audio':'../private.wav'}):
                with self.assertRaises(ValueError):validate_announcements({'messages':{key:item}})
    def test_emergency_and_failed_events_include_station_override(self):
        for direction in ('forward','backward'):
            game=create_game(custom_route(),direction=direction);game.command('emergency')
            self.assertEqual(game.journal.events[0]['station_announcements']['messages']['emergency']['text'],'本站 emergency')
            game.fail('test','測試');self.assertEqual(game.journal.events[-1]['station_announcements']['messages']['failed']['text'],'本站 failed')
    def test_http_load_preserves_saved_route_and_runtime_configuration(self):
        original=app.GAME;app.GAME=create_game(route(),mode='classic')
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        data=custom_route()
        try:
            req=urllib.request.Request(base+'/api/load',json.dumps({'route':data,'mode':'classic'}).encode(),{'Content-Type':'application/json','Origin':base})
            with urllib.request.urlopen(req,timeout=3) as response:result=json.load(response)
            self.assertEqual(result['route']['announcements'],data['announcements'])
            self.assertEqual(result['state']['announcements'],data['announcements'])
            self.assertEqual(result['state']['target']['announcements'],data['stations'][0]['announcements'])
            req=urllib.request.Request(base+'/api/load',json.dumps({'route':result['route'],'mode':'classic','direction':'backward'}).encode(),{'Content-Type':'application/json','Origin':base})
            with urllib.request.urlopen(req,timeout=3) as response:reloaded=json.load(response)
            self.assertEqual(reloaded['state']['target']['announcements']['messages']['approaching_pass']['text'],'本站 approaching_pass')
        finally:server.shutdown();server.server_close();thread.join();app.GAME=original

if __name__=='__main__':unittest.main()
