import copy
import csv
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

import app
from drive_history import DriveHistory
from engine import TRAINS, automatic_schedule, continue_service, create_game
from missions import normalize
from route_objects import migrate
from timetable_jobs import TimetableJobs


def timed_route(length=9000, speed=80):
    return migrate(dict(name='營運測試線', global_limit=speed, start_time=28800,
        terrain=[[0,0],[length,0]],
        segments=[dict(length=min(100000, length-i), radius=0) for i in range(0, length, 100000)],
        start_station=dict(id='origin',name='起站',center=250), stations=[
            dict(id='a',name='甲站',center=length*.25,arrival=None,dwell=0,stop_enabled=False),
            dict(id='b',name='乙站',center=length*.55,arrival=None,dwell=0,stop_enabled=False),
            dict(id='end',name='終點',center=length-250,arrival=None,dwell=0)]))


def finish(game, error=0):
    while game.target():
        st = game.target()
        if not st['stop_enabled']:
            game.s, game.t, game.v = st['stop']+.05, st['arrival'], 2.
            game.paused = False
            game.tick(.01)
        else:
            game.s, game.t, game.v = st['stop']+error, max(game.release, st['arrival']), 0.
            game.paused = False
            if game.doors:game.station_action()
            game.stop_arrival = None
            game.station_action()
    if not game.done and game.doors:
        game.t = game.release
        game.station_action()


class Operating033(unittest.TestCase):
    def test_two_thousand_km_keeps_speed_at_sampling_and_pass_station_boundaries(self):
        route = timed_route(2_001_000, 285)
        route['segments'][5]['limit']=100
        route['segments'][11]['limit']=120
        for direction in ('forward','backward'):
            with self.subTest(direction=direction):
                result=automatic_schedule(route,'n700s',recompute=True,direction=direction)
                self.assertGreater(result['distance_km'],2000)
                self.assertLess(result['node_count'],120_000)
                self.assertEqual(sum(leg['pass_speed_kmh']>0 for leg in result['legs']),2)
                self.assertTrue(all(a['arrival']<b['arrival'] for a,b in zip(result['legs'],result['legs'][1:])))
                self.assertTrue(all(leg['dwell_seconds']==0 for leg in result['legs'] if not leg['stop_enabled']))
                self.assertEqual(result['legs'][-1]['pass_speed_kmh'],0)

    def test_generated_schedule_longer_than_one_day_can_be_reloaded(self):
        route = timed_route(150_000, 5)
        solved=automatic_schedule(route,recompute=True)
        self.assertGreater(solved['legs'][-1]['arrival'],86400)
        self.assertEqual(create_game(solved['route']).target()['arrival'],solved['legs'][0]['arrival'])

    def test_mission_options_score_and_continuation_are_independent_of_route(self):
        route = timed_route()
        route['missions']=[dict(id='test',name='雨天逆向',train='metro',direction='backward',
                                 start='end',end='a',stops=[],weather='heavy_rain',adhesion='low',
                                 mode='classic',difficulty='master',safety='ATC',load_percent=120,min_grade='D',
                                 max_stop_error_m=1,no_overspeed=True,on_time=True)]
        before=copy.deepcopy(route)
        game=create_game(route,mission_id='test',record_detail=True)
        self.assertEqual(game.environment.weather,'heavy_rain')
        self.assertEqual(game.environment.config['adhesion'],'low')
        self.assertEqual(game.mode,'classic')
        self.assertEqual(game.route.data['schedule_difficulty'],'master')
        self.assertEqual(game.safety.system,'ATC')
        self.assertEqual(game.route.origin['name'],'終點')
        self.assertEqual([st['stop_enabled'] for st in game.route.stations],[False,True])
        self.assertEqual(game.terminal_station,'甲站')
        self.assertEqual(game.canonical_route,before)
        finish(game,error=.5)
        summary=game.result_summary()
        self.assertEqual(summary['mission']['status'],'passed')
        self.assertEqual(summary['advanced']['metrics']['max_stop_error_cm'],50)
        self.assertEqual(route,before)
        next_game=continue_service(game)
        self.assertEqual(next_game.run_id,game.run_id)
        self.assertIsNone(next_game.mission)
        self.assertEqual(next_game.route.origin['name'],'甲站')
        self.assertEqual(next_game.service_result_offset,len(game.results))
        self.assertEqual(next_game.result_summary()['cumulative']['runs'],2)

    def test_new_mission_rules_rank_and_csv(self):
        route = timed_route()
        route['missions'] = [dict(id='graded', name='評級測試', min_grade='D', max_early_s=2,
                                  max_late_s=3, max_overspeed_s=1, no_driver_emergency=True,
                                  grade_thresholds=dict(S=51, A=50, B=40, C=30))]
        game = create_game(route, mission_id='graded')
        finish(game, error=.5)
        game.results[0]['time_delta'] = -2
        game.results[1]['time_delta'] = 3
        game.driving_results.overspeed_seconds = 1
        game.driving_results.reference_kwh = 0
        result = game.result_summary()
        self.assertEqual(result['mission']['status'], 'passed')
        self.assertEqual(result['mission']['grade'], 'S')
        self.assertNotEqual(result['advanced']['grade'], 'S')
        with tempfile.TemporaryDirectory() as tmp:
            history = DriveHistory(Path(tmp) / 'history.sqlite3')
            history.save(game)
            rows = list(csv.DictReader(history.summary_csv({}).decode('utf-8-sig').splitlines()))
            self.assertEqual(rows[0]['任務評級'], 'S')
        game.results[0]['time_delta'] = -2.01  # A pass-through station counts.
        game.results[1]['time_delta'] = 3.01
        game.driving_results.overspeed_seconds = 1.01
        game.emergencies += 1
        mission = game.result_summary()['mission']
        self.assertEqual(mission['status'], 'failed')
        self.assertIsNone(mission['grade'])
        self.assertCountEqual([check['actual'] for check in mission['checks'] if not check['passed']],
                              ['2.01 秒', '3.01 秒', '1.01 秒', '1 次'])

    def test_invalid_limits_or_grade_thresholds_fail_before_saving(self):
        base = dict(id='check', name='驗證')
        for changes in (dict(max_early_s=-1), dict(max_late_s=float('nan')), dict(max_overspeed_s=True),
                        dict(no_overspeed=True, max_overspeed_s=2),
                        dict(grade_thresholds={'S': 95}), dict(grade_thresholds=dict(S=95, A=95, B=70, C=60))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize(dict(base, **changes), TRAINS)
        self.assertIsNone(normalize(base, TRAINS)['grade_thresholds'])

    def test_mission_can_count_stop_signal_crossing_with_protection_off(self):
        route = timed_route()
        route['objects'] = [dict(id='red', kind='signal', type='block', s=1000,
                                 name='紅燈', direction='forward', aspect='red', control='fixed')]
        route['missions'] = [dict(id='signal', name='號誌測試', safety='off', min_grade='D',
                                  no_signal_violation=True, no_intervention=True)]
        game = create_game(route, mission_id='signal')
        game.s, game.v, game.paused = 999.99, 12, False
        game.tick(.01)
        self.assertGreater(game.s, 1000)
        self.assertEqual(game.driving_results.signal_violations, 1)
        self.assertFalse(game.safety.emergency)
        finish(game)
        checks = game.result_summary()['mission']['checks']
        self.assertEqual([check['name'] for check in checks if not check['passed']], ['無越過停止號誌'])

    def test_completed_service_and_recoverable_failure_do_not_duplicate_history(self):
        route=timed_route()
        route['missions']=[dict(id='speed',name='限速任務',min_grade='D',no_overspeed=True)]
        game=create_game(route,mission_id='speed',record_detail=True)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'history.sqlite3'
            history=DriveHistory(path)
            game.fail('track_obstruction_collision','撞擊測試')
            history.save(game)
            self.assertEqual(history.get(game.journal.session_id)['result'],'failed')
            game.command('resume_obstruction')
            finish(game)
            history.save(game)
            history=DriveHistory(path)
            rows=history.select({'mission':'限速任務'},page=0)
            self.assertEqual(rows['total'],1)
            self.assertEqual(rows['rows'][0]['result'],'completed')
            self.assertEqual(rows['rows'][0]['summary']['mission']['status'],'failed')
            self.assertIn('service.completed',history.detail_csv(game.journal.session_id).decode('utf-8-sig'))
            self.assertIn('限速任務',history.summary_csv({}).decode('utf-8-sig'))

    def test_overspeed_distance_and_energy_are_measured_in_physics(self):
        game=create_game(timed_route(speed=60))
        game.v=65/3.6
        game.notch=len(game.traction.limits)
        game.paused=False
        game.tick(.01)
        game.command('coast')
        game.tick(.01)
        game.command('brake')
        game.tick(.01)
        measured=game.driving_results
        self.assertGreater(measured.overspeed_distance,0)
        self.assertGreater(measured.overspeed_severity,0)
        self.assertGreater(measured.coasting,0)
        self.assertGreater(measured.traction_kwh,0)
        self.assertGreater(measured.regen_kwh,0)
        self.assertGreater(measured.jerk_sq,0)

    def test_cancelled_overlapping_and_stale_service_jobs_never_commit(self):
        jobs = TimetableJobs()
        parent = object()
        gate = threading.Event()
        try:
            cancelled = jobs.submit('load',parent,lambda progress: (gate.wait(2),progress(99,'done')))
            self.assertEqual(jobs.cancel(cancelled['token'])['state'],'cancelled')
            with self.assertRaises(ValueError):jobs.take(cancelled['token'],parent)
            first = jobs.submit('load',parent,lambda progress: 'first')
            last = jobs.submit('load',parent,lambda progress: 'latest')
            gate.set()
            for job in (first,last):
                deadline=time.monotonic()+2
                while jobs.status(job['token'])['state']!='ready' and time.monotonic()<deadline:
                    time.sleep(.005)
            with self.assertRaisesRegex(ValueError,'過期'):jobs.take(first['token'],parent)
            self.assertEqual(jobs.take(last['token'],parent),('load','latest'))
        finally:
            gate.set()
            jobs.pool.shutdown()

    def test_history_and_background_timetable_at_http_endpoints(self):
        saved = app.GAME, app.HISTORY
        with tempfile.TemporaryDirectory() as tmp:
            app.GAME=create_game(timed_route(),record_detail=True)
            app.HISTORY=DriveHistory(Path(tmp)/'history.sqlite3')
            server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base=f'http://127.0.0.1:{server.server_port}/api/'
            def request(path,data=None):
                with urlopen(Request(base+path,data=json.dumps(data).encode() if data is not None else None),timeout=10) as response:
                    return json.load(response)
            try:
                session=app.GAME.journal.session_id
                route=timed_route(1_100_000,285)
                job=request('timetable-start',dict(action='load',route=route,train='n700s',direction='backward',session_id=session))
                self.assertEqual(request('state')['session_id'],session)
                deadline=time.monotonic()+10
                while job['state'] in ('queued','running') and time.monotonic()<deadline:
                    time.sleep(.02)
                    job=request('timetable-status/'+job['token'])
                self.assertEqual(job['state'],'ready',job)
                self.assertEqual(request('state')['session_id'],session)
                payload=request('timetable-take',dict(token=job['token']))
                self.assertEqual(payload['state']['terminal_station'],'起站')
                self.assertNotEqual(payload['state']['session_id'],session)
                with self.assertRaises(HTTPError):request('timetable-take',dict(token=job['token']))
                finish(app.GAME)
                request('command',dict(command='coast'))
                row=request('history')['rows'][0]
                self.assertEqual(row['id'],payload['state']['session_id'])
                self.assertEqual(row['direction'],'backward')
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app.GAME, app.HISTORY = saved
