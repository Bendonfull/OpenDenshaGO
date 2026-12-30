import copy,unittest
from unittest.mock import patch
from engine import create_game,continue_service
from test_v016 import fixture
class PlatformSides(unittest.TestCase):
 def test_legacy_defaults_include_origin(self):
  g=create_game(fixture());self.assertTrue(all(s['platform_side']=='right' for s in g.state()['service_stations']))
 def test_directional_settings_and_canonical_preservation(self):
  d=fixture()
  for st in [d['start_station']]+d['stations']:st.update(platform_side_forward='left',platform_side_backward='both')
  original=copy.deepcopy(d)
  for direction,side in [('forward','left'),('backward','both')]:
   g=create_game(d,direction=direction);self.assertTrue(all(s['platform_side']==side for s in g.state()['service_stations']))
  self.assertEqual(d,original)
 def test_random_once_and_resampled_new_simulation(self):
  d=fixture();d['stations'][0]['platform_side_forward']='random'
  with patch('engine.random.choice',side_effect=['left','right']) as choose:
   a=create_game(d);self.assertEqual(a.target()['platform_side'],'left')
   for _ in range(3):self.assertEqual(a.state()['target']['platform_side'],'left')
   self.assertEqual(choose.call_count,1);b=create_game(d);self.assertEqual(b.target()['platform_side'],'right');self.assertEqual(choose.call_count,2)
  self.assertEqual(d['stations'][0]['platform_side_forward'],'random')
 def test_doors_keep_current_station_side_after_target_advances(self):
  d=fixture();d['stations'][0]['platform_side_forward']='both';d['stations'][1]['platform_side_forward']='left';g=create_game(d);g.s=g.target()['stop'];g.paused=False;g.t=100;g.station_action()
  self.assertEqual(g.state()['door_side'],'both');self.assertEqual(g.target()['platform_side'],'left');self.assertEqual(g.results[-1]['door_side'],'both')
  g.t=g.release;g.station_action();self.assertIsNone(g.state()['door_side'])
 def test_turnback_and_middle_start(self):
  d=fixture();d['stations'][-1]['platform_side_backward']='left';d['start_station']['platform_side_backward']='both'
  g=create_game(d);g.index=2;g.s=g.target()['stop'];g.t=350;g.paused=False;g.station_action();g=continue_service(g)
  self.assertEqual(g.route.origin['platform_side'],'left');self.assertEqual(g.route.stations[-1]['platform_side'],'both')
  d['stations'][1]['platform_side_forward']='both';g=create_game(d,start_station=1);self.assertEqual(g.route.origin['platform_side'],'both')
 def test_invalid_side_rejected(self):
  d=fixture();d['start_station']['platform_side_backward']='invalid'
  with self.assertRaisesRegex(ValueError,'月台方向'):create_game(d)
