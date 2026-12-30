"""0.3.2 platform scene metadata and original driving physics compatibility."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import create_game, Route
from route_objects import migrate
from station_scenery import validate_station_scene


def example():
    return migrate(dict(name='0.3.2 車站樣式測試', segments=[dict(length=6000,radius=0,mode='ground')],
                        terrain=[[0,0],[6000,0]],start_station=dict(name='起站',center=350),
                        stations=[dict(name='第一站',center=2200,arrival=220,dwell=20,platform=220),
                                  dict(name='第二站',center=5000,arrival=550,dwell=20,platform=240)]))


class StationScene032(unittest.TestCase):
    def test_legacy_route_unchanged(self):
        old=example();g=create_game(old)
        self.assertIsNone(g.route.stations[0]['station_scene'])
        self.assertEqual(g.state()['service_stations'][1]['platform'],220)
        self.assertEqual(g.state()['service_stations'][1]['station_scene'],None)

    def test_layout_survives_reverse_route_and_game_state(self):
        data=example();layout={'type':'stacked_side','style':'canopy',
          'platforms':[{'id':'A','offset_m':5.2,'width_m':5,'length_m':180,'level_m':0},
                       {'id':'B','offset_m':5.2,'width_m':5,'length_m':240,'level_m':6}],
          'tracks':[{'offset_m':0,'level_m':6}]}
        data['stations'][0]['station_scene']=copy.deepcopy(layout)
        g=create_game(data,direction='forward');scene=g.state()['service_stations'][1]['station_scene']
        self.assertEqual(scene['platforms'][1]['level_m'],6)
        self.assertEqual(scene['platforms'][1]['length_m'],240)
        self.assertEqual(g.route.stations[0]['platform_side'],'right')
        r=create_game(data,direction='backward')
        self.assertEqual(next(x for x in r.state()['service_stations'] if x['name']=='第一站')['station_scene'],scene)
        self.assertEqual(g.route.stations[0]['platform'],220)

    def test_invalid_scene_rejected(self):
        d=example();d['stations'][0]['station_scene']={'type':'island','platforms':[{'id':'A','offset_m':0,'level_m':0}]}
        with self.assertRaisesRegex(ValueError,'重疊'):Route(d)
        d['stations'][0]['station_scene']['platforms']=[{'id':'A','offset_m':6,'width_m':float('nan')}]
        with self.assertRaises(ValueError):Route(d)
        d['stations'][0]['station_scene']['platforms']=[{'id':'A','offset_m':6}]*25
        with self.assertRaises(ValueError):Route(d)

    def test_scene_is_visual_only(self):
        plain=example();decorated=copy.deepcopy(plain)
        decorated['stations'][0]['station_scene']=dict(type='island',style='canopy',platforms=[dict(id='A',offset_m=5.4,width_m=5.4)],tracks=[dict(offset_m=10.8)])
        a,b=create_game(plain),create_game(decorated)
        for g in (a,b):g.paused=False;g.notch=5
        for _ in range(200):a.tick(.01);b.tick(.01)
        self.assertAlmostEqual(a.s,b.s)
        self.assertAlmostEqual(a.v,b.v)
        self.assertEqual(a.state()['target']['platform_side'],b.state()['target']['platform_side'])


if __name__=='__main__':unittest.main()
