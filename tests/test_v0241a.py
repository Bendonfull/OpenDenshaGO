"""Actual service destination for announcement templates, without full-route runs."""
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import create_game,continue_service
from test_v024 import route

class TerminalTemplateTests(unittest.TestCase):
    def test_forward_reverse_middle_start_and_early_termination(self):
        data=route()
        data['stations'].append(dict(name='C',center=3800,arrival=360,dwell=10,stop_enabled=True))
        self.assertEqual(create_game(data).state()['terminal_station'],'C')
        self.assertEqual(create_game(data,direction='backward').state()['terminal_station'],'起站')
        self.assertEqual(create_game(data,start_station=0).state()['terminal_station'],'C')
        data['stations'][-1]['stop_enabled']=False
        self.assertEqual(create_game(data).state()['terminal_station'],'B')
        self.assertEqual(create_game(data,start_station=0).state()['terminal_station'],'B')
        data['start_station']['stop_enabled']=False
        self.assertEqual(create_game(data,direction='backward').state()['terminal_station'],'A')
    def test_every_event_includes_the_same_actual_terminal(self):
        game=create_game(route())
        for kind in ('train.departed','station.approaching','station.arrived','station.passed','station.missed','doors.closed','service.completed','service.failed','train.emergency_brake'):
            game.emit(kind,game.route.origin)
        events=game.journal.read(game.journal.session_id,0)['events']
        self.assertEqual(len(events),9)
        self.assertTrue(all(e['terminal_station']=='B' for e in events))
    def test_completion_and_turnback_use_current_service_destination(self):
        game=create_game(route());game.paused=False;game.index=1;game.s=game.target()['stop'];game.station_action()
        self.assertTrue(game.done);self.assertIsNone(game.state()['target']);self.assertEqual(game.state()['terminal_station'],'B')
        self.assertEqual(game.journal.events[-1]['terminal_station'],'B')
        turnback=continue_service(game);turnback.command('horn')
        self.assertEqual(turnback.state()['terminal_station'],'起站');self.assertEqual(turnback.journal.events[-1]['terminal_station'],'起站')
    def test_template_is_saved_as_parameter_instead_of_fixed_station_name(self):
        data=route();text='本列車開往 {terminal_station}，下一站 {next_station}。'
        data['announcements']={'messages':{'departed':{'text':text}}}
        saved=json.loads(json.dumps(data,ensure_ascii=False))
        for direction,terminal in (('forward','B'),('backward','起站')):
            game=create_game(saved,direction=direction)
            self.assertEqual(game.route.announcements['messages']['departed']['text'],text)
            self.assertEqual(game.state()['terminal_station'],terminal)

if __name__=='__main__':unittest.main()
