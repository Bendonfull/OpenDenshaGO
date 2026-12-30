import unittest
from engine import Route,ReverseRoute
class SceneryProfile(unittest.TestCase):
 def test_short_underground_boundary_retained_both_directions(self):
  data=dict(lat=25,lon=121,start_station=dict(name='S',center=2),stations=[dict(name='E',center=98,arrival=100)],terrain=[[0,0],[100,0]],segments=[dict(length=41,mode='absolute',z_start=-5,z_end=-5),dict(length=1,mode='underground',offset=-5),dict(length=58,mode='absolute',z_start=-5,z_end=-5)])
  for r in [Route(data),ReverseRoute(Route(data))]:
   points=r.profile();self.assertTrue(any(p['mode']=='underground' for p in points));self.assertTrue(all(a['s']<b['s'] for a,b in zip(points,points[1:])))
   for seg in r.segments:self.assertIn(seg['s'],[p['s'] for p in points])
 def test_tunnel_threshold_and_elevated_profile(self):
  d=dict(lat=25,lon=121,stations=[],terrain=[[0,0],[100,30]],segments=[dict(length=100,mode='absolute',z_start=10,z_end=10)])
  r=Route(d,editing=True);self.assertFalse(r.point(0)['tunnel']);self.assertTrue(r.point(100)['tunnel']);self.assertEqual(r.point(100)['z'],10)

 def test_showcase_route_both_directions(self):
  import json
  from pathlib import Path
  from engine import create_game
  d=json.loads((Path(__file__).resolve().parents[1]/'routes/example/場景展示.json').read_text())
  for direction in ['forward','backward']:
   g=create_game(d,direction=direction);self.assertFalse(g.route.warnings);self.assertEqual(len(g.route.stations),3)
   self.assertTrue(any(p['mode']=='underground' for p in g.route.profile()))
