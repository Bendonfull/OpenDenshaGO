import copy, unittest
from unittest.mock import patch
from test_v026 import route,event
from engine import create_game
from runtime_planning import calculate
from station_scenery import validate_station_scene

class Schedule0323a(unittest.TestCase):
    def test_limit_requests_replan_even_without_environment(self):
        d=route();d['operational_events']={'random_enabled':False};d['event_definitions']=[event(speed_kmh=15,end_s=2300,precondition='always')]
        g=create_game(d);g.t=1;g.s=700;g.v=0
        before=copy.deepcopy(g.route.stations)
        g.incidents.update();active=g.incidents.speed_limits()
        self.assertEqual(len(active),1)
        job=g.prediction_planner.pending or g.prediction_planner.running
        self.assertIsNotNone(job)
        legs=calculate(job);g.apply_speed_schedule(legs,job['speed_ids']);g.apply_environment_schedule(legs,job['offset'])
        self.assertGreater(g.route.stations[0]['operational_arrival'],before[0]['scheduled_arrival'])
        official=[s['operational_arrival'] for s in g.route.stations]
        g.apply_speed_schedule(legs,job['speed_ids']);self.assertEqual(official,[s['operational_arrival'] for s in g.route.stations])
        self.assertEqual(g.state()['schedule'],g.route.start_time+official[0])
        g.paused=False;g.s=g.target()['stop'];g.t=official[0];g.stop_arrival=official[0];g.v=0
        g.station_action();self.assertTrue(g.results[0]['ontime']);self.assertEqual(g.results[0]['time_delta'],0)
        g.doors=False;g.index=0
        self.assertGreater(g.route.stations[0]['predicted_arrival'],before[0]['predicted_arrival'])
        self.assertEqual([s['scheduled_arrival'] for s in g.route.stations],[s['scheduled_arrival'] for s in before])
        now=[s['predicted_arrival'] for s in g.route.stations]
        g.apply_environment_schedule(legs,job['offset']);self.assertEqual(now,[s['predicted_arrival'] for s in g.route.stations])
        generation=g.prediction_planner.generation
        g.incidents._complete(active[0]);self.assertGreater(g.prediction_planner.generation,generation)
        self.assertFalse(g.incidents.speed_limits())

    def test_construction_uses_available_schedule_slack(self):
        d=route();d['operational_events']={'random_enabled':False}
        for i,st in enumerate(d['stations']):st['arrival']=2000+i*1000
        d['event_definitions']=[event(kind='construction',speed_kmh=15,end_s=2300,precondition='always')]
        g=create_game(d);g.t=1;g.s=700;g.v=0;g.incidents.update()
        job=g.prediction_planner.pending or g.prediction_planner.running;legs=calculate(job)
        self.assertTrue(all(leg['speed_delay_seconds']==0 for leg in legs))
        g.apply_speed_schedule(legs,job['speed_ids'])
        self.assertTrue(all(st['operational_arrival']==st['scheduled_arrival'] for st in g.route.stations))
        self.assertEqual(g.route.data['stations'][0]['arrival'],2000)

    def test_new_connection_settings_are_validated_and_preserved(self):
        cfg={'type':'custom','style':'canopy','platforms':[{'id':'P1','offset_m':0,'width_m':5.4}], 'main_track':{'offset_m':-5,'level_m':5},'tracks':[{'id':'T1','offset_m':5,'level_m':5}], 'mainline_connections':{'enabled':True,'start_order':'height_first','end_order':'lateral_first','track_links':{'T0':{'start':'L1','end':'L1','start_side':'left','end_side':'right'}}}}
        saved=validate_station_scene(cfg)
        self.assertEqual(saved['mainline_connections']['start_order'],'height_first')
        self.assertEqual(saved['mainline_connections']['track_links']['T0']['end_side'],'right')
        for key,value in [('start_order','invalid'),('end_order',True)]:
            bad=copy.deepcopy(cfg);bad['mainline_connections'][key]=value
            with self.assertRaises(ValueError):validate_station_scene(bad)
        bad=copy.deepcopy(cfg);bad['mainline_connections']['track_links']['T0']['start_side']='up'
        with self.assertRaises(ValueError):validate_station_scene(bad)
