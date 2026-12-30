import copy,unittest
from engine import TRAINS,create_game,continue_service
from test_v016 import fixture
class V0161(unittest.TestCase):
 def test_train_catalog_and_lengths(self):
  self.assertEqual(len(TRAINS),25)
  self.assertEqual([t['length'] for t in TRAINS.values()],sorted(t['length'] for t in TRAINS.values()))
  self.assertEqual(TRAINS['tra']['cars'],12)
  for key,t in TRAINS.items():
   g=create_game(fixture(),key);self.assertAlmostEqual(g.s,300+t['length']/2);self.assertGreater(g.limit(),0)
 def test_trailing_pass_ignored_and_data_preserved(self):
  d=fixture();d['stations'][-1].update(stop_enabled=False,arrival=None);saved=copy.deepcopy(d)
  g=create_game(d);self.assertEqual([s['name'] for s in g.route.stations],['A','B']);self.assertEqual(d,saved)
  g.index=1;g.s=g.target()['stop'];g.t=200;g.paused=False;g.station_action();self.assertTrue(g.done)
  back=continue_service(g);self.assertEqual(back.route.origin['name'],'B');self.assertEqual(back.route.stations[-1]['name'],'S')
 def test_reverse_origin_passing_and_intermediate_pass(self):
  d=fixture();d['start_station']['stop_enabled']=False;d['stations'][0]['stop_enabled']=False
  g=create_game(d,direction='backward');self.assertEqual([s['name'] for s in g.route.stations],['B'])
  d['stations'][0]['stop_enabled']=True;d['stations'][1]['stop_enabled']=False
  g=create_game(d,direction='backward');self.assertEqual([s['name'] for s in g.route.stations],['B','A']);self.assertFalse(g.route.stations[0]['stop_enabled'])
 def test_no_remaining_stop_rejected(self):
  d=fixture()
  for st in d['stations']:st['stop_enabled']=False
  with self.assertRaisesRegex(ValueError,'沒有停靠站'):create_game(d)
  d['stations'][0]['stop_enabled']=True
  with self.assertRaisesRegex(ValueError,'沒有停靠站'):create_game(d,start_station=1)
 def test_early_loop_terminal_disables_lap(self):
  d=fixture();d['loop']=True;d['stations'][-1]['stop_enabled']=False
  g=create_game(d);self.assertFalse(g.state()['can_lap'])
 def test_middle_start_timetable_ends_at_last_stop(self):
  d=fixture();d['stations'][-1]['stop_enabled']=False
  g=create_game(d,start_station=0);self.assertEqual(g.route.origin['name'],'A');self.assertEqual([s['name'] for s in g.route.stations],['B']);self.assertGreater(g.target()['arrival'],0)
